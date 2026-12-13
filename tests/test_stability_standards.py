"""公開系統穩定性標準測試（ISO/IEC 25010、OpenSSF、clig.dev、Reproducible Builds、Fail-Safe Defaults）。

全數採隔離暫存環境（Hermetic），不依賴本機歷史目錄或 GPU，每次跑 pytest 都會自動驗證：
1. Fail-Closed：壞 JSON、缺欄位、模糊審查輸出必攔截，絕不靜默放行。
2. Idempotency：重複執行 scaffold-prompts 產出 byte-for-byte 一致。
3. Reproducible Builds：assemble_py 重跑產出完全一致，且 import 不會觸發執行。
4. Invariant Preservation：design_patcher --only 不動未指定函式；kp_prep 預設寫手對齊 gemma4。
5. CLI Exit Codes & E2E Seams（clig.dev）：未知指令／壞輸入必回非 0；KP1→KP2a 實串全過。
"""
import importlib
import io
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent   # repo root
from zhiyi import config as zhiyi_config  # noqa: E402
CLI = zhiyi_config.cli_command()

from zhiyi.pipeline import keypoints as KP  # noqa: E402
from zhiyi.pipeline import audit_kp  # noqa: E402
from zhiyi.pipeline import case_contract_check  # noqa: E402
from zhiyi.pipeline import design_patcher  # noqa: E402
from zhiyi.pipeline import direct_code_pack  # noqa: E402
from zhiyi.pipeline import kp_audit_pack  # noqa: E402
from zhiyi.pipeline import kp_design  # noqa: E402
from zhiyi.pipeline import kp_prep  # noqa: E402
from zhiyi.pipeline import architect_direct  # noqa: E402
from zhiyi.pipeline import builder_direct  # noqa: E402


VALID_SMAP = (
    "# 結構圖\n"
    "## 1. 參考的結構\n- 參考做法\n"
    "## 2. 現在的結構\n- 現況\n"
    "## 3. 合我們需要的結構\n- 目標結構與實例乾跑\n"
    "## 4. 拆成的單元\n"
    "1. `u1`（語言：python｜依賴：無）：最小單元\n"
)

VALID_WORDS = (
    "# u1\n"
    "## 原話與終點\n測試目標\n"
    "## 範圍與邊界\n- 純 Python 標準庫\n"
    "## 要求\n1. 提供 `foo(x)` 回傳 x\n"
)

VALID_DESIGN = (
    "# u1 設計\n\n## 函式（1 個）\n\n### foo\n"
    "- 拿到：`x: int`\n- 交出：`int`\n- 要做的事：回傳 x\n- 例子：`1 -> 1`\n\n"
    "## 要求對到哪個函式\n- 1：foo\n"
)


def _make_valid_unit(tmp_path: Path) -> Path:
    u = tmp_path / "u1"
    u.mkdir()
    (tmp_path / "結構圖.md").write_text(VALID_SMAP, encoding="utf-8")
    (tmp_path / "產品驗收.json").write_text(
        json.dumps({"案例": "smoke", "方式": "紙上", "預期": {"a": 1}, "交付": {"a": 1}}),
        encoding="utf-8",
    )
    (u / "原話.md").write_text(VALID_WORDS, encoding="utf-8")
    (u / "模式.txt").write_text("語言：python\n誰寫：gemma4\n", encoding="utf-8")
    (u / "import.txt").write_text("", encoding="utf-8")
    (u / "設計.md").write_text(VALID_DESIGN, encoding="utf-8")
    (u / "cases_foo.json").write_text(
        json.dumps({"函式": "foo", "題": [
            {"名字": "one", "reqs": [1], "參數": [1], "預期": 1},
            {"名字": "two", "reqs": [1], "參數": [2], "預期": 2},
        ]}),
        encoding="utf-8",
    )
    return u


def test_fail_closed_audit_verdict_defaults_to_flag():
    for bad in ["", "   ", "looks good", "VERDICT: MAYBE", "VERDICT: PASS\nwait\nVERDICT: FLAG"]:
        res = kp_audit_pack.parse_audit_verdict(bad)
        assert res["ok"] is False and res["verdict"] == "FLAG"


