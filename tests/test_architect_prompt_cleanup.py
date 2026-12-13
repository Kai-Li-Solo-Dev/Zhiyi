"""Regression tests for stateless Architect prompt cleanup and KP3 complexity feedback."""
from __future__ import annotations

from pathlib import Path

from zhiyi.pipeline import architect_direct as arch_direct
from zhiyi.pipeline import kp_build


def test_stateless_architect_contract_has_no_impossible_cli_commands():
    py_note = arch_direct._load_architect_skill_excerpt("python")
    assert "Architect" in py_note
    assert "CCN <= 6" in py_note
    assert "<= 25 lines" in py_note
    # Must NOT ask a tool-less Architect to run CLI commands or compare-save
    assert "compare-save" not in py_note
    assert "zhiyi check-prep" not in py_note
    assert "zhiyi audit" not in py_note

    rs_note = arch_direct._load_architect_skill_excerpt("rust")
    assert "CCN <= 10" in rs_note
    assert "<= 40 lines" in rs_note


def test_kp3_complexity_diagnosis_omits_compare_save_and_gives_exact_only_command(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")   # checks the Chinese wording; English below
    unit = tmp_path / "demo_unit"
    unit.mkdir()
    drift = {
        "drift_warnings": [],
        "over_limit": [("check_paths", "路數 17 > 6"), ("parse_z", "路數 8 > 6")],
    }
    msg = kp_build.diagnose_failure(unit, failed_fns=[], drift_info=drift)
    assert "compare-save" not in msg
    assert "check_paths（簡單分數超線：路數 17 > 6）" in msg
    assert f"Next: zhiyi architect {unit.resolve()} --only check_paths,parse_z" in msg
    assert "check_paths (路數 17 > 6); parse_z (路數 8 > 6)" in msg


def test_kp3_diagnosis_in_english(tmp_path: Path, monkeypatch):
    """`en`: the KP3 routing says who the failure goes back to in English, with the same routes."""
    monkeypatch.setenv("ZHIYI_LANG", "en")
    unit = tmp_path / "demo_unit"
    unit.mkdir()
    drift = {"drift_warnings": [], "over_limit": [("check_paths", "paths 17 > 6")]}
    msg = kp_build.diagnose_failure(unit, failed_fns=[("parse_z", "FileNotFoundError: x.csv"), ("calc", "1 case failed")],
                                    drift_info=drift)
    assert msg.startswith("== Code Builder checkpoint diagnosis (who the failure goes back to) ==")
    assert "- parse_z (external file / sample missing) -> back to the **Maintainer**" in msg
    assert "- calc (still fails its cases after self-repair) -> back to the **Architect**" in msg
    assert "- check_paths (simplicity score over the limits: paths 17 > 6) -> back to the **Architect**" in msg
    assert not any("\u4e00" <= ch <= "\u9fff" for ch in msg.replace("外面/", ""))


def test_kp3_feedback_auto_injected_for_only_fns(tmp_path: Path, monkeypatch):
    data_root = tmp_path / "data"
    run_tag = "run1-001"
    stage_dir = data_root / "stages" / run_tag
    stage_dir.mkdir(parents=True)
    (stage_dir / "寫_code.py").write_text(
        "def messy(x):\n"
        "    if x == 1: return 1\n"
        "    if x == 2: return 2\n"
        "    if x == 3: return 3\n"
        "    if x == 4: return 4\n"
        "    if x == 5: return 5\n"
        "    if x == 6: return 6\n"
        "    return 0\n",
        encoding="utf-8",
    )
    unit = tmp_path / "demo_unit"
    unit.mkdir()
    (unit / "場.jsonl").write_text(
        '{"事件": "送", "函式": "messy", "場": "run1-001"}\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ZHIYI_DATA_DIR", str(data_root))

    block = arch_direct._collect_kp3_feedback(unit, "python", ["messy"])
    assert "KP3 measured complexity from last build" in block
    assert "- messy:" in block
    assert "paths=7/6" in block
    assert "[OVER LIMIT: paths 7 > 6]" in block

    merged = arch_direct._merge_kp3_feedback(unit, "python", ["messy"], "Keep signature stable.")
    assert "paths=7/6" in merged
    assert "Keep signature stable." in merged


def test_kp3_feedback_graceful_when_unavailable_or_broken_code(tmp_path: Path, monkeypatch):
    unit = tmp_path / "empty_unit"
    unit.mkdir()
    monkeypatch.delenv("ZHIYI_DATA_DIR", raising=False)
    assert arch_direct._collect_kp3_feedback(unit, "python", []) == ""
    assert arch_direct._collect_kp3_feedback(unit, "python", ["foo"]) == ""
    assert arch_direct._merge_kp3_feedback(unit, "python", ["foo"], "manual note") == "manual note"

    # SyntaxError in 寫_code.py must not crash architect_direct
    data_root = tmp_path / "data"
    stage_dir = data_root / "stages" / "run2-001"
    stage_dir.mkdir(parents=True)
    (stage_dir / "寫_code.py").write_text("def broken(:\n", encoding="utf-8")
    (unit / "場.jsonl").write_text('{"事件": "送", "函式": "broken", "場": "run2-001"}\n', encoding="utf-8")
    monkeypatch.setenv("ZHIYI_DATA_DIR", str(data_root))
    assert arch_direct._collect_kp3_feedback(unit, "python", ["broken"]) == ""


def test_architect_skills_subtract_impossible_cli_commands():
    repo_root = Path(__file__).resolve().parents[1]
    for rel in ("skills/architect/SKILL.md", "skills/architect/SKILL.zh-TW.md"):
        text = (repo_root / rel).read_text(encoding="utf-8")
        for forbidden in ("compare-save", "/tmp", "zhiyi check-prep", "zhiyi check-design", "zhiyi audit", "zhiyi scaffold-prompts"):
            assert forbidden not in text, f"{rel} still mentions {forbidden!r}"
        assert "<= 6" in text and "<= 25" in text
        assert "<= 10" in text and "<= 40" in text


def test_kp3_feedback_handles_malformed_jsonl_and_rust_limits(tmp_path: Path, monkeypatch):
    data_root = tmp_path / "data"
    unit = tmp_path / "rust_unit"
    unit.mkdir()
    monkeypatch.setenv("ZHIYI_DATA_DIR", str(data_root))

    # Missing keys / non-dict rows in 場.jsonl must not raise KeyError/TypeError
    (unit / "場.jsonl").write_text('{"事件": "送"}\n["bad"]\n', encoding="utf-8")
    assert arch_direct._collect_kp3_feedback(unit, "rust", ["parse"]) == ""

    # Valid Rust build uses Rust cap (10/3/40)
    stage_dir = data_root / "stages" / "r1-001"
    stage_dir.mkdir(parents=True)
    (stage_dir / "寫_code.py").write_text("pub fn parse(x: i32) -> i32 {\n    if x > 0 { 1 } else { 0 }\n}\n", encoding="utf-8")
    (unit / "場.jsonl").write_text('{"事件": "送", "函式": "parse", "場": "r1-001"}\n', encoding="utf-8")
    block = arch_direct._collect_kp3_feedback(unit, "rust", ["parse"])
    assert "- parse:" in block
    assert "/10" in block and "/40" in block
    assert "OVER LIMIT" not in block
