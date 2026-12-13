"""關鍵點檢查與事後對帳的單元測試。"""
import json
import re
from pathlib import Path

import pytest

from zhiyi.pipeline import function_list as L   # noqa: E402
from zhiyi.pipeline import keypoints as KP   # noqa: E402


@pytest.fixture(autouse=True)
def isolate_records(tmp_path, monkeypatch):
    (tmp_path / "產品驗收.json").write_text(json.dumps({
        "案例": "95 分", "方式": "紙上", "預期": {"等級": "A"}, "交付": {"等級": "A"}
    }))
    monkeypatch.setattr(L, "records", lambda: tmp_path / "紀錄")
    # These tests check the Chinese wording (zh-TW), which must stay word for word;
    # English is checked in test_gate_messages_follow_lang and test_kp1_kp2a_messages_follow_lang.
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")


VALID_SMAP = """# demo 結構圖

## 1. 參考的結構
- 參考對象：Bazel `bazel.build`
- 分層：Loading → Analysis → Execution

## 2. 現在的結構
- 現況檔案：從零開始

## 3. 合我們需要的結構
- Core：核心檢查
- Add-on：語言外掛
- 必守接縫：單一標準 .md

## 4. 拆成的單元（依先後順序）
1. `base_u`（語言：python｜依賴：無）：基礎工具
2. `calc_u`（語言：python｜依賴：base_u）：計算單元
"""

VALID_WORDS = """# calc_u：做基本分類

## 原話與終點
- 依分數回傳等級標籤

## 範圍與邊界
- 本支負責：純分類，無 外面/

## 要求
1. 給整數分數回傳字串等級
"""


def test_check_prep_blocks_missing_and_passes_valid(tmp_path):
    unit = tmp_path / "calc_u"
    unit.mkdir()
    (unit / "模式.txt").write_text("語言：python\n誰寫：deepseek\n", encoding="utf-8")

    # 缺 原話.md 與 結構圖.md -> 擋下
    with pytest.raises(ValueError, match="缺少"):
        KP.check_prep(unit)

    # 結構圖含「沒讀」 -> 擋下
    (tmp_path / "結構圖.md").write_text(VALID_SMAP.replace("從零開始", "還沒讀"), encoding="utf-8")
    (unit / "原話.md").write_text(VALID_WORDS, encoding="utf-8")
    with pytest.raises(ValueError, match="沒讀"):
        KP.check_prep(unit)

    # 結構圖循環依賴 -> 擋下
    cyclic = VALID_SMAP.replace("依賴：無", "依賴：calc_u")
    (tmp_path / "結構圖.md").write_text(cyclic, encoding="utf-8")
    with pytest.raises(ValueError, match="循環"):
        KP.check_prep(unit)

    # 全部合規 -> 放行
    (tmp_path / "結構圖.md").write_text(VALID_SMAP, encoding="utf-8")
    msg = KP.check_prep(unit)
    assert "PASS check-prep" in msg


def test_prep_checks_declared_samples_independently_of_executable_mentions(tmp_path):
    unit = tmp_path / "calc_u"
    unit.mkdir()
    (tmp_path / "結構圖.md").write_text(VALID_SMAP)
    words = VALID_WORDS.replace("純分類", "交給上游處理 core_exec")
    for note in ("", "\n備註：/unrelated/example\n"):
        (unit / "原話.md").write_text(words + note)
        out_prep = KP.check_prep(unit)
    assert ("施工準備" in out_prep or "dry-run only" in out_prep)

    (unit / "原話.md").write_text(words.replace("無 外面/", "讀取 外面/"))
    with pytest.raises(ValueError, match="樣本檔"):
        KP.check_prep(unit)
    (unit / "外面").mkdir()
    (unit / "外面" / "sample.txt").write_text("example")
    out_prep = KP.check_prep(unit)
    assert ("施工準備" in out_prep or "dry-run only" in out_prep)


