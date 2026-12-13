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
