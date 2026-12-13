"""Unit tests for deterministic Step 0 repo checks (`zhiyi check-repo`, `product-review`, `py` unit size)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from zhiyi.cli import fact_report, server
from zhiyi.guard import repo_checks


def test_auto_mode_skips_missing_tools(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(repo_checks.shutil, "which", lambda _name: None)
    report = repo_checks.run_repo_checks(tmp_path)
    assert report["passed"] is True
    statuses = {c["name"]: c["status"] for c in report["checks"]}
    assert statuses == {
        "complexity_ratchet": "skipped",
        "zhiyienv": "skipped",
        "zhiyilink": "skipped",
    }


def test_required_mode_fails_closed_when_missing(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(repo_checks.shutil, "which", lambda _name: None)
    report = repo_checks.run_repo_checks(
        tmp_path,
        modes={"complexity_ratchet": "required", "zhiyienv": "required", "zhiyilink": "off"},
    )
    assert report["passed"] is False
    statuses = {c["name"]: c["status"] for c in report["checks"]}
    assert statuses["complexity_ratchet"] == "failed"
    assert statuses["zhiyienv"] == "failed"
    assert statuses["zhiyilink"] == "skipped"


def test_complexity_ratchet_pass_and_fail(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(repo_checks.shutil, "which", lambda _name: None)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    ratchet = scripts / "complexity_ratchet.py"

    ratchet.write_text("print('complexity ratchet OK')\n", encoding="utf-8")
    ok_rep = repo_checks.run_repo_checks(tmp_path)
    assert ok_rep["passed"] is True
    assert ok_rep["checks"][0]["status"] == "passed"
    assert "complexity ratchet OK" in ok_rep["checks"][0]["summary"]

    ratchet.write_text("import sys\nprint('MORE COMPLEX: foo.py::bar')\nsys.exit(1)\n", encoding="utf-8")
    bad_rep = repo_checks.run_repo_checks(tmp_path)
    assert bad_rep["passed"] is False
    assert bad_rep["checks"][0]["status"] == "failed"
    with pytest.raises(ValueError, match="MORE COMPLEX"):
        repo_checks.verify_repo_checks(tmp_path)


def test_cli_tool_json_pass_and_fail(tmp_path: Path, monkeypatch):
    fake_bin = tmp_path / "fake_zhiyienv.py"
    fake_bin.write_text(
        "import json, sys\n"
        "print(json.dumps({'counts': {'aligned': 2, 'drift': 0}}))\n"
        "sys.exit(0)\n",
        encoding="utf-8",
    )

    def _fake_which(name):
        return sys.executable if name == "zhiyienv" else None

    orig_run = repo_checks.subprocess.run

    def _fake_run(cmd, **kwargs):
        if cmd[0] == sys.executable and len(cmd) >= 2 and cmd[1] == "check":
            return orig_run([sys.executable, str(fake_bin)], **kwargs)
        return orig_run(cmd, **kwargs)

    monkeypatch.setattr(repo_checks.shutil, "which", _fake_which)
    monkeypatch.setattr(repo_checks.subprocess, "run", _fake_run)

    rep = repo_checks.run_repo_checks(tmp_path)
    assert rep["passed"] is True
    zhiyienv_res = next(c for c in rep["checks"] if c["name"] == "zhiyienv")
    assert zhiyienv_res["status"] == "passed"
    assert "aligned=2" in zhiyienv_res["summary"]
    assert zhiyienv_res["json"]["counts"]["aligned"] == 2

    # Now simulate drift failure (exit 1)
    fake_bin.write_text(
        "import json, sys\n"
        "print(json.dumps({'counts': {'aligned': 1, 'drift': 1}}))\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="drift=1"):
        server.run_check_repo({"repo": str(tmp_path)})


def test_check_repo_json_output(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(repo_checks.shutil, "which", lambda _name: None)
    out = server.run_check_repo({"repo": str(tmp_path), "json": True})
    parsed = json.loads(out)
    assert parsed["passed"] is True
    assert len(parsed["checks"]) == 3


def test_py_report_shows_unit_size_ceiling(monkeypatch):
    monkeypatch.setenv("ZHIYI_MAX_FUNCTIONS_PER_UNIT", "20")
    ok_line = fact_report._unit_size_line({"函式": [f"f{i}" for i in range(12)]}, {})
    assert "12/20" in ok_line and "PASS" in ok_line
    over_line = fact_report._unit_size_line({"函式": [f"f{i}" for i in range(25)]}, {})
    assert "25/20" in over_line and "⚠" in over_line


def test_zhiyilink_missing_baseline_skips_in_auto_and_fails_in_required(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(repo_checks.shutil, "which", lambda name: "/usr/bin/zhiyilink" if name == "zhiyilink" else None)
    rep_auto = repo_checks.run_repo_checks(tmp_path, modes={"zhiyilink": "auto"})
    zl_auto = next(c for c in rep_auto["checks"] if c["name"] == "zhiyilink")
    assert rep_auto["passed"] is True
    assert zl_auto["status"] == "skipped"
    assert "no .zhiyilink.json baseline" in zl_auto["summary"]

    rep_req = repo_checks.run_repo_checks(tmp_path, modes={"zhiyilink": "required"})
    zl_req = next(c for c in rep_req["checks"] if c["name"] == "zhiyilink")
    assert rep_req["passed"] is False
    assert zl_req["status"] == "failed"

