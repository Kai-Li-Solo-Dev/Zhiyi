"""Integration tests for Zhiyi-built cli_contract_core, cli_status_core, status_io reconciliation, and v2 CLI contract."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from zhiyi import status_io
from zhiyi.cli import cli_contract_core as CC
from zhiyi.cli import cli_status_core as CS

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

    r_verify = _run_zhiyi("verify", str(REPO_ROOT), "--no-llm", "--stamp", "--json")
    assert r_verify.returncode == 0
    d_ver = json.loads(r_verify.stdout)
    assert d_ver["command"] == "verify" and d_ver["blind_spots"]

    r_unknown = _run_zhiyi("definitely-not-a-command")
    assert r_unknown.returncode == 2

    r_gate_json = _run_zhiyi("check-prep", str(REPO_ROOT / "units" / "cli_contract_core"), "--json")
    assert r_gate_json.returncode == 0
    d_gate = json.loads(r_gate_json.stdout)
    assert d_gate["command"] == "check-prep" and d_gate["passed"] is True
