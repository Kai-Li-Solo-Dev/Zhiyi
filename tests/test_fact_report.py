"""事實報告的檢查：拿做完的真場次比（kai 11/19：改工具要拿做過的驗；11/22：壞消息一行都不能少、來源的字原樣貼）。

跑法：cd ~/harness/tools/出口 && ~/harness/.venv/bin/python -m pytest -q test_事實報告.py
"""
import json
import os
import pytest

from zhiyi.cli import fact_report as R   # noqa: E402

from zhiyi.metrics import question_trace   # noqa: E402


@pytest.fixture(autouse=True)
def _zh_tw(monkeypatch):
    """These checks read the zh-TW text word for word; the English output has its own tests below."""
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")


def bad_lines(text):
    found = []
    for line in text.splitlines():
        if line.startswith("  - ") and line.rstrip().endswith("不對"):
            found.append(line)
    return found


@pytest.mark.skipif(
    not os.environ.get("HARNESS_FULL_HISTORY_TEST"),
    reason="掃描全歷史場次耗時長；需實測時設 HARNESS_FULL_HISTORY_TEST=1",
)
def test_every_run_reports_and_keeps_every_bad_line():
    """每一場都印得出報告；有 寫_check.json 的，沒過的行數＝原始檔記的（假例子不對＋規則不符合）。"""
    for folder in sorted(R.stages().iterdir()):
        if not folder.is_dir():
            continue
        text = R.report(folder.name)
        check = R.read_json(folder / "寫_check.json")
        if check is None:
            continue
        want = (check.get("假例子不對") or 0) + (check.get("規則不符合") or 0)
        assert len(bad_lines(text)) == want, folder.name