def test_fail_closed_corrupt_json_raises_clean_value_error(tmp_path):
    u = _make_valid_unit(tmp_path)
    (tmp_path / "產品驗收.json").write_text("{corrupt", encoding="utf-8")
    with pytest.raises(ValueError):
        KP.check_prep(u)

    (tmp_path / "產品驗收.json").write_text(
        json.dumps({"案例": "smoke", "方式": "紙上", "預期": {"a": 1}, "交付": {"a": 1}}),
        encoding="utf-8",
    )
    KP.scaffold_prompts(u)
    (u / "cases_foo.json").write_text("{corrupt", encoding="utf-8")
    with pytest.raises(ValueError):
        KP.check_design(u)


def test_idempotent_scaffold_prompts(tmp_path):
    u = _make_valid_unit(tmp_path)
    KP.scaffold_prompts(u)
    first = (u / "prompt_foo.txt").read_text(encoding="utf-8")
    KP.scaffold_prompts(u)
    second = (u / "prompt_foo.txt").read_text(encoding="utf-8")
    assert first == second


def test_reproducible_assemble_and_safe_import(tmp_path):
    mod = importlib.import_module("zhiyi.pipeline.assemble_py")
    assert hasattr(mod, "main")

    py_dir = tmp_path / "u1"
    stages_dir = tmp_path / "stages"
    py_dir.mkdir()
    (stages_dir / "r1").mkdir(parents=True)
    (stages_dir / "r1-1").mkdir(parents=True)
    (py_dir / "import.txt").write_text("import json\n", encoding="utf-8")
    (py_dir / "場.jsonl").write_text(json.dumps({"函式": "a", "場": "r1-1"}) + "\n", encoding="utf-8")
    (stages_dir / "r1" / "寫_chain.json").write_text(
        json.dumps({"def": [{"標籤": "r1-1", "狀態": "全過"}]}), encoding="utf-8"
    )
    (stages_dir / "r1-1" / "寫_code.py").write_text("def a(x):\n    return x + 1\n", encoding="utf-8")

    out1 = tmp_path / "out1.py"
    out2 = tmp_path / "out2.py"
    r1 = subprocess.run([sys.executable, "-m", "zhiyi.pipeline.assemble_py", str(py_dir), str(stages_dir), str(out1)], capture_output=True, text=True)
    r2 = subprocess.run([sys.executable, "-m", "zhiyi.pipeline.assemble_py", str(py_dir), str(stages_dir), str(out2)], capture_output=True, text=True)
    assert r1.returncode == 0 and r2.returncode == 0
    assert out1.read_bytes() == out2.read_bytes()


def test_invariants_only_patch_and_default_writer(tmp_path):
    orig = (
        "# u1 設計\n\n## 函式（2 個）\n\n"
        "### keep_me\n- 拿到：`x: int`\n- 交出：`int`\n- 要做的事：原封不動\n\n"
        "### change_me\n- 拿到：`y: int`\n- 交出：`int`\n- 要做的事：舊版\n\n"
        "## 要求對到哪個函式\n- 1：keep_me\n- 2：change_me\n"
    )
    patch = "### change_me\n- 拿到：`y: int`\n- 交出：`int`\n- 要做的事：新版\n"
    merged = design_patcher.merge_design_sections(orig, patch, ["change_me"])
    assert "原封不動" in merged and "新版" in merged and "舊版" not in merged

    empty_unit = tmp_path / "default_writer_u"
    empty_unit.mkdir()
    assert KP.parse_mode(empty_unit)["writer"] == "gemma4"


def test_cli_exit_codes_and_e2e_seams(tmp_path):
    r_unk = subprocess.run([*CLI, "totally-unknown-cmd"], capture_output=True, text=True)
    assert r_unk.returncode != 0

    bad_dir = tmp_path / "missing_prep"
    bad_dir.mkdir()
    r_bad = subprocess.run([*CLI, "check-prep", str(bad_dir)], capture_output=True, text=True)
    assert r_bad.returncode != 0

    u = _make_valid_unit(tmp_path)
    from zhiyi.sandbox import backend as sandbox_backend
    if not sandbox_backend.is_available():
        pytest.skip(f"precheck / check-design need a sandbox: {sandbox_backend.probe().detail_en}")
    for sub in ("check-prep", "scaffold-prompts", "precheck", "check-design"):
        res = subprocess.run([*CLI, sub, str(u)], capture_output=True, text=True)
        assert res.returncode == 0, f"harness {sub} failed: {res.stdout} {res.stderr}"

    (u / "cases_foo.json").write_text(
        json.dumps({"函式": "foo", "題": [{"名字": "only_one", "參數": [1], "預期": 1}]}),
        encoding="utf-8",
    )
    r_bad_d = subprocess.run([*CLI, "check-design", str(u)], capture_output=True, text=True)
    assert r_bad_d.returncode != 0


