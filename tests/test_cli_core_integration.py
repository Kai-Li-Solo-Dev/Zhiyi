"""Integration tests for Zhiyi-built cli_contract_core, cli_status_core, status_io reconciliation, and v2 CLI contract."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from zhiyi import status_io
from zhiyi.cli import cli_contract_core as CC
from zhiyi.cli import cli_status_core as CS
from zhiyi.cli import cli_verify_core as CV
from zhiyi.cli import commands_v2

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_zhiyi(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "zhiyi.cli.main", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_cli_contract_core_json_and_text_contract():
    parsed = CC.parse_cli_argv(["run", "--stop-after", "audit", "--json", "units/x"], ["run"], {"run": ["--stop-after"]})
    assert parsed["ok"] is True
    assert parsed["flags"] == {"stop_after": "audit", "json": True}
    assert parsed["positionals"] == ["units/x"]

    # Read-only status rule clamps exit_code 1 -> 0
    raw = {"command": "status", "target": "Zunft", "passed": False, "exit_code": 1, "next": "zhiyi verify ."}
    norm = CC.normalize_result(raw)
    assert norm["passed"] is True and norm["exit_code"] == 0

    rendered_json = json.loads(CC.render_result(raw, as_json=True))
    assert rendered_json["command"] == "status"
    assert rendered_json["exit_code"] == 0
    assert rendered_json["next"] == "zhiyi verify ."

    rendered_txt = CC.render_result(raw, as_json=False)
    assert rendered_txt.startswith("[PASS] status Zunft [zero-LLM]")
    assert "Next: zhiyi verify ." in rendered_txt


def test_cli_status_core_reconcile_and_read_only_log():
    stages = [{"key": "kp2a", "status": "pending"}, {"key": "kp3", "status": "fail", "error": {"headline": "err"}}]
    sha = "a" * 64
    reconciled = CS.reconcile_unit_stages(stages, sha, manifest_mtime=100.0, log_mtime=99.0)
    assert all(s["status"] == "pass" for s in reconciled)

    rebuilding = CS.reconcile_unit_stages(stages, sha, manifest_mtime=100.0, log_mtime=105.0)
    assert rebuilding[1]["status"] == "fail"

    lines = [
        '{"函式": "fn_a", "全過": false}',
        '{"函式": "fn_a", "全過": false}',
        '{"函式": "fn_a", "全過": false}',
        '{"函式": "fn_a", "全過": true}',
        "not json",
    ]
    runs = CS.parse_run_log_lines(lines)
    assert runs == {"fn_a": {"sent": 4, "passed": True, "drift": True}}


def test_status_io_reconciles_manifest_and_is_read_only(tmp_path):
    udir = tmp_path / "units" / "demo_u"
    udir.mkdir(parents=True)
    (udir / "spec.md").write_text("# demo\n", encoding="utf-8")
    (udir / "mode.txt").write_text("language: python\n", encoding="utf-8")
    (udir / ".build_manifest.json").write_text(
        json.dumps({"unit": "demo_u", "file": "demo_u.py", "sha256": "b" * 64}),
        encoding="utf-8",
    )
    (udir / "場.jsonl").write_text('{"函式": "f1", "全過": true}\n', encoding="utf-8")
    runs = status_io.read_unit_runs(udir)
    assert runs == {"f1": {"sent": 1, "passed": True, "drift": False}}
    assert not (udir / "報告.txt").exists()


def test_cli_v2_commands_and_exit_codes():
    r_setup = _run_zhiyi("setup", "--preset", "gemini-cli", "--gate", "on", "--json")
    assert r_setup.returncode == 0
    d_setup = json.loads(r_setup.stdout)
    assert d_setup["command"] == "setup" and d_setup["passed"] is True

    r_run_missing = _run_zhiyi("run", "--json")
    assert r_run_missing.returncode == 2
    d_err = json.loads(r_run_missing.stdout)
    assert d_err["exit_code"] == 2 and d_err["owner"] == "ENV"

    r_verify = _run_zhiyi("verify", str(REPO_ROOT), "--no-llm", "--stamp", "--dry-run", "--json")
    assert r_verify.returncode == 0
    d_ver = json.loads(r_verify.stdout)
    assert d_ver["command"] == "verify" and d_ver["blind_spots"]

    r_verify_dry = _run_zhiyi("verify", str(REPO_ROOT), "--no-llm", "--dry-run")
    assert r_verify_dry.returncode == 0
    assert r_verify_dry.stdout.startswith("[PLAN] verify")
    assert f"Next: zhiyi verify {REPO_ROOT} --no-llm" in r_verify_dry.stdout

    r_unknown = _run_zhiyi("definitely-not-a-command")
    assert r_unknown.returncode == 2

    r_gate_json = _run_zhiyi("check-prep", str(REPO_ROOT / "units" / "cli_contract_core"), "--json")
    assert r_gate_json.returncode == 0
    d_gate = json.loads(r_gate_json.stdout)
    assert d_gate["command"] == "check-prep" and d_gate["passed"] is True


def test_dogfood_3_roots_verdict_multidir_help_and_summary(tmp_path):
    # Root A1: VERDICT: PASS recognized alongside [PASS]
    assert CV.is_audit_pass("VERDICT: PASS\n\n# Audit report\n") is True
    assert CV.is_audit_pass("[PASS] kp-audit demo (10s)\n") is True
    assert CV.is_audit_pass("VERDICT: FLAG\n") is False

    # Root A2: audit-product JSON summary.text extracted cleanly (never bare `{`)
    audit_json = json.dumps({"summary": {"ok": True, "text": "[PASS] Product Audit — 0 issues"}})
    assert CV.summarize_subcmd_output(audit_json, "") == "[PASS] Product Audit — 0 issues"

    # Root A3: mixed-language repo (empty units/ + rust_units/ + py工作/) finds all units
    (tmp_path / "units").mkdir()
    rust_u = tmp_path / "rust_units" / "core_verdict"
    rust_u.mkdir(parents=True)
    (rust_u / "mode.txt").write_text("language: rust\n", encoding="utf-8")
    (rust_u / "spec.md").write_text("# rust\n", encoding="utf-8")
    (rust_u / "audit_report.md").write_text("VERDICT: PASS\n", encoding="utf-8")

    py_u = tmp_path / "py工作" / "hygiene_rules"
    py_u.mkdir(parents=True)
    (py_u / "mode.txt").write_text("language: python\n", encoding="utf-8")
    (py_u / "spec.md").write_text("# py\n", encoding="utf-8")
    (py_u / "audit_report.md").write_text("VERDICT: PASS\n", encoding="utf-8")

    s_rust = status_io._scan_unit(tmp_path, "core_verdict", None)
    assert s_rust["lang"] == "rust"
    assert s_rust["stages"]["kp2b"]["status"] == "pass"

    s_py = status_io._scan_unit(tmp_path, "hygiene_rules", None)
    assert s_py["lang"] == "python"
    assert s_py["stages"]["kp2b"]["status"] == "pass"

    # Root C: every v2 command appears in zhiyi --help
    r_help = _run_zhiyi("--help")
    assert r_help.returncode == 0
    for cmd_name in commands_v2.V2_COMMANDS:
        assert f"  {cmd_name}" in r_help.stdout