def test_compare_save_blocks_over_limit_and_saves_winner(tmp_path):
    unit = tmp_path / "calc_u"
    unit.mkdir()
    (unit / "模式.txt").write_text("語言：python\n誰寫：deepseek\n", encoding="utf-8")
    (unit / "設計.md").write_text(
        "# calc_u 設計\n\n## 函式（1 個）\n\n### grade\n"
        "- 拿到：`score: int`\n- 交出：`str`\n- 要做的事：依門檻回傳 A/B/C/F\n- 例子：`95 -> 'A'`\n\n"
        "## 要求對到哪個函式\n- 1：grade\n",
        encoding="utf-8",
    )

    bad_a = tmp_path / "bad_a.py"
    bad_b = tmp_path / "bad_b.py"
    # 巢狀 > 3 超線
    deep_code = (
        "def grade(score):\n"
        "    if score > 0:\n"
        "        if score > 50:\n"
        "            if score > 70:\n"
        "                if score > 90:\n"
        "                    return 'A'\n"
        "    return 'F'\n"
    )
    bad_a.write_text(deep_code, encoding="utf-8")
    bad_b.write_text(deep_code, encoding="utf-8")
    with pytest.raises(ValueError, match="紅燈擋下"):
        KP.compare_save(unit, "grade", bad_a, bad_b)

    good_b = tmp_path / "good_b.py"
    good_b.write_text(
        "def grade(score):\n"
        "    for cut, tag in ((90, 'A'), (80, 'B'), (70, 'C')):\n"
        "        if score >= cut:\n"
        "            return tag\n"
        "    return 'F'\n",
        encoding="utf-8",
    )
    res = KP.compare_save(unit, "grade", bad_a, good_b)
    assert "PASS compare-save" in res
    saved = json.loads((unit / KP.COMPARE_FILE).read_text(encoding="utf-8"))
    assert saved["grade"]["winner"] == "B"
    assert "- compare：路數" in (unit / "設計.md").read_text(encoding="utf-8")