class _FakeHTTPResp:
    def __init__(self, payload: dict):
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self):
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_mock_http_audit_kp_pass_flag_and_scheme_guard(tmp_path, monkeypatch):
    u = _make_valid_unit(tmp_path)
    monkeypatch.setattr(audit_kp.gemma12b_zone, "touch", lambda: None)

    # 1. 不合法 scheme 必擋（防 file:// 注入）
    monkeypatch.setattr(audit_kp.gemma12b_zone, "ensure_server", lambda idle_s=300: "file:///etc/passwd")
    with pytest.raises(ValueError, match="http://"):
        audit_kp.run_audit(str(u))

    # 2. PASS 正常放行並寫出 審查報告.md
    monkeypatch.setattr(audit_kp.gemma12b_zone, "ensure_server", lambda idle_s=300: "http://127.0.0.1:8071/v1/chat/completions")
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=180: _FakeHTTPResp({"choices": [{"message": {"content": "REQ-1: PASS - all good\nVERDICT: PASS"}}]}),
    )
    ok, summary = audit_kp.run_audit(str(u))
    assert ok is True and "[PASS]" in summary and (u / "審查報告.md").is_file()

    # 3. 模型亂回／空字串 → Fail-Closed 判 FLAG
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=180: _FakeHTTPResp({"choices": [{"message": {"content": ""}}]}),
    )
    ok2, summary2 = audit_kp.run_audit(str(u))
    assert ok2 is False and "[FLAG]" in summary2


def test_mock_http_code_direct_and_architect_direct(monkeypatch):
    # 寫_code_direct：正常直出＋strip fence
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=180: _FakeHTTPResp({
            "choices": [{"message": {"content": "```python\ndef foo(x):\n    return x\n```"}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20},
        }),
    )
    raw, dt, cost = builder_direct._call_direct("gemma4", "sys", "usr")
    assert cost == 0.0 and direct_code_pack.strip_code_fence(raw) == "def foo(x):\n    return x"

    # strip_code_fence：程式碼內含字面 ```（例如 Markdown 解析器）不可提早截斷
    fenced_with_literal = '```rust\npub fn f(s: &str) -> bool {\n    s.starts_with("```")\n}\n```'
    assert direct_code_pack.strip_code_fence(fenced_with_literal) == 'pub fn f(s: &str) -> bool {\n    s.starts_with("```")\n}'

    # 寫_code_direct：網路失敗必丟錯（Fail-Closed）
    def _boom(req, timeout=180):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    with pytest.raises(urllib.error.URLError):
        builder_direct._call_direct("gemma4", "sys", "usr")

    # 寫_architect_direct._chat_text：連續空 content 必丟 ValueError（不靜默回空字串洗壞 設計.md）
    monkeypatch.setattr(architect_direct.time, "sleep", lambda s: None)
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=300: _FakeHTTPResp({"choices": [{"message": {"content": ""}, "finish_reason": "length"}]}),
    )
    with pytest.raises(ValueError, match="空 content|empty content"):
        architect_direct._chat_text("http://127.0.0.1:8789/v1/chat/completions", "m", "k", "s", "u")


