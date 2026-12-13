"""Regression tests for louder Maintainer anti-shortcut reminders at KP1, KP2b, and AGENTS.md."""
from __future__ import annotations

from pathlib import Path

from zhiyi import init_product as zhiyi_init
from zhiyi.pipeline import kp_audit_pack, kp_prep


def test_kp1_and_agents_md_remind_maintainer_spec_is_what_not_legacy_how(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    prod = tmp_path / "demo_prod"
    unit = prod / "units" / "core_unit"
    zhiyi_init.init_product(str(prod))
    zhiyi_init.init_unit(str(unit))

    agents_txt = (prod / "AGENTS.md").read_text(encoding="utf-8")
    assert "Spec = WHAT, Never Legacy HOW" in agents_txt
    assert "Never hand-write unit implementation files" in agents_txt

    prep_out = kp_prep.check_prep(unit)
    assert "[MAINTAINER CHECK]" in prep_out
    assert "format ONLY, not intent" in prep_out
    assert "NEVER copied legacy implementation steps" in prep_out


def test_kp2b_pass_reminds_maintainer_not_to_hand_write_core():
    verdict = {"verdict": "PASS", "report": "REQ-1: PASS\nVERDICT: PASS"}
    en_out = kp_audit_pack.format_audit_summary("core_unit", verdict, 12.3, unit_path="units/core_unit", lang="en")
    assert "zhiyi build-unit units/core_unit" in en_out
    assert "NEVER hand-write unit core code" in en_out

    zh_out = kp_audit_pack.format_audit_summary("core_unit", verdict, 12.3, unit_path="units/core_unit", lang="zh-TW")
    assert "禁止手寫單元核心程式" in zh_out
