"""Regression tests for slimmed Cold Auditor prompt and fail-closed incremental `audit --only`."""
from __future__ import annotations

import json
from pathlib import Path

from zhiyi.cli import main as cli_main
from zhiyi.pipeline import audit_kp
from zhiyi.pipeline import kp_audit_pack


def _make_unit(tmp_path: Path) -> Path:
    prod = tmp_path / "demo_prod"
    unit = prod / "units" / "calc_core"
    unit.mkdir(parents=True)
    (prod / "structure_map.md").write_text("# Demo Map\nUNIQUE_MAP_MARKER\n", encoding="utf-8")
    (unit / "mode.txt").write_text("language: python\n", encoding="utf-8")
    (unit / "spec.md").write_text(
        "# calc_core\n\n## Requirements\n1. Add two numbers\n2. Subtract two numbers\n",
        encoding="utf-8",
    )
    (unit / "design.md").write_text(
        "# calc_core\n\n"
        "### add\n- 拿到：a: int, b: int\n- 交出：int\n- 要做的事：return a + b\n- 例子：add(1, 2) -> 3\n\n"
        "### sub\n- 拿到：a: int, b: int\n- 交出：int\n- 要做的事：return a - b\n- 例子：sub(5, 2) -> 3\n\n"
        "## Requirement Coverage\n- 1: add\n- 2: sub\n",
        encoding="utf-8",
    )
    (unit / "cases_add.json").write_text(
        json.dumps({"函式": "add", "題": [{"名字": "basic_add", "參數": [1, 2], "預期": 3}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    (unit / "cases_sub.json").write_text(
        json.dumps({"函式": "sub", "題": [{"名字": "basic_sub", "參數": [5, 2], "預期": 3}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    return unit


def _mock_cloud_auditor(monkeypatch, responses: list[str], captured: list[tuple[str, str]]):
    monkeypatch.setattr(audit_kp.zhiyi_config, "get_slot", lambda role, folder=None: {
        "mode": "command", "command": ["echo", "stub"], "timeout": 10,
    })
    monkeypatch.setattr(audit_kp.command_backend, "validate_command_slot", lambda slot, label="": (["echo"], 10))
    idx = {"i": 0}

    def fake_run(slot, sys_p, usr_p, label=""):
        captured.append((sys_p, usr_p))
        out = responses[min(idx["i"], len(responses) - 1)]
        idx["i"] += 1
        return out, {}

    monkeypatch.setattr(audit_kp.command_backend, "run_command_slot", fake_run)


def test_slimmed_prompt_drops_redundancy_taste_and_keeps_contracts():
    sys_en, _ = kp_audit_pack.build_audit_messages("u", "map", "spec", "design", reqs=[("1", "r1")], lang="en")
    sys_zh, _ = kp_audit_pack.build_audit_messages("u", "map", "spec", "design", reqs=[("1", "r1")], lang="zh-TW")
    assert "Redundancy or Over-Engineering" not in sys_en
    assert "冗餘或過度設計" not in sys_zh
    assert "規格自身矛盾" in sys_zh
    assert "性質" in sys_en and "性質" in sys_zh


def test_incremental_only_slices_prompt_and_records_pass(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    unit = _make_unit(tmp_path)
    captured: list[tuple[str, str]] = []
    _mock_cloud_auditor(
        monkeypatch,
        [
            "REQ-1: PASS - ok\nREQ-2: PASS - ok\nVERDICT: PASS",
            "REQ-1: PASS - revised add ok\nVERDICT: PASS",
        ],
        captured,
    )

    # Full audit creates baseline + .audit_pass.json
    ok_full, _ = audit_kp.run_audit(str(unit))
    assert ok_full is True
    assert (unit / audit_kp.AUDIT_BASELINE_FILE).is_file()
    assert "UNIQUE_MAP_MARKER" in captured[0][1]

    # Revise only `add` and run incremental --only add
    (unit / "cases_add.json").write_text(
        json.dumps({"函式": "add", "題": [{"名字": "basic_add", "參數": [2, 3], "預期": 5}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    ok_inc, summary_inc = audit_kp.run_audit(str(unit), only_fns=["add"])
    assert ok_inc is True
    assert "(--only add)" in summary_inc
    inc_sys, inc_usr = captured[1]
    assert "focused incremental audit" in inc_sys
    assert "性質" in inc_sys
    assert "UNIQUE_MAP_MARKER" not in inc_usr
    assert "### add" in inc_usr and "### sub" not in inc_usr
    assert "REQ-1" in inc_usr and "REQ-2" not in inc_usr
    assert "cases_add.json" in inc_usr and "cases_sub.json" not in inc_usr
    assert (unit / ".audit_pass.json").is_file()


def test_incremental_only_fail_closed_guards(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    unit = _make_unit(tmp_path)
    captured: list[tuple[str, str]] = []

    # 1. No prior full audit baseline -> reject
    try:
        audit_kp.run_audit(str(unit), only_fns=["add"])
        raise AssertionError("expected ValueError without baseline")
    except ValueError as exc:
        assert "prior full audit baseline" in str(exc)

    # 2. Multi-FLAG full audit -> --only covering only 1 of 2 flagged REQs must be rejected
    _mock_cloud_auditor(
        monkeypatch,
        ["REQ-1: FLAG [AUTO_FIX] - bad add\nREQ-2: FLAG [AUTO_FIX] - bad sub\nVERDICT: FLAG"],
        captured,
    )
    ok_flag, _ = audit_kp.run_audit(str(unit))
    assert ok_flag is False
    assert not (unit / ".audit_pass.json").is_file()
    try:
        audit_kp.run_audit(str(unit), only_fns=["add"])
        raise AssertionError("expected ValueError for unresolved REQ-2 outside --only")
    except ValueError as exc:
        assert "REQ-2" in str(exc)

    # 3. Pass full audit, then mutate untouched `sub` -> --only add must fail closed
    _mock_cloud_auditor(monkeypatch, ["REQ-1: PASS - ok\nREQ-2: PASS - ok\nVERDICT: PASS"], captured)
    assert audit_kp.run_audit(str(unit))[0] is True
    (unit / "cases_sub.json").write_text(
        json.dumps({"函式": "sub", "題": [{"名字": "tampered", "參數": [9, 1], "預期": 8}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    try:
        audit_kp.run_audit(str(unit), only_fns=["add"])
        raise AssertionError("expected ValueError for untouched sub change")
    except ValueError as exc:
        assert "sub" in str(exc)

    # 4. Unknown function name -> fail closed
    try:
        audit_kp.run_audit(str(unit), only_fns=["nonexistent"])
        raise AssertionError("expected ValueError for unknown function")
    except ValueError as exc:
        assert "nonexistent" in str(exc)


def test_parse_audit_argv_and_cli_packing():
    assert audit_kp._parse_audit_argv(["units/u"]) == ("units/u", [])
    assert audit_kp._parse_audit_argv(["units/u", "--only", "a, b,a"]) == ("units/u", ["a", "b"])
    assert audit_kp._parse_audit_argv(["units/u", "--only=a,b"]) == ("units/u", ["a", "b"])
    assert cli_main._pack_legacy_args("audit", ["units/u"]) == ["units/u", ""]
    assert cli_main._pack_legacy_args("audit", ["units/u", "--only", "a,b"]) == ["units/u", "--only a,b"]
    for bad in ([], ["units/u", "--only"], ["units/u", "--only="], ["units/u", "--bogus"]):
        try:
            audit_kp._parse_audit_argv(bad)
            raise AssertionError(f"expected ValueError for {bad}")
        except ValueError:
            pass


def test_incremental_only_blocks_unscoped_flag_missing_reqs_and_orphan_cases(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    unit = _make_unit(tmp_path)
    captured: list[tuple[str, str]] = []

    # A. Prior full audit FLAG with invalid_flag (no REQ cited) -> --only must reject
    _mock_cloud_auditor(monkeypatch, ["Spec looks shaky.\nVERDICT: FLAG"], captured)
    assert audit_kp.run_audit(str(unit))[0] is False
    try:
        audit_kp.run_audit(str(unit), only_fns=["add"])
        raise AssertionError("expected ValueError for unscoped FLAG")
    except ValueError as exc:
        assert "unscoped FLAG" in str(exc)

    # B. Prior full audit skipped REQ-2 (missing_reqs=["2"]) -> --only add must reject
    _mock_cloud_auditor(monkeypatch, ["REQ-1: PASS - ok\nVERDICT: PASS"], captured)
    assert audit_kp.run_audit(str(unit))[0] is False
    try:
        audit_kp.run_audit(str(unit), only_fns=["add"])
        raise AssertionError("expected ValueError for missing REQ-2")
    except ValueError as exc:
        assert "REQ-2" in str(exc)

    # C. Full PASS, then add orphan cases_stray.json -> --only add must reject
    _mock_cloud_auditor(monkeypatch, ["REQ-1: PASS - ok\nREQ-2: PASS - ok\nVERDICT: PASS"], captured)
    assert audit_kp.run_audit(str(unit))[0] is True
    (unit / "cases_stray.json").write_text('{"函式": "stray", "題": []}\n', encoding="utf-8")
    try:
        audit_kp.run_audit(str(unit), only_fns=["add"])
        raise AssertionError("expected ValueError for orphan cases_stray.json")
    except ValueError as exc:
        assert "stray" in str(exc)
    (unit / "cases_stray.json").unlink()

    # D. Incremental --only add returns FLAG -> baseline must NOT absorb failed add's new hash
    (unit / "cases_add.json").write_text(
        json.dumps({"函式": "add", "題": [{"名字": "broken_add", "參數": [1, 1], "預期": 99}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    _mock_cloud_auditor(monkeypatch, ["REQ-1: FLAG [AUTO_FIX] - wrong expected\nVERDICT: FLAG"], captured)
    assert audit_kp.run_audit(str(unit), only_fns=["add"])[0] is False
    # Trying --only sub afterward must still fail closed because `add` changed vs baseline
    try:
        audit_kp.run_audit(str(unit), only_fns=["sub"])
        raise AssertionError("expected ValueError because failed add hash must not be blessed")
    except ValueError as exc:
        assert "add" in str(exc)


def _make_big_unit(tmp_path: Path, n: int) -> Path:
    unit = tmp_path / "big_prod" / "units" / "big_core"
    unit.mkdir(parents=True)
    (unit / "mode.txt").write_text("language: python\n", encoding="utf-8")
    reqs = "".join(f"{i}. Function f{i} returns {i}\n" for i in range(1, n + 1))
    (unit / "spec.md").write_text(f"# big_core\n\n## Requirements\n{reqs}", encoding="utf-8")
    blocks = "".join(
        f"### f{i}\n- 拿到：x: int\n- 交出：int\n- 要做的事：return {i}\n- 例子：f{i}(0) -> {i}\n\n" for i in range(1, n + 1)
    )
    cov = "".join(f"- {i}: f{i}\n" for i in range(1, n + 1))
    (unit / "design.md").write_text(f"# big_core\n\n{blocks}## Requirement Coverage\n{cov}", encoding="utf-8")
    for i in range(1, n + 1):
        (unit / f"cases_f{i}.json").write_text(
            json.dumps({"函式": f"f{i}", "題": [{"名字": "t", "參數": [0], "預期": i}]}), encoding="utf-8",
        )
    return unit


def _pass_all(reqs) -> str:
    return "".join(f"REQ-{r}: PASS - ok\n" for r in reqs) + "VERDICT: PASS"


def test_more_than_ten_functions_halved_into_two_batches(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    unit = _make_big_unit(tmp_path, 12)
    captured: list[tuple[str, str]] = []
    _mock_cloud_auditor(monkeypatch, [_pass_all(range(1, 7)), _pass_all(range(7, 13))], captured)
    ok, summary = audit_kp.run_audit(str(unit))
    assert ok is True
    assert len(captured) == 2
    first, second = captured[0][1], captured[1][1]
    assert first.startswith("Batch 1/2") and second.startswith("Batch 2/2")
    assert "### f6\n" in first and "### f7\n" not in first
    assert "### f7\n" in second and "### f6\n" not in second
    assert "REQ-6:" in first and "REQ-7:" not in first
    assert "cases_f12.json" in second and "cases_f12.json" not in first
    assert "Batch 1/2" in summary and "Batch 2/2" in summary
    assert (unit / ".audit_pass.json").is_file()


def test_ten_functions_stay_one_batch_and_one_flagged_half_fails_all(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    captured: list[tuple[str, str]] = []
    small = _make_big_unit(tmp_path / "a", 10)
    _mock_cloud_auditor(monkeypatch, [_pass_all(range(1, 11))], captured)
    assert audit_kp.run_audit(str(small))[0] is True
    assert len(captured) == 1 and not captured[0][1].startswith("Batch")

    big = _make_big_unit(tmp_path / "b", 11)
    captured.clear()
    flagged = "".join(f"REQ-{r}: PASS - ok\n" for r in range(7, 11)) + "REQ-11: FLAG [AUTO_FIX] - bad\nVERDICT: FLAG"
    _mock_cloud_auditor(monkeypatch, [_pass_all(range(1, 7)), flagged], captured)
    ok, _ = audit_kp.run_audit(str(big))
    assert ok is False and len(captured) == 2
    assert not (big / ".audit_pass.json").is_file()
    base = json.loads((big / audit_kp.AUDIT_BASELINE_FILE).read_text(encoding="utf-8"))
    assert base["flagged_reqs"] == ["11"]