def test_zhiyi_config_cloud_mode_and_fail_closed(tmp_path, monkeypatch):
    from zhiyi import config as zhiyi_config
    from zhiyi import data_dir

    # 1. ZHIYI_CONFIG 指到不存在的檔 → Fail-Closed
    monkeypatch.setenv("ZHIYI_CONFIG", str(tmp_path / "missing.toml"))
    with pytest.raises(ValueError, match="不存在|non-existent"):
        zhiyi_config.load_config()

    # 2. 損毀 TOML → Fail-Closed
    bad_toml = tmp_path / "bad.toml"
    bad_toml.write_text("[zhiyi\nmode = ", encoding="utf-8")
    monkeypatch.setenv("ZHIYI_CONFIG", str(bad_toml))
    with pytest.raises(ValueError, match="無法解析|Failed to parse"):
        zhiyi_config.load_config()

    # 3. 合法全雲端 zhiyi.toml + ZHIYI_DATA_DIR + cloud auditor（不需啟動本地 12B）
    data_path = tmp_path / "zhiyi_data"
    data_path.mkdir()
    good_toml = tmp_path / "zhiyi.toml"
    good_toml.write_text(
        f'[zhiyi]\nmode = "cloud"\ndata_dir = "{data_path}"\n\n'
        '[models.architect]\nurl = "https://api.example.com/v1/chat/completions"\nmodel = "cloud-arch"\napi_key_env = "TEST_ZHIYI_KEY"\n\n'
        '[models.auditor]\nmode = "cloud"\nurl = "https://api.example.com/v1/chat/completions"\nmodel = "cloud-auditor"\napi_key_env = "TEST_ZHIYI_KEY"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ZHIYI_CONFIG", str(good_toml))
    monkeypatch.setenv("TEST_ZHIYI_KEY", "sk-test-123")
    monkeypatch.delenv("JUDGE1_ARCH_BACKEND", raising=False)
    monkeypatch.delenv("ZHIYI_DATA_DIR", raising=False)

    assert data_dir.where() == data_path
    url, model, key, _ = architect_direct._backend_cfg()
    assert url == "https://api.example.com/v1/chat/completions" and model == "cloud-arch" and key == "sk-test-123"

    prod_dir = tmp_path / "prod"
    prod_dir.mkdir()
    u = _make_valid_unit(prod_dir)
    monkeypatch.setattr(audit_kp.gemma12b_zone, "ensure_server", lambda idle_s=300: (_ for _ in ()).throw(AssertionError("cloud mode must not call local GPU")))
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=180: _FakeHTTPResp({"choices": [{"message": {"content": "REQ-1: PASS - ok\nVERDICT: PASS"}}]}),
    )
    ok, summary = audit_kp.run_audit(str(u))
    assert ok is True and "[PASS]" in summary


def test_init_product_and_unit_idempotent_and_pass_kp1(tmp_path, monkeypatch):
    from zhiyi import doctor as zhiyi_doctor
    from zhiyi import init_product as zhiyi_init

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setenv("ZHIYI_DATA_DIR", str(data_dir))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    # a key alone is not a model: architect and builder need a [models.*] slot (here via ZHIYI_<ROLE>_URL/_MODEL)
    monkeypatch.setenv("ZHIYI_ARCHITECT_URL", "https://api.example.com/v1/chat/completions")
    monkeypatch.setenv("ZHIYI_ARCHITECT_MODEL", "m")
    monkeypatch.setenv("ZHIYI_BUILDER_URL", "https://api.example.com/v1/chat/completions")
    monkeypatch.setenv("ZHIYI_BUILDER_MODEL", "m")
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")

    prod = tmp_path / "demo_prod"
    unit = prod / "py工作" / "core_unit"
    r1 = zhiyi_init.init_product(str(prod))
    u1 = zhiyi_init.init_unit(str(unit))
    assert "結構圖.md" in r1["created"] and "原話.md" in u1["created"]

    # 開箱不改一字必過 KP1 check-prep
    prep = KP.check_prep(unit)
    assert "PASS check-prep" in prep

    # 冪等重跑：不覆蓋已存在檔案
    (unit / "原話.md").write_text((unit / "原話.md").read_text(encoding="utf-8") + "\n<!-- keep -->\n", encoding="utf-8")
    r2 = zhiyi_init.init_product(str(prod))
    u2 = zhiyi_init.init_unit(str(unit))
    assert r2["created"] == [] and "結構圖.md" in r2["skipped"]
    assert u2["created"] == [] and "原話.md" in u2["skipped"]
    assert "<!-- keep -->" in (unit / "原話.md").read_text(encoding="utf-8")

    # Doctor 對新建產品必 PASS（stub sandbox probe 以免無 bwrap 主機干擾）
    from zhiyi.sandbox import backend as sandbox_backend
    monkeypatch.setattr(sandbox_backend, "probe", lambda **_kw: sandbox_backend.SandboxStatus(backend="bwrap", supported_platform=True, available=True, doctor_status="OK", capabilities={"network_deny": True, "write_lock": True, "home_hide": True, "pid_isolation": True, "memory_limit": True}, binary="/usr/bin/bwrap", reason=None, detail_en="bwrap (/usr/bin/bwrap)", detail_zh="bwrap (/usr/bin/bwrap)", fix_en="", fix_zh=""))
    doc = zhiyi_doctor.run_doctor([str(prod)])
    assert doc["ok"] is True


