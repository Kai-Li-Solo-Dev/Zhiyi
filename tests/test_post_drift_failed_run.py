"""Regression tests: check_post_drift & list_needs_rebuild must not crash on failed/invalid-syntax runs."""
from __future__ import annotations

import json
from pathlib import Path

from zhiyi.pipeline import kp_build


def _setup_unit_with_run(tmp_path: Path, monkeypatch, *, passed: bool, code_text: str) -> Path:
    data_dir = tmp_path / "data"
    stages = data_dir / "stages"
    chain_name = "j1-file_problems-1210-180000"
    run_tag = f"{chain_name}-1"
    stage_dir = stages / run_tag
    stage_dir.mkdir(parents=True)
    chain_dir = stages / chain_name
    chain_dir.mkdir(parents=True)
    monkeypatch.setenv("ZHIYI_DATA_DIR", str(data_dir))

    (chain_dir / "寫_chain.json").write_text(
        json.dumps({"def": [{"標籤": run_tag, "狀態": "全過" if passed else "沒過"}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    (stage_dir / "寫_code.py").write_text(code_text, encoding="utf-8")
    check_line = "假例子檔 cases_file_problems.json｜假例子 2 對 0 不對\n" if passed else "假例子檔 cases_file_problems.json｜假例子 0 對 2 不對\n"
    (stage_dir / "寫_check.txt").write_text(check_line, encoding="utf-8")

    unit = tmp_path / "precheck_core"
    unit.mkdir()
    (unit / "mode.txt").write_text("language: python\nwriter: gemma4\n", encoding="utf-8")
    (unit / "design.md").write_text(
        "# precheck_core Design\n\n### file_problems\n"
        "- 拿到：text: str\n- 交出：list[str]\n- 要做的事：return []\n- 例子：file_problems('') -> []\n",
        encoding="utf-8",
    )
    (unit / "prompt_file_problems.txt").write_text("task = {'def': 'def file_problems(text)'}\nmust_do = []\n", encoding="utf-8")
    (unit / "場.jsonl").write_text(
        json.dumps({"函式": "file_problems", "場": run_tag, "過": passed}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return unit


def test_failed_syntax_run_does_not_block_rebuild(tmp_path: Path, monkeypatch):
    bad_fenced_code = "```python\ndef file_problems(text):\n    return []\n```\n"
    unit = _setup_unit_with_run(tmp_path, monkeypatch, passed=False, code_text=bad_fenced_code)

    drift = kp_build.check_post_drift(unit)
    assert drift["over_limit"] == []
    assert kp_build.list_needs_rebuild(unit) == ["file_problems"]


def test_unparseable_passed_run_records_fact_instead_of_crashing(tmp_path: Path, monkeypatch):
    broken_code = "def file_problems(text):\n    return [\n"
    unit = _setup_unit_with_run(tmp_path, monkeypatch, passed=True, code_text=broken_code)

    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    drift = kp_build.check_post_drift(unit)
    assert any("無法量測 file_problems" in line for line in drift["lines"])
    monkeypatch.setenv("ZHIYI_LANG", "en")
    drift = kp_build.check_post_drift(unit)
    assert any(line.startswith("⚠ Cannot measure file_problems") and "Syntax error in the draft" in line
               for line in drift["lines"]), drift["lines"]
