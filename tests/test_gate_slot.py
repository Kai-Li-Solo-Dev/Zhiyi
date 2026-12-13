"""Tests for [models.gate] command/API dispatch and structure_map rule loading in zhiyi gate diff."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from zhiyi.scout import gate


def _git(repo: Path, *args: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Tester",
        "GIT_AUTHOR_EMAIL": "tester@example.com",
        "GIT_COMMITTER_NAME": "Tester",
        "GIT_COMMITTER_EMAIL": "tester@example.com",
    }
    res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
    assert res.returncode == 0, res.stderr


def test_gate_diff_dispatches_to_command_slot_with_structure_map(tmp_path: Path, monkeypatch):
    repo = tmp_path / "big_app"
    repo.mkdir()
    _git(repo, "init")
    (repo / "structure_map.md").write_text("# big_app\n## 4. Units\n1. core (lang: python | deps: none): pure\n", encoding="utf-8")
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")

    # Modify app.py so git diff HEAD is non-empty
    (repo / "app.py").write_text("x = 2\n", encoding="utf-8")

    cfg = tmp_path / "zhiyi.toml"
    cfg.write_text(
        '[zhiyi]\nlang = "en"\nmode = "cloud"\n\n'
        '[models.gate]\nmode = "command"\ncommand = ["claude", "-p", "--tools", "", "--setting-sources", "project"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ZHIYI_CONFIG", str(cfg))

    captured: dict[str, str] = {}

    def _fake_cmd(slot, sys_p, usr_p, label="gate"):
        captured["label"] = label
        captured["cmd0"] = slot["command"][0]
        captured["usr_p"] = usr_p
        return json.dumps({"checks": [{"rule_id": "R1", "result": "PASS", "evidence": "safe edit"}]}), 1.2

    monkeypatch.setattr(gate.command_backend, "validate_command_slot", lambda slot, label="gate": None)
    monkeypatch.setattr(gate.command_backend, "run_command_slot", _fake_cmd)
    monkeypatch.setattr(gate, "_ensure_server", lambda: (_ for _ in ()).throw(AssertionError("should not touch local GPU")))

    out = gate.run_gate_diff(str(repo))
    assert out.startswith("VERDICT: PASS")
    assert "[gate-diff:command:claude]" in out
    assert captured["label"] == "gate"
    assert captured["cmd0"] == "claude"
    assert "STRUCTURE MAP (structure_map.md):" in captured["usr_p"]
    assert "GIT DIFF:" in captured["usr_p"]


def test_gate_diff_includes_guard_layers(tmp_path: Path, monkeypatch):
    repo = tmp_path / "layered_app"
    repo.mkdir()
    _git(repo, "init")
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")
    (repo / "app.py").write_text("x = 2\n", encoding="utf-8")

    cfg = tmp_path / "zhiyi.toml"
    cfg.write_text(
        '[zhiyi]\nlang = "en"\nmode = "cloud"\n\n'
        '[models.gate]\nmode = "command"\ncommand = ["claude", "-p", "--tools", "", "--setting-sources", "project"]\n\n'
        '[guard]\nshell = ["app.py"]\nstrict = ["core/*.py"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ZHIYI_CONFIG", str(cfg))

    captured: dict[str, str] = {}

    def _fake_cmd(slot, sys_p, usr_p, label="gate"):
        captured["usr_p"] = usr_p
        return json.dumps({"checks": [{"rule_id": "R1", "result": "PASS", "evidence": "ok"}]}), 0.5

    monkeypatch.setattr(gate.command_backend, "validate_command_slot", lambda slot, label="gate": None)
    monkeypatch.setattr(gate.command_backend, "run_command_slot", _fake_cmd)

    out = gate.run_gate_diff(str(repo))
    assert out.startswith("VERDICT: PASS")
    assert "GUARD LAYERS ([guard]):" in captured["usr_p"]
    assert "shell: ['app.py']" in captured["usr_p"]


def test_gate_map_dispatches_and_aggregates_block_flag_pass(tmp_path: Path, monkeypatch):
    from zhiyi.cli import server

    repo = tmp_path / "map_app"
    repo.mkdir()
    smap = repo / "structure_map.md"
    smap.write_text("# map_app\n## 1. Reference Structure\nref\n## 4. Units\n1. core (lang: python | deps: none): pure\n", encoding="utf-8")
    (repo / "acceptance.json").write_text('{"case": "demo"}\n', encoding="utf-8")

    cfg = tmp_path / "zhiyi.toml"
    cfg.write_text(
        '[zhiyi]\nlang = "en"\nmode = "cloud"\n\n'
        '[models.gate]\nmode = "command"\ncommand = ["claude", "-p", "--tools", "", "--setting-sources", "project"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ZHIYI_CONFIG", str(cfg))
    monkeypatch.setattr(gate.command_backend, "validate_command_slot", lambda slot, label="gate": None)
    monkeypatch.setattr(gate, "_ensure_server", lambda: (_ for _ in ()).throw(AssertionError("should not touch local GPU")))

    captured: dict[str, str] = {}

    def _fake_block(slot, sys_p, usr_p, label="gate"):
        captured["sys_p"] = sys_p
        captured["usr_p"] = usr_p
        return json.dumps({
            "verdict": "PASS",  # intentionally wrong to verify deterministic BLOCK override
            "findings": [
                {"severity": "FLAG", "rule_id": "F1", "evidence": "minor note"},
                {"severity": "BLOCK", "rule_id": "B1", "evidence": "local patchwork"},
            ],
        }), 1.1

    monkeypatch.setattr(gate.command_backend, "run_command_slot", _fake_block)
    out = server.run_gate_tool({"mode": "map", "target": str(repo)})
    assert out.startswith("VERDICT: BLOCK")
    assert "[BLOCK] B1: local patchwork" in out
    assert "[gate-map:command:claude]" in out
    assert "NO REWRITE PROPOSALS" in captured["sys_p"]
    assert "STRUCTURE MAP (structure_map.md):" in captured["usr_p"]
    assert "ACCEPTANCE (acceptance.json):" in captured["usr_p"]

    # Direct file path target + clean PASS
    monkeypatch.setattr(
        gate.command_backend,
        "run_command_slot",
        lambda slot, sys_p, usr_p, label="gate": (json.dumps({"verdict": "PASS", "findings": []}), 0.8),
    )
    out_pass = gate.run_gate_map(str(smap))
    assert out_pass.startswith("VERDICT: PASS")

    # Minor NOTE / FLAG observations do not block PASS (overall fit, no major problems)
    monkeypatch.setattr(
        gate.command_backend,
        "run_command_slot",
        lambda slot, sys_p, usr_p, label="gate": (
            json.dumps({
                "verdict": "FLAG",
                "findings": [
                    {"severity": "NOTE", "rule_id": "N1", "evidence": "minor optional suggestion"},
                    {"severity": "FLAG", "rule_id": "F1", "evidence": "non-blocking observation"},
                ],
            }),
            0.7,
        ),
    )
    out_note = gate.run_gate_map(str(smap))
    assert out_note.startswith("VERDICT: PASS")
    assert "[NOTE] N1: minor optional suggestion" in out_note
    assert "[FLAG] F1: non-blocking observation" in out_note
    assert "HELP, DO NOT FORCE" in captured["sys_p"]
    assert "NOT THE COLD AUDITOR (KP2b)" in captured["sys_p"]
    assert "JUDGE AGAINST USAGE" in captured["sys_p"]
    assert "Deliberately accepted" in captured["sys_p"]


def test_gate_map_truncated_returns_unsure_when_no_block(tmp_path: Path, monkeypatch):
    repo = tmp_path / "huge_map"
    repo.mkdir()
    smap = repo / "structure_map.md"
    smap.write_text("# huge\n" + ("x" * (gate.MAX_INPUT_BYTES + 100)), encoding="utf-8")

    cfg = tmp_path / "zhiyi.toml"
    cfg.write_text(
        '[zhiyi]\nlang = "en"\nmode = "cloud"\n\n'
        '[models.gate]\nmode = "command"\ncommand = ["claude", "-p", "--tools", "", "--setting-sources", "project"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ZHIYI_CONFIG", str(cfg))
    monkeypatch.setattr(gate.command_backend, "validate_command_slot", lambda slot, label="gate": None)
    monkeypatch.setattr(
        gate.command_backend,
        "run_command_slot",
        lambda slot, sys_p, usr_p, label="gate": (json.dumps({"verdict": "PASS", "findings": []}), 0.4),
    )

    out = gate.run_gate_map(str(smap))
    assert out.startswith("VERDICT: UNSURE")


def test_gate_diff_includes_untracked_new_files(tmp_path: Path, monkeypatch):
    repo = tmp_path / "new_file_app"
    repo.mkdir()
    _git(repo, "init")
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")
    # Add an untracked new file without git add
    (repo / "brand_new.py").write_text("SECRET = 'abc'\n", encoding="utf-8")

    cfg = tmp_path / "zhiyi.toml"
    cfg.write_text(
        '[zhiyi]\nlang = "en"\nmode = "cloud"\n\n'
        '[models.gate]\nmode = "command"\ncommand = ["claude", "-p", "--tools", "", "--setting-sources", "project"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ZHIYI_CONFIG", str(cfg))
    captured: dict[str, str] = {}

    def _fake_cmd(slot, sys_p, usr_p, label="gate"):
        captured["usr_p"] = usr_p
        return json.dumps({"checks": [{"rule_id": "R2", "result": "FAIL", "evidence": "SECRET in brand_new.py"}]}), 0.4

    monkeypatch.setattr(gate.command_backend, "validate_command_slot", lambda slot, label="gate": None)
    monkeypatch.setattr(gate.command_backend, "run_command_slot", _fake_cmd)

    out = gate.run_gate_diff(str(repo))
    assert out.startswith("VERDICT: FAIL")
    assert "brand_new.py" in captured["usr_p"]
    assert "+SECRET = 'abc'" in captured["usr_p"]


def test_gate_core_three_way_verdicts_and_padding():
    from zhiyi.scout import gate_core

    # Map: padded BLOCK still blocks; NOTE/FLAG never blocks
    assert gate_core.format_map_verdict([{"severity": " BLOCK ", "rule_id": "B1", "evidence": "bad"}], False)["verdict"] == "BLOCK"
    assert gate_core.format_map_verdict([{"severity": "NOTE", "rule_id": "N1", "evidence": "ok"}], False)["verdict"] == "PASS"
    assert gate_core.format_map_verdict([{"severity": "NOTE", "rule_id": "N1", "evidence": "ok"}], True)["verdict"] == "UNSURE"

    # Diff: 3-way Yes/No/Not-sure — null/unknown never fail-open to PASS; padded pass/fail recognized
    assert gate_core.format_diff_verdict([{"rule_id": "R1", "result": " pass "}])["verdict"] == "PASS"
    assert gate_core.format_diff_verdict([{"rule_id": "R1", "result": None}])["verdict"] == "UNSURE"
    assert gate_core.format_diff_verdict([{"rule_id": "R1", "result": "SKIP"}])["verdict"] == "UNSURE"
    assert gate_core.format_diff_verdict([{"rule_id": "R1", "result": " fail "}])["verdict"] == "FAIL"

    # Exit codes: BLOCK/FAIL -> 1, PASS/UNSURE -> 0
    assert gate_core.verdict_exit_code("VERDICT: BLOCK\n- [BLOCK] B1") == 1
    assert gate_core.verdict_exit_code("VERDICT: FAIL\n- [FAIL] R1") == 1
    assert gate_core.verdict_exit_code("VERDICT: UNSURE\n- [None] R1") == 0
    assert gate_core.verdict_exit_code("VERDICT: PASS") == 0