def test_zhiyi_lang_switch_and_bilingual_cli(tmp_path, monkeypatch):
    from zhiyi import config as zhiyi_config
    from zhiyi import doctor as zhiyi_doctor

    # 1. 未設 zhiyi.toml 且系統語系不在支援清單（如 ja_JP / 未設）→ 預設英文
    monkeypatch.delenv("ZHIYI_LANG", raising=False)
    monkeypatch.delenv("ZHIYI_CONFIG", raising=False)
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.setenv("LANG", "ja_JP.UTF-8")
    assert zhiyi_config.get_lang(tmp_path) == "en"

    monkeypatch.setenv("LANG", "")
    assert zhiyi_config.get_lang(tmp_path) == "en"

    # 2. set_lang 寫入 zhiyi.toml 並保留其餘設定
    cfg = tmp_path / "zhiyi.toml"
    cfg.write_text('[zhiyi]\nmode = "cloud"\n', encoding="utf-8")
    canonical, saved = zhiyi_config.set_lang("zh-TW", target_path=cfg)
    assert canonical == "zh-TW" and saved == cfg
    monkeypatch.setenv("ZHIYI_CONFIG", str(cfg))
    assert zhiyi_config.get_lang() == "zh-TW"
    assert zhiyi_config.get_runtime_mode() == "cloud"

    # 切回英文
    zhiyi_config.set_lang("en", target_path=cfg)
    assert zhiyi_config.get_lang() == "en"

    # 3. 不支援的語言代碼 → Fail-Closed
    with pytest.raises(ValueError, match="Unsupported language"):
        zhiyi_config.set_lang("fr-FR", target_path=cfg)

    # 4. 英文模式 doctor 輸出英文檢查項（含無參數 discover_repos 回歸檢查）
    data_dir = tmp_path / "d"
    data_dir.mkdir()
    monkeypatch.setenv("ZHIYI_DATA_DIR", str(data_dir))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    # a key alone is not a model: architect and builder need a [models.*] slot (here via ZHIYI_<ROLE>_URL/_MODEL)
    monkeypatch.setenv("ZHIYI_ARCHITECT_URL", "https://api.example.com/v1/chat/completions")
    monkeypatch.setenv("ZHIYI_ARCHITECT_MODEL", "m")
    monkeypatch.setenv("ZHIYI_BUILDER_URL", "https://api.example.com/v1/chat/completions")
    monkeypatch.setenv("ZHIYI_BUILDER_MODEL", "m")
    from zhiyi.sandbox import backend as sandbox_backend
    monkeypatch.setattr(sandbox_backend, "probe", lambda **_kw: sandbox_backend.SandboxStatus(backend="bwrap", supported_platform=True, available=True, doctor_status="OK", capabilities={"network_deny": True, "write_lock": True, "home_hide": True, "pid_isolation": True, "memory_limit": True}, binary="/usr/bin/bwrap", reason=None, detail_en="bwrap (/usr/bin/bwrap)", detail_zh="bwrap (/usr/bin/bwrap)", fix_en="", fix_zh=""))
    rep = zhiyi_doctor.run_doctor([str(tmp_path)])
    assert rep["lang"] == "en" and rep["ok"] is True
    assert "all guarded" in zhiyi_doctor.format_doctor(rep)
    rep_default = zhiyi_doctor.run_doctor()
    assert rep_default["lang"] == "en" and "checks" in rep_default

    # 4b. 未改 structure_map.md 範本佔位字時，Architect 入口必 Fail-Closed 擋下（強制走 structure-map skill）
    from zhiyi import init_product as zhiyi_init
    from zhiyi.pipeline import architect_direct as arch_direct
    fresh_prod = tmp_path / "fresh_prod"
    fresh_unit = fresh_prod / "units" / "core_unit"
    zhiyi_init.init_product(str(fresh_prod))
    zhiyi_init.init_unit(str(fresh_unit))
    with pytest.raises(ValueError, match="structure-map/SKILL.md"):
        arch_direct._require_real_structure_map(fresh_unit)
    assert "skills/structure-map/SKILL.md" in (fresh_prod / "AGENTS.md").read_text(encoding="utf-8")
    assert "Architect" in arch_direct._load_architect_skill_excerpt()

    # 5. CLI 英文模式下出錯不噴中文，且提供拼字建議與 --version
    import os
    cli = zhiyi_config.cli_command()
    env = {**os.environ, "ZHIYI_LANG": "en"}
    ver = subprocess.run([*cli, "--version"], capture_output=True, text=True, env=env)
    from zhiyi.cli import main as cli_main
    assert ver.returncode == 0 and f"zhiyi {cli_main.VERSION}" in ver.stdout
    typo = subprocess.run([*cli, "doctr"], capture_output=True, text=True, env=env)
    assert typo.returncode != 0 and "Did you mean: doctor" in typo.stderr and "錯誤" not in typo.stderr
    bad_args = subprocess.run([*cli, "init-product"], capture_output=True, text=True, env=env)
    assert bad_args.returncode != 0 and "Usage: zhiyi init-product <folder>" in bad_args.stderr and "錯誤" not in bad_args.stderr


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=1500))
def test_fuzz_parse_structure_map(txt):
    res = kp_prep.parse_structure_map(txt)
    assert isinstance(res, dict) and "errors" in res and "units" in res


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=1500))
def test_fuzz_parse_words_md(txt):
    res = kp_prep.parse_words_md(txt)
    assert isinstance(res, dict) and "errors" in res and "requirements" in res


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=1500))
def test_fuzz_parse_design_md(txt):
    res = kp_design.parse_design_md(txt, strict=True)
    assert isinstance(res, dict) and "functions" in res and "errors" in res


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=1500))
def test_fuzz_parse_audit_verdict(txt):
    res = kp_audit_pack.parse_audit_verdict(txt)
    assert res["verdict"] in ("PASS", "FLAG") and res["ok"] == (res["verdict"] == "PASS")


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=1500))
def test_fuzz_strip_code_fence(txt):
    assert isinstance(direct_code_pack.strip_code_fence(txt), str)


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=1500))
def test_fuzz_split_design_sections(txt):
    assert isinstance(design_patcher.split_design_sections(txt), dict)