def test_scaffold_and_check_design_catches_cheat_and_precheck(tmp_path):
    (tmp_path / "結構圖.md").write_text(VALID_SMAP, encoding="utf-8")
    unit = tmp_path / "calc_u"
    unit.mkdir()
    (unit / "模式.txt").write_text("語言：python\n誰寫：deepseek\n", encoding="utf-8")
    (unit / "原話.md").write_text(VALID_WORDS, encoding="utf-8")
    (unit / "import.txt").write_text("", encoding="utf-8")
    (unit / "設計.md").write_text(
        "# calc_u 設計\n\n## 函式（1 個）\n\n### grade\n"
        "- 拿到：`score: int`\n- 交出：`str`\n"
        "- 要做的事：依序檢查 (90,'A'), (80,'B'), (70,'C')，符合回標籤，否則回 'F'\n"
        "- 例子：`95 -> 'A'`\n\n"
        "## 要求對到哪個函式\n- 1：grade\n",
        encoding="utf-8",
    )
    a = tmp_path / "a.py"
    b = tmp_path / "b.py"
    a.write_text("def grade(score):\n    return 'A' if score >= 90 else 'F'\n", encoding="utf-8")
    b.write_text(
        "def grade(score):\n"
        "    for c, t in ((90, 'A'), (80, 'B'), (70, 'C')):\n"
        "        if score >= c:\n"
        "            return t\n"
        "    return 'F'\n",
        encoding="utf-8",
    )
    KP.compare_save(unit, "grade", a, b)
    KP.scaffold_prompts(unit)

    # 偷塞行數限制 -> check_design 擋下
    pfile = unit / "prompt_grade.txt"
    orig_prompt = pfile.read_text(encoding="utf-8")
    pfile.write_text(orig_prompt + "\n# keep it at most 25 lines\n", encoding="utf-8")
    (unit / "cases_grade.json").write_text(
        json.dumps({"函式": "grade", "題": [
            {"名字": "A", "參數": [95], "預期": "A"},
            {"名字": "F", "參數": [40], "預期": "F"},
        ]}, ensure_ascii=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="禁用字眼"):
        KP.check_design(unit)

    # 恢復乾淨 prompt，但故意把參數數量寫錯 -> Python precheck 擋下
    pfile.write_text(orig_prompt, encoding="utf-8")
    (unit / "cases_grade.json").write_text(
        json.dumps({"函式": "grade", "題": [
            {"名字": "wrong_arity", "reqs": [1], "參數": [95, 100], "預期": "A"},
            {"名字": "F", "reqs": [1], "參數": [40], "預期": "F"},
        ]}, ensure_ascii=False),
        encoding="utf-8",
    )
    from zhiyi.sandbox import backend as sandbox_backend
    if not sandbox_backend.is_available():
        pytest.skip("sandbox backend unavailable in this environment")

    with pytest.raises(ValueError, match="參數"):
        KP.check_design(unit)

    # 修好 cases -> 全綠燈通過！
    (unit / "cases_grade.json").write_text(
        json.dumps({"函式": "grade", "題": [
            {"名字": "A", "reqs": [1], "參數": [95], "預期": "A"},
            {"名字": "F", "reqs": [1], "參數": [40], "預期": "F"},
        ]}, ensure_ascii=False),
        encoding="utf-8",
    )
    out = KP.check_design(unit)
    assert "PASS check-design" in out


def test_post_drift_and_failure_routing(tmp_path, monkeypatch):
    monkeypatch.setattr(KP.data_dir, "where", lambda: tmp_path / "hist")
    stages = tmp_path / "hist" / "stages" / "run-grade-1"
    stages.mkdir(parents=True)

    unit = tmp_path / "calc_u"
    unit.mkdir()
    (unit / "模式.txt").write_text("語言：python\n誰寫：deepseek\n", encoding="utf-8")
    (unit / KP.COMPARE_FILE).write_text(
        json.dumps({"grade": {"winner": "B", "路數": 2, "巢狀": 1, "行數": 5}}),
        encoding="utf-8",
    )
    (unit / "場.jsonl").write_text(
        json.dumps({"函式": "grade", "場": "run-grade-1", "時間": "2026-12-03 23:00"}) + "\n",
        encoding="utf-8",
    )
    # 寫出巢狀 4（超線 > 3），觸發 compare 預估落差警告 ＋ 失敗歸因路由
    (stages / "寫_code.py").write_text(
        "def grade(s):\n"
        "    if s > 0:\n"
        "        if s > 50:\n"
        "            if s > 70:\n"
        "                if s > 90:\n"
        "                    return 'A'\n"
        "    return 'F'\n",
        encoding="utf-8",
    )
    drift = KP.check_post_drift(unit)
    assert len(drift["over_limit"]) == 1
    assert len(drift["drift_warnings"]) == 1
    joined_lines = "\n".join(drift["lines"])
    assert "[compare 對照] grade" in joined_lines
    assert "compare 預估落差警告" in joined_lines
    diag = KP.diagnose_failure(unit, [], drift)
    assert "Maintainer" in diag and "Architect" in diag

    # The same drift in English (en): same counts, English lines that server.py's report filter keeps
    monkeypatch.setenv("ZHIYI_LANG", "en")
    drift = KP.check_post_drift(unit)
    assert len(drift["over_limit"]) == 1 and len(drift["drift_warnings"]) == 1
    joined_lines = "\n".join(drift["lines"])
    assert "[compare vs actual] grade: estimate(" in joined_lines
    assert "⚠ compare estimate drift: grade" in joined_lines and "nesting 4 > 3" in joined_lines
    assert not re.search(r"[一-鿿]", joined_lines + KP.diagnose_failure(unit, [], drift)), joined_lines


def test_wrong_entrypoints_all_blocked(tmp_path, monkeypatch):
    """驗證所有跳步／旁門入口（缺結構圖直接 scaffold/check-design/harness_core、send 繞過 compare、超線或改設計後硬 build）全數被擋死。"""
    import subprocess
    monkeypatch.setattr(KP.data_dir, "where", lambda: tmp_path / "hist")

    unit = tmp_path / "calc_u"
    unit.mkdir()
    (unit / "模式.txt").write_text("語言：python\n誰寫：deepseek\n", encoding="utf-8")
    (unit / "原話.md").write_text(VALID_WORDS, encoding="utf-8")
    (unit / "import.txt").write_text("", encoding="utf-8")
    (unit / "設計.md").write_text(
        "# calc_u 設計\n\n## 函式（1 個）\n\n### grade\n"
        "- 拿到：`score: int`\n- 交出：`str`\n- 要做的事：1. 檢查 A\n  2. 檢查 B\n  3. 檢查 C\n- 例子：`95 -> 'A'`\n\n"
        "## 要求對到哪個函式\n- 1：grade\n",
        encoding="utf-8",
    )

    # 旁門 1：沒有 結構圖.md 就直接打 scaffold_prompts / check_design / 底層 harness_core build-unit -> 全擋！
    with pytest.raises(ValueError, match="結構圖.md"):
        KP.scaffold_prompts(unit)
    with pytest.raises(ValueError, match="結構圖.md"):
        KP.check_design(unit)
    _root = Path(__file__).resolve().parents[1]   # same places kp_precheck looks for the optional binary
    hcore_bin = next((p for p in (_root / "zhiyi" / "pipeline" / "harness_core", _root / "tools" / "judge1" / "harness_core") if p.is_file()), None)
    if hcore_bin is not None:
        hcore_res = subprocess.run(
            [str(hcore_bin), "build-unit", str(unit)],
            capture_output=True, text=True,
        )
        assert hcore_res.returncode != 0 and "結構圖.md" in (hcore_res.stdout + hcore_res.stderr)

    # 補上結構圖並生骨架：compare-save 現為選用，未寫 compare 紀錄可通過；但若 compare 紀錄超線，check_single_send 必擋下！
    (tmp_path / "結構圖.md").write_text(VALID_SMAP, encoding="utf-8")
    KP.scaffold_prompts(unit)
    (unit / "cases_grade.json").write_text(
        json.dumps({"函式": "grade", "題": [
            {"名字": "A", "參數": [95], "預期": "A"},
            {"名字": "F", "參數": [40], "預期": "F"},
        ]}, ensure_ascii=False),
        encoding="utf-8",
    )
    assert "PASS check-send" in KP.check_single_send(unit / "prompt_grade.txt", unit / "cases_grade.json")
    (unit / KP.COMPARE_FILE).write_text(
        json.dumps({"grade": {"行數": 99, "路數": 10, "巢狀": 5}}, ensure_ascii=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="compare 紀錄超線"):
        KP.check_single_send(unit / "prompt_grade.txt", unit / "cases_grade.json")
    (unit / KP.COMPARE_FILE).unlink()

    # 旁門 3：假例子雖全過，但簡單分數超線（或設計改過未重送）就硬打 check_ready_to_build（harness build）-> 擋下！
    L.check(unit)
    board = tmp_path / "hist" / "stages" / "run-grade"
    stage = tmp_path / "hist" / "stages" / "run-grade-1"
    board.mkdir(parents=True)
    stage.mkdir(parents=True)
    (board / "寫_chain.json").write_text(
        json.dumps({"def": [{"標籤": "run-grade-1", "狀態": "全過"}]}), encoding="utf-8"
    )
    (unit / "場.jsonl").write_text(
        json.dumps({"函式": "grade", "場": "run-grade-1", "時間": "2026-12-03 23:50"}) + "\n",
        encoding="utf-8",
    )
    # 巢狀 4 超線 -> check_ready_to_build 擋下！
    (stage / "寫_code.py").write_text(
        "def grade(s):\n"
        "    if s > 0:\n"
        "        if s > 50:\n"
        "            if s > 70:\n"
        "                if s > 90:\n"
        "                    return 'A'\n"
        "    return 'F'\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="簡單分數超線"):
        KP.check_ready_to_build(unit)

    # 換成在線內的程式，記錄設計快照後偷改 設計.md 卻不重送 -> check_ready_to_build 擋下！
    (stage / "寫_code.py").write_text("def grade(s):\n    return 'A' if s >= 90 else 'F'\n", encoding="utf-8")
    old_sec = KP.parse_design_md((unit / "設計.md").read_text(encoding="utf-8"))["functions"][0]["raw_section"]
    (unit / "設計_送出時.json").write_text(json.dumps({"grade": old_sec}), encoding="utf-8")
    assert "PASS check-build" in KP.check_ready_to_build(unit)

    (unit / "設計.md").write_text(
        (unit / "設計.md").read_text(encoding="utf-8").replace("檢查 C", "檢查 C 與 D（改了設計未重送）"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="已改動但尚未重送"):
        KP.check_ready_to_build(unit)


def test_product_handoff_routing(tmp_path):
    unit = tmp_path / "calc_u"
    unit.mkdir()
    (tmp_path / "結構圖.md").write_text(VALID_SMAP)
    (unit / "原話.md").write_text(VALID_WORDS)
    path = tmp_path / "產品驗收.json"
    path.unlink()
    with pytest.raises(ValueError, match="退回 Maintainer"):
        KP.check_prep(unit)
    report = {"案例": "95 分", "方式": "實跑", "預期": {"等級": "A"}, "交付": {}}
    for actual, message in [({}, "交付缺少此欄"), ({"等級": "B"}, '交付 "B"')]:
        report["交付"] = actual
        path.write_text(json.dumps(report))
        with pytest.raises(ValueError, match=message):
            KP.check_prep(unit)
    report["交付"] = {"等級": "A"}
    path.write_text(json.dumps(report))
    out_handoff = KP.check_prep(unit)
    assert ("實跑符合" in out_handoff or "real run passed" in out_handoff)
    report["待決結果"] = ["給等級", "給原始分數"]
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="交 Human Owner 決定"):
        KP.check_prep(unit)

    # 走 Architect 本人的入口（direct），確認待決結果在呼叫任何模型前就返回。
    from zhiyi.pipeline import architect_direct
    with pytest.raises(ValueError, match="交 Human Owner 決定"):
        architect_direct.run_direct(str(unit))


def test_kp2_requirement_traceability_and_audit_enforcement(tmp_path):
    """Verify KP2a requirement traceability (spec -> design -> cases) and KP2b per-REQ audit enforcement."""
    from zhiyi.pipeline import kp_audit_pack

    (tmp_path / "結構圖.md").write_text(VALID_SMAP, encoding="utf-8")
    unit = tmp_path / "calc_u"
    unit.mkdir()
    (unit / "模式.txt").write_text("語言：python\n誰寫：deepseek\n", encoding="utf-8")
    (unit / "import.txt").write_text("", encoding="utf-8")
    (unit / "原話.md").write_text(
        "# calc_u\n\n## 原話與終點\n- Classify score.\n\n## 範圍與邊界\n- Pure function.\n\n"
        "## Requirements\n"
        "1. Return 'A' when score >= 90 else 'F'.\n"
        "REQ-2: Reject negative scores with ValueError.\n",
        encoding="utf-8",
    )

    # 1. Missing Requirement Coverage section -> blocked
    (unit / "設計.md").write_text(
        "# calc_u Design\n\n## 函式（1 個）\n\n### grade\n"
        "- 拿到：`score: int`\n- 交出：`str`\n"
        "- 要做的事：If score < 0 raise ValueError; return 'A' if score >= 90 else 'F'.\n"
        "- 例子：`grade(95) -> 'A'`\n",
        encoding="utf-8",
    )
    (unit / "cases_grade.json").write_text(
        json.dumps({"函式": "grade", "題": [
            {"名字": "A", "reqs": [1], "參數": [95], "預期": "A"},
            {"名字": "neg", "reqs": [2], "參數": [-1], "預期": {"丟出": "ValueError"}},
        ]}, ensure_ascii=False),
        encoding="utf-8",
    )
    KP.scaffold_prompts(unit, overwrite=True)
    with pytest.raises(ValueError, match="缺少需求對照段落"):
        KP.check_design(unit)

    # 2. Requirement Coverage misses REQ-2 -> blocked
    (unit / "設計.md").write_text(
        (unit / "設計.md").read_text(encoding="utf-8") + "\n## Requirement Coverage\n- REQ-1: grade\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="REQ-2"):
        KP.check_design(unit)

    # 3. Design maps both REQ-1 & REQ-2, but cases miss REQ-2 -> blocked
    (unit / "設計.md").write_text(
        (unit / "設計.md").read_text(encoding="utf-8") + "- REQ-2: grade\n",
        encoding="utf-8",
    )
    (unit / "cases_grade.json").write_text(
        json.dumps({"函式": "grade", "題": [
            {"名字": "A", "reqs": [1], "參數": [95], "預期": "A"},
            {"名字": "F", "reqs": [1], "參數": [40], "預期": "F"},
        ]}, ensure_ascii=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="cases 缺少需求 REQ-2"):
        KP.check_design(unit)

    # 4. Cases cover both REQ-1 and REQ-2 -> PASS
    (unit / "cases_grade.json").write_text(
        json.dumps({"函式": "grade", "題": [
            {"名字": "A", "reqs": [1], "參數": [95], "預期": "A"},
            {"名字": "neg", "reqs": [2], "參數": [-1], "預期": {"丟出": "ValueError"}},
        ]}, ensure_ascii=False),
        encoding="utf-8",
    )
    from zhiyi.sandbox import backend as sandbox_backend
    if sandbox_backend.is_available():
        assert "PASS check-design" in KP.check_design(unit)

    # 5. KP2b audit verdict enforcement with req_ids
    v_vague = kp_audit_pack.parse_audit_verdict("Design looks risky.\nVERDICT: FLAG", req_ids=["1", "2"])
    assert v_vague["ok"] is False and v_vague["invalid_flag"] is True

    v_skip = kp_audit_pack.parse_audit_verdict("REQ-1: PASS - ok\nVERDICT: PASS", req_ids=["1", "2"])
    assert v_skip["ok"] is False and v_skip["verdict"] == "FLAG" and v_skip["missing_reqs"] == ["2"]

    v_contradict = kp_audit_pack.parse_audit_verdict(
        "REQ-1: PASS - ok\nREQ-2: FLAG - missing negative check\nVERDICT: PASS", req_ids=["1", "2"]
    )
    assert v_contradict["ok"] is False and v_contradict["verdict"] == "FLAG" and v_contradict["flagged_reqs"] == ["2"]

    v_ok = kp_audit_pack.parse_audit_verdict(
        "REQ-1: PASS - checked\nREQ-2: PASS - checked\nVERDICT: PASS", req_ids=["1", "2"]
    )
    assert v_ok["ok"] is True and v_ok["verdict"] == "PASS" and not v_ok["invalid_flag"]

    sys_p, _ = kp_audit_pack.build_audit_messages("u", "smap", "spec", "design", reqs=[("1", "r1")])
    assert "規格自身矛盾" in sys_p


def test_true_ast_complexity_and_cost_ledger(tmp_path):
    from zhiyi import cost_log
    from zhiyi.metrics import complexity

    # 1. True AST CC catches boolean chains + comprehensions that ruff C901 undercounts
    tricky = (
        "def f(items):\n"
        "    ok = items and len(items) > 0 and all(x > 0 for x in items if x != 5)\n"
        "    return [x for x in items if x > 1 or x < -1] if ok else []\n"
    )
    rows = complexity.measure(tricky, "f")
    assert len(rows) == 1 and rows[0]["路數"] >= 8

    # 1b. Rust char/byte literals like b'"' must not poison string blanking in measure_rust
    rs_quote = (
        "pub fn scan(b: &[u8]) -> bool {\n"
        "    for &c in b {\n"
        "        if c == b'\"' {\n"
        "            return true;\n"
        "        }\n"
        "    }\n"
        "    let _ = \"ok\";\n"
        "    false\n"
        "}\n"
    )
    rs_rows = complexity.measure_rust(rs_quote, "scan")
    assert len(rs_rows) == 1 and rs_rows[0]["def"] == "scan" and rs_rows[0]["行數"] == 9 and rs_rows[0]["路數"] >= 3

    # 2. Verifiable usage.jsonl ledger + aggregation across units
    u1 = tmp_path / "units" / "u1"
    u2 = tmp_path / "units" / "u2"
    cost_log.record_usage(u1, "architect", "deepseek/deepseek-chat", prompt_tokens=4000, completion_tokens=1000, elapsed_s=12.5)
    cost_log.record_usage(u1, "auditor", "deepseek/deepseek-chat", prompt_tokens=2000, completion_tokens=500, elapsed_s=5.0)
    cost_log.record_usage(u2, "builder", "deepseek/deepseek-chat", prompt_tokens=3000, completion_tokens=800, elapsed_s=4.2, detail="fn1")

    summary = cost_log.summarize_cost(tmp_path)
    assert summary["files"] == 2
    assert summary["total"]["calls"] == 3
    assert summary["total"]["prompt_tokens"] == 9000
    assert summary["total"]["completion_tokens"] == 2300
    assert summary["total"]["total_tokens"] == 11300
    assert summary["total"]["cost_usd"] > 0
    report = cost_log.format_cost_report(summary)
    assert "architect" in report and "auditor" in report and "builder" in report and "TOTAL" in report


def test_kp2b_audit_pass_fingerprint_lock(tmp_path, monkeypatch):
    """Verify KP2b -> KP3 mechanical lock blocks skipped audit, FLAG, and post-audit edits."""
    unit = tmp_path / "calc_u"
    unit.mkdir()
    (unit / "spec.md").write_text("# calc_u\n\n## Goal\n- x\n\n## Requirements\n1. a\n\n## Scope\n- pure\n", encoding="utf-8")
    (unit / "design.md").write_text(
        "# calc_u\n\n### fn\n- 拿到：`x: int`\n- 交出：`int`\n- 要做的事：return x\n\n## Requirement Coverage\n- 1: fn\n",
        encoding="utf-8",
    )
    (unit / "cases_fn.json").write_text(
        json.dumps({"函式": "fn", "題": [{"名字": "a", "reqs": [1], "參數": [1], "預期": 1}]}),
        encoding="utf-8",
    )

    # 1. No audit run -> blocked (messages checked in Chinese here; English in test_gate_messages_follow_lang)
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    with pytest.raises(ValueError, match="KP2b 未通過"):
        KP.check_audit_pass(unit)

    # 2. Audit PASS recorded -> passes
    KP.record_audit_pass(unit, model="mock-auditor")
    assert "PASS check-audit" in KP.check_audit_pass(unit)

    # 3. Adding `- compare:` metadata line does NOT break audit fingerprint
    (unit / "design.md").write_text(
        (unit / "design.md").read_text(encoding="utf-8").replace("- 要做的事：return x", "- 要做的事：return x\n- compare：路數 1、巢狀 0、行數 2"),
        encoding="utf-8",
    )
    assert "PASS check-audit" in KP.check_audit_pass(unit)

    # 4. Modifying design.md logic after audit PASS -> blocked citing design.md
    (unit / "design.md").write_text(
        (unit / "design.md").read_text(encoding="utf-8").replace("return x", "return x + 1"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="design.md"):
        KP.check_audit_pass(unit)

    # 5. Re-record PASS, then FLAG clears it -> blocked again
    KP.record_audit_pass(unit, model="mock-auditor")
    assert "PASS check-audit" in KP.check_audit_pass(unit)
    KP.clear_audit_pass(unit)
    with pytest.raises(ValueError, match="KP2b 未通過"):
        KP.check_audit_pass(unit)


def test_gate_messages_follow_lang(tmp_path, monkeypatch):
    """The KP2b -> KP3 gate (the message shown when it stops you) speaks the configured language:
    English in `en`, and the original Chinese wording, unchanged, in `zh-TW`."""
    unit = tmp_path / "calc_u"
    unit.mkdir()
    (unit / "spec.md").write_text("# calc_u\n\n## Goal\n- x\n\n## Requirements\n1. a\n\n## Scope\n- pure\n", encoding="utf-8")
    (unit / "design.md").write_text(
        "# calc_u\n\n### fn\n- 拿到：`x: int`\n- 交出：`int`\n- 要做的事：return x\n\n## Requirement Coverage\n- 1: fn\n",
        encoding="utf-8",
    )
    (unit / "cases_fn.json").write_text(
        json.dumps({"函式": "fn", "題": [{"名字": "a", "reqs": [1], "參數": [1], "預期": 1}]}), encoding="utf-8")
    han = re.compile(r"[一-鿿]")

    monkeypatch.setenv("ZHIYI_LANG", "en")
    with pytest.raises(ValueError, match="KP2b not passed") as e:
        KP.check_audit_pass(unit)
    assert not han.search(str(e.value))
    KP.record_audit_pass(unit, model="mock-auditor")
    ok = KP.check_audit_pass(unit)
    assert ok.startswith("PASS check-audit (") and not han.search(ok)
    (unit / "design.md").write_text((unit / "design.md").read_text(encoding="utf-8").replace("return x", "return x + 1"),
                                    encoding="utf-8")
    with pytest.raises(ValueError, match="KP2b audit is stale") as e:
        KP.check_audit_pass(unit)
    assert "design.md" in str(e.value) and not han.search(str(e.value))

    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    with pytest.raises(ValueError, match="KP2b 審查指紋已失效（擋在 KP3 build-unit 前）") as e:
        KP.check_audit_pass(unit)
    assert "在上次 audit PASS 後有檔案變動 ['design.md']" in str(e.value)


def test_kp1_kp2a_messages_follow_lang(tmp_path, monkeypatch):
    """KP1 (check-prep) and KP2a (design, compare-save, prompt, precheck problems) say why they block
    in English under `en`, and keep the Chinese wording under `zh-TW`. Data-format words (file names,
    design.md field names such as 拿到 / 交出, cases-file keys) stay as written."""
    from zhiyi.pipeline import kp_precheck

    han = re.compile(r"[一-鿿]")
    # The "結構：..." line comes from metrics/complexity.py (Layer B of #81) and is still Chinese.
    data_words = re.compile(r"原話\.md|結構圖\.md|設計\.md|產品驗收\.json|外面/|沒讀|拿到|交出|要做的事|"
                            r"要求對到哪個函式|不超過 N 行|函式|題|參數|結構：[^\n]*")

    def en_error(call, expected):
        monkeypatch.setenv("ZHIYI_LANG", "en")
        with pytest.raises(ValueError) as e:
            call()
        text = str(e.value)
        assert expected in text, text
        assert not han.search(data_words.sub("", text)), text
        return text

    unit = tmp_path / "calc_u"
    unit.mkdir()
    (unit / "模式.txt").write_text("語言：python\n誰寫：deepseek\n", encoding="utf-8")
    (tmp_path / "產品驗收.json").unlink()

    # KP1: nothing written yet
    out = en_error(lambda: KP.check_prep(unit), "check-prep FAILED (blocked before Architect)")
    assert "Missing spec.md / 原話.md" in out and "Missing structure_map.md" in out

    # KP1: dependency cycle in the structure map
    (unit / "spec.md").write_text("# calc_u\n\n## Goal\n- grade\n\n## Scope\n- pure\n\n## Requirements\n1. grade a score\n",
                                  encoding="utf-8")
    (tmp_path / "acceptance.json").write_text(json.dumps(
        {"case": "score 95", "method": "dry_run", "expected": {"grade": "A"}, "actual": {"grade": "B"}}))
    (tmp_path / "structure_map.md").write_text(VALID_SMAP.replace("依賴：無", "依賴：calc_u"), encoding="utf-8")
    en_error(lambda: KP.check_prep(unit), "the unit dependencies form a cycle")

    # KP1: delivery differs from the expected result, then a pending decision
    (tmp_path / "structure_map.md").write_text(VALID_SMAP, encoding="utf-8")
    out = en_error(lambda: KP.check_prep(unit), "Back to the Maintainer: score 95 (dry_run)")
    assert 'grade: expected "A", delivered "B"' in out
    (tmp_path / "acceptance.json").write_text(json.dumps(
        {"case": "score 95", "pending_decision": ["give a grade", "give the raw score"]}))
    en_error(lambda: KP.check_prep(unit), "For the Human Owner to decide: score 95 | give a grade or give the raw score")
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    with pytest.raises(ValueError, match="交 Human Owner 決定：score 95｜give a grade 或 give the raw score"):
        KP.check_prep(unit)

    # KP2a: design.md fields, compare-save, prompt wording, per-case precheck problems
    monkeypatch.setenv("ZHIYI_LANG", "en")
    errs = KP.parse_design_md("# calc_u\n\n### grade\n", strict=True)["errors"]
    assert errs and all("is missing `- " in e for e in errs), errs
    deep = tmp_path / "deep.py"
    deep.write_text("def grade(s):\n    if s:\n        if s > 1:\n            if s > 2:\n                if s > 3:\n"
                    "                    return 'A'\n    return 'F'\n", encoding="utf-8")
    out = en_error(lambda: KP.compare_save(unit, "grade", deep, deep), "compare-save blocked (red light)")
    assert "nesting 4" in out and "over: paths 5 > 4, nesting 4 > 3" in out
    _, perrs = kp_precheck._parse_prompt_sections("task = {}\n# write it in at most 5 lines\n")
    assert any(e.startswith("The prompt uses forbidden wording") for e in perrs), perrs
    assert "Missing the closing `# job: write the ...` section" in perrs
    problem = {"file": "cases_grade.json", "case": 2, "name": "neg", "reason": "did_not_reach_stub", "detail": ""}
    assert kp_precheck._problem_text(problem) == (
        "cases_grade.json case 2 (neg): the call did not reach the function body (wrong argument count, types or syntax)")
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    assert kp_precheck._problem_text(problem) == "cases_grade.json 第 2 題（neg）：呼叫沒有走到函式本體（參數個數、型別或寫法不對）"