@pytest.fixture
def fake_stages(tmp_path, monkeypatch):
    """建立獨立於本機歷史資料的合成 stages 目錄（CI / 任何開發者電腦皆可跑）。"""
    data_dir = tmp_path / "zhiyi_data"
    stages = data_dir / "stages"
    stages.mkdir(parents=True)
    monkeypatch.setenv("ZHIYI_DATA_DIR", str(data_dir))

    # 1. 完整成功場次（含推理自問句）
    r1 = stages / "demo-pass-1"
    r1.mkdir()
    (r1 / "寫_check.txt").write_text("假例子 2 對 0 不對\n  - case_a：對\n", encoding="utf-8")
    (r1 / "寫_code.py").write_text("def add_one(x):\n    return x + 1\n", encoding="utf-8")
    (r1 / "寫_設定.json").write_text(
        json.dumps({"模型": "gemma4-e4b", "語言": "python", "花費美元": 0.0}, ensure_ascii=False),
        encoding="utf-8",
    )
    events = [
        {"type": "thinking", "text": "Wait should this helper return None when input is empty?"},
        {"type": "tool_call", "tool": "write"},
        {"type": "thinking", "text": "Did the check pass after fixing the return type?"},
    ]
    (r1 / "dsh_events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")

    chain_dir = stages / "demo-pass"
    chain_dir.mkdir()
    (chain_dir / "寫_chain.json").write_text(
        json.dumps(
            {
                "說明": "hermetic test",
                "模型": "gemma4-e4b",
                "def": [{"第幾": 1, "def": "add_one", "標籤": "demo-pass-1", "狀態": "全過", "假例子": "2/2", "輪": 1, "秒": 3.2}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # 2. 沒交出程式碼的場次
    r2 = stages / "demo-empty-1"
    r2.mkdir()
    (r2 / "寫_check.txt").write_text("沒交出\n", encoding="utf-8")
    (r2 / "寫_code.py").write_text("", encoding="utf-8")
    (r2 / "寫_設定.json").write_text(json.dumps({"模型": "gemma4-e4b"}, ensure_ascii=False), encoding="utf-8")
    c2 = stages / "demo-empty"
    c2.mkdir()
    (c2 / "寫_chain.json").write_text(
        json.dumps(
            {"def": [{"第幾": 1, "def": "empty_fn", "標籤": "demo-empty-1", "狀態": "沒過", "假例子": "沒交出"}]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return stages


def test_sources_are_pasted_as_they_are(fake_stages):
    """系統檢查、程式、總表那一列、設定：來源的字原樣在報告裡。"""
    run = "demo-pass-1"
    folder = fake_stages / run
    text = R.report(run)
    assert (folder / "寫_check.txt").read_text(encoding="utf-8").rstrip("\n") in text
    assert (folder / "寫_code.py").read_text(encoding="utf-8").rstrip("\n") in text
    path, chain, row = R.chain_row(run)
    for key, value in row.items():
        assert "{}：{}".format(key, json.dumps(value, ensure_ascii=False)) in text
    for key, value in R.read_json(folder / "寫_設定.json").items():
        assert "{}：{}".format(key, json.dumps(value, ensure_ascii=False)) in text


def test_nothing_handed_in_says_so(fake_stages):
    text = R.report("demo-empty-1")
    assert "沒交出（這個檔是空的）" in text
    assert "假例子：\"沒交出\"" in text


def test_reasoning_is_never_printed(fake_stages):
    """報告裡不能有任何一句推理：拿這一場每一句自問句去找，一句都不能在。"""
    folder = fake_stages / "demo-pass-1"
    text = R.report("demo-pass-1")
    before, after = question_trace.questions_of(folder)
    assert len(before) + len(after) > 0
    for sentence in before + after:
        assert sentence not in text


def test_missing_run_names_recent_runs(fake_stages):
    try:
        R.report("沒這場")
    except ValueError as e:
        assert "沒有「沒這場」這一場" in str(e)
        assert "最近的幾場" in str(e)
    else:
        raise AssertionError("應該丟 ValueError")


def test_py_report_empty_folder_says_no_record(tmp_path, fake_stages):
    """一支 py 的報告：資料夾裡什麼都沒有，原話、函式清單、送過的函式、整支都照實說沒有紀錄，不當掉。"""
    text = R.py_report(str(tmp_path))
    assert text.count(R.none()) == 4


def test_py_report_takes_last_run_of_each_function(tmp_path, fake_stages):
    """一支 py 的報告：原話.md 整份貼上；同一個函式送兩次，數得出 2 次、用最後一次；沒有那一場也不當掉。"""
    (tmp_path / "原話.md").write_text("kai 的原話一句\n", encoding="utf-8")
    rows = [{"函式": "f", "場": "沒有這一場-1"}, {"函式": "g", "場": "沒有這一場-2"}, {"函式": "f", "場": "沒有這一場-3"}]
    (tmp_path / "場.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    text = R.py_report(str(tmp_path))
    assert "kai 的原話一句" in text
    assert "-- f：送了 2 次，下面是最後一次（沒有這一場-3）--" in text
    assert "-- g：送了 1 次，下面是最後一次（沒有這一場-2）--" in text


def test_compare_rust_and_python(tmp_path):
    from zhiyi.cli import server

    a = tmp_path / "a.rs"
    b = tmp_path / "b.rs"
    a.write_text(
        "fn pick(x: u8) -> u8 {\n"
        "    if x == 0 { return 1; }\n"
        "    if x == 1 { return 2; }\n"
        "    if x == 2 { return 3; }\n"
        "    0\n"
        "}\n",
        encoding="utf-8",
    )
    b.write_text(
        "fn pick(x: u8) -> u8 {\n"
        "    const T: [u8; 3] = [1, 2, 3];\n"
        "    *T.get(x as usize).unwrap_or(&0)\n"
        "}\n",
        encoding="utf-8",
    )
    out = server.run_compare({"a": str(a), "b": str(b)})
    assert "a.rs（Rust" in out and "b.rs（Rust" in out
    assert "比較摘要" in out
    assert "最大路數 4" in out and "最大路數 1" in out


HAN = __import__("re").compile("[\u4e00-\u9fff]")


def test_py_report_in_english_has_no_chinese(tmp_path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    monkeypatch.setattr(R, "stages", lambda: tmp_path / "stages")
    (tmp_path / "stages").mkdir()
    py = tmp_path / "unit"
    py.mkdir()
    text = R.py_report(str(py))
    for word in ("場.jsonl", "原話.md", "函式清單"):   # file names and the stored list's name are data
        text = text.replace(word, "")
    assert "no record" in text
    assert not HAN.search(text), text


def test_score_lines_in_english(tmp_path, monkeypatch):
    from zhiyi.metrics import complexity
    monkeypatch.setenv("ZHIYI_LANG", "en")
    row = {"def": "f", "路數": 9, "巢狀": 1, "行數": 10, "變數": 1}
    line = complexity.score_line(row, complexity.COMFORT, "", "", "structure: x")
    assert line.startswith("{'def': 'f', 'paths': 9")
    assert "| over: paths 9 > 6" in line and not HAN.search(line)
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    line = complexity.score_line(row, complexity.COMFORT, "", "", "結構：x")
    assert line == "{} ｜標準：路數 6、巢狀 3、行數 25 ｜超過：路數 9 > 6 ｜結構：x".format(row)


def test_scope_line_reads_an_english_heading(tmp_path):
    (tmp_path / "spec.md").write_text("# Unit\n\n## Scope & Boundaries\n\nOnly x to z.\n", encoding="utf-8")
    assert R.scope_line(tmp_path) == "Only x to z."