@settings(max_examples=80, deadline=None)
@given(
    st.text(min_size=1, max_size=30),
    st.lists(st.dictionaries(st.text(max_size=10), st.one_of(st.none(), st.integers(), st.text(max_size=30))), max_size=5),
)
def test_fuzz_case_contract_check(fn_name, cases):
    assert isinstance(case_contract_check.check_exception_format(fn_name, cases), list)


def test_design_patcher_preserves_requirement_coverage_and_audit_en_and_cmd_cost(tmp_path):
    from zhiyi import cost_log

    # 1. --only targeting the LAST function must NOT drop trailing ## Requirement Coverage
    orig_with_cov = (
        "# unit\n\n### keep_me\n- 拿到：a\n- 交出：b\n- 要做的事：keep\n\n"
        "### change_me\n- 拿到：x\n- 交出：y\n- 要做的事：old\n\n"
        "## Requirement Coverage\n- 1: keep_me\n- 2: change_me\n"
    )
    patch_without_cov = "### change_me\n- 拿到：x\n- 交出：y\n- 要做的事：new_body\n"
    merged_cov = design_patcher.merge_design_sections(orig_with_cov, patch_without_cov, ["change_me"])
    assert "new_body" in merged_cov
    assert "## Requirement Coverage" in merged_cov
    assert "- 1: keep_me" in merged_cov and "- 2: change_me" in merged_cov

    # 2. English audit prompt + [HUMAN_DECISION] / [AUTO_FIX] + FLAG next-step command
    sys_en, usr_en = kp_audit_pack.build_audit_messages(
        "demo", "# smap", "# spec", "# design", reqs=[(1, "req one"), (2, "req two")], lang="en"
    )
    assert "You are a read-only cold auditor" in sys_en and "## spec.md" in usr_en
    v_flag = kp_audit_pack.parse_audit_verdict(
        "REQ-1: FLAG [HUMAN_DECISION] - spec contradiction\nREQ-2: FLAG [AUTO_FIX] - missing case\nVERDICT: FLAG",
        req_ids=[1, 2],
    )
    assert v_flag["ok"] is False
    assert v_flag["human_decision_reqs"] == ["1"]
    assert v_flag["auto_fix_reqs"] == ["2"]
    s_flag = kp_audit_pack.format_audit_summary("demo", v_flag, 1.2, unit_path="units/demo", lang="en")
    assert "zhiyi architect units/demo --only" in s_flag
    assert "max 2 automatic retries" in s_flag

    # 3. Subscription CLI mode cost shows sub (n/a) instead of misleading $0.0000
    cmd_dir = tmp_path / "cmd_cost_unit"
    cost_log.record_usage(cmd_dir, role="builder", model="command:claude", prompt_tokens=0, completion_tokens=0, elapsed_s=3.5)
    rep = cost_log.format_cost_report(cost_log.summarize_cost(cmd_dir))
    assert "sub (n/a)" in rep and "Subscription CLI" in rep
