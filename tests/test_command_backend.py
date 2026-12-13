"""Cross-platform tests for `mode = "command"` subprocess CLI backend."""
from __future__ import annotations

import json
import sys

import pytest

from zhiyi.pipeline import audit_kp  # noqa: E402
from zhiyi import command_backend  # noqa: E402
from zhiyi import doctor as zhiyi_doctor  # noqa: E402
from zhiyi.pipeline import architect_direct  # noqa: E402
from zhiyi.pipeline import builder_direct  # noqa: E402


def test_validate_command_slot_fail_closed():
    assert command_backend.is_command_slot({"mode": "command"}) is True
    assert command_backend.is_command_slot({"mode": "cloud"}) is False
    assert command_backend.is_command_slot(None) is False

    # Reject string command (no shell=True), empty list, bad timeout
    for bad in [
        {"mode": "command", "command": "claude -p"},
        {"mode": "command", "command": []},
        {"mode": "command", "command": [""]},
        {"mode": "command", "command": [sys.executable], "timeout": 0},
        {"mode": "command", "command": [sys.executable], "timeout": True},
    ]:
        with pytest.raises(ValueError):
            command_backend.validate_command_slot(bad, label="builder")


def test_run_command_slot_isolated_empty_cwd_and_fail_closed(tmp_path):
    # Verify child process runs in an empty isolated temp dir and receives stdin
    script = tmp_path / "echo_cwd.py"
    script.write_text(
        "import os, sys\n"
        "data = sys.stdin.read()\n"
        "assert os.listdir(os.getcwd()) == [], f'cwd not empty: {os.listdir(os.getcwd())}'\n"
        "assert 'SYS_TAG' in data and 'USR_TAG' in data\n"
        "print('OK_FROM_CMD')\n",
        encoding="utf-8",
    )
    out, elapsed = command_backend.run_command_slot(
        {"mode": "command", "command": [sys.executable, str(script)], "timeout": 30},
        "SYS_TAG",
        "USR_TAG",
        label="builder",
    )
    assert out == "OK_FROM_CMD" and elapsed >= 0.0

    # Non-zero exit -> fail-closed ValueError
    with pytest.raises(ValueError, match="exited with code 2"):
        command_backend.run_command_slot(
            {"mode": "command", "command": [sys.executable, "-c", "import sys; sys.exit(2)"]},
            "s",
            "u",
            label="builder",
        )

    # Empty stdout -> fail-closed ValueError
    with pytest.raises(ValueError, match="empty stdout"):
        command_backend.run_command_slot(
            {"mode": "command", "command": [sys.executable, "-c", "pass"]},
            "s",
            "u",
            label="builder",
        )

    # Missing executable -> fail-closed ValueError
    with pytest.raises(ValueError, match="not found"):
        command_backend.run_command_slot(
            {"mode": "command", "command": ["nonexistent_zhiyi_cli_xyz_12345"]},
            "s",
            "u",
            label="builder",
        )

    # Timeout -> fail-closed ValueError
    with pytest.raises(ValueError, match="timed out"):
        command_backend.run_command_slot(
            {"mode": "command", "command": [sys.executable, "-c", "import time; time.sleep(5)"], "timeout": 1},
            "s",
            "u",
            label="builder",
        )


def test_command_mode_wired_into_builder_auditor_architect_and_doctor(tmp_path, monkeypatch):
    # Mock CLI script that responds appropriately to Builder, Auditor, and Architect prompts
    mock_cli = tmp_path / "mock_ai_cli.py"
    mock_cli.write_text(
        "import sys\n"
        "prompt = sys.stdin.read()\n"
        "if '只讀冷血審查員' in prompt or 'read-only cold auditor' in prompt:\n"
        "    print('REQ-1: PASS - covered\\nVERDICT: PASS')\n"
        "elif '===FILE: cases_<fn>.json===' in prompt:\n"
        "    print('===FILE: cases_add_one.json===\\n'\n"
        "          '{\"函式\": \"add_one\", \"題\": ['\n"
        "          '{\"名字\": \"pos\", \"reqs\": [1], \"參數\": [1], \"預期\": 2}, '\n"
        "          '{\"名字\": \"zero\", \"reqs\": [1], \"參數\": [0], \"預期\": 1}]}\\n'\n"
        "          '===END===')\n"
        "elif '===FILE: import.txt===' in prompt:\n"
        "    print('===FILE: import.txt===\\n\\n'\n"
        "          '===FILE: design.md===\\n'\n"
        "          '# u1 Design\\n\\n## Functions\\n\\n### add_one\\n'\n"
        "          '- 拿到：`x: int`\\n- 交出：`int`\\n- 要做的事：return x + 1\\n- 例子：`1 -> 2`\\n\\n'\n"
        "          '## Requirement Coverage\\n- 1: add_one\\n===END===')\n"
        "else:\n"
        "    print('```python\\ndef add_one(x):\\n    return x + 1\\n```')\n",
        encoding="utf-8",
    )

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    py_exe = json.dumps(sys.executable)
    cli_str = json.dumps(str(mock_cli))
    cfg = tmp_path / "zhiyi.toml"
    cfg.write_text(
        # hybrid on purpose: if mode.txt's writer were ignored, send.sh would pick the local Gemma preset
        f'[zhiyi]\nmode = "hybrid"\nlang = "en"\ndata_dir = {json.dumps(str(data_dir))}\n\n'
        f'[models.architect]\nmode = "command"\ncommand = [{py_exe}, {cli_str}]\ntimeout = 30\n\n'
        f'[models.auditor]\nmode = "command"\ncommand = [{py_exe}, {cli_str}]\ntimeout = 30\n\n'
        f'[models.builder]\nmode = "command"\ncommand = [{py_exe}, {cli_str}]\ntimeout = 30\n\n'
        f'[models.gate]\nmode = "command"\ncommand = [{py_exe}, {cli_str}]\ntimeout = 30\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ZHIYI_CONFIG", str(cfg))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("JUDGE1_DIRECT_BACKEND", raising=False)
    monkeypatch.delenv("JUDGE1_ARCH_BACKEND", raising=False)
    monkeypatch.delenv("JUDGE1_MODEL", raising=False)
    # Never start a local model or write the author's GPU booking table from a test.
    monkeypatch.setenv("ZHIYI_LLAMA_BIN", "/bin/false")
    monkeypatch.setenv("ZHIYI_SCHEDULE_FILE", str(tmp_path / "no_schedule.md"))

    # 1. Doctor passes with zero API keys (stub sandbox probe so host bwrap absence does not mask slot checks)
    from zhiyi.sandbox import backend as sandbox_backend
    fake_ok = sandbox_backend.SandboxStatus(backend="bwrap", supported_platform=True, available=True, doctor_status="OK", capabilities={"network_deny": True, "write_lock": True, "home_hide": True, "pid_isolation": True, "memory_limit": True}, binary="/usr/bin/bwrap", reason=None, detail_en="bwrap (/usr/bin/bwrap)", detail_zh="bwrap (/usr/bin/bwrap)", fix_en="", fix_zh="")
    with monkeypatch.context() as m:   # only doctor sees the stub; steps 3-4 below really run in the sandbox
        m.setattr(sandbox_backend, "probe", lambda **_kw: fake_ok)
        doc = zhiyi_doctor.run_doctor([str(tmp_path)])
    assert doc["ok"] is True, doc
    slot_statuses = {c["name"]: c["status"] for c in doc["checks"] if c["name"].startswith("slot:")}
    assert slot_statuses == {"slot:architect": "OK", "slot:auditor": "OK", "slot:builder": "OK", "slot:gate": "OK"}

    # 2. Builder command slot works
    raw, _, cost = builder_direct._call_direct("deepseek", "sys", "write add_one")
    assert "def add_one(x):" in raw and cost == 0.0

    # 3. Architect + Auditor command slots work end-to-end on a fresh unit (check-design runs cases in the sandbox)
    if not sandbox_backend.is_available():
        pytest.skip(f"steps 3-4 need a sandbox: {sandbox_backend.probe().detail_en}")
    prod = tmp_path / "prod"
    unit = prod / "units" / "u1"
    unit.mkdir(parents=True)
    (prod / "structure_map.md").write_text(
        "# prod Structure Map\n\n## 1. Reference Structure\n- Peer: stdlib.\n\n"
        "## 2. Current Structure\n- Fresh.\n\n## 3. Target Structure\n- Pure fn.\n\n"
        "## 4. Units\n1. u1 (lang: python | deps: none): math\n",
        encoding="utf-8",
    )
    (prod / "acceptance.json").write_text(
        json.dumps({"case": "smoke", "method": "dry_run", "expected": {"ok": True}, "actual": {"ok": True}}),
        encoding="utf-8",
    )
    (unit / "mode.txt").write_text("language: python\nwriter: config\n", encoding="utf-8")
    (unit / "spec.md").write_text(
        "# u1\n\n## Goal\n- Add one.\n\n## Requirements\n1. Provide `add_one(x)` returning x + 1.\n\n"
        "## Scope & Boundaries\n- Pure Python.\n",
        encoding="utf-8",
    )

    arch_out = architect_direct.run_direct(str(unit))
    assert "PASS check-design" in arch_out and "command:" in arch_out

    monkeypatch.setattr(
        audit_kp.gemma12b_zone,
        "ensure_server",
        lambda idle_s=300: (_ for _ in ()).throw(AssertionError("command mode must not launch local GPU")),
    )
    ok, summary = audit_kp.run_audit(str(unit))
    assert ok is True and "[PASS]" in summary

    # 4. Builder command slot works through the real path: build-unit -> send.sh -> builder_direct,
    #    chosen by `writer: config` in mode.txt (send.sh used to ignore the `writer:` key).
    from zhiyi.cli import server
    built = server.run_build_unit({"folder": str(unit)})
    assert "OK add_one" in built, built
    runs = [json.loads(line) for line in (unit / "場.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert runs and "command:" in json.dumps(runs[-1], ensure_ascii=False), runs[-1]


def test_writer_config_without_builder_slot_stops(tmp_path, monkeypatch):
    """`writer: config` with no [models.builder] must stop, not silently use another model."""
    import subprocess
    from zhiyi.cli import server

    cfg = tmp_path / "zhiyi.toml"
    cfg.write_text(f'[zhiyi]\nmode = "hybrid"\ndata_dir = {json.dumps(str(tmp_path / "data"))}\n', encoding="utf-8")
    unit = tmp_path / "u1"
    unit.mkdir()
    (unit / "mode.txt").write_text("language: python\nwriter: config\n", encoding="utf-8")
    (unit / "import.txt").write_text("", encoding="utf-8")
    (unit / "prompt_f.txt").write_text("task = {}\n", encoding="utf-8")
    (unit / "cases_f.json").write_text(json.dumps({"函式": "f", "題": []}), encoding="utf-8")
    env = {**__import__("os").environ, "ZHIYI_CONFIG": str(cfg), "ZHIYI_PYTHON": sys.executable,
           "ZHIYI_LLAMA_BIN": "/bin/false", "ZHIYI_SCHEDULE_FILE": str(tmp_path / "no_schedule.md")}
    env.pop("JUDGE1_MODEL", None)
    done = subprocess.run(["bash", str(server.SEND), str(unit / "prompt_f.txt"), str(unit / "cases_f.json")],
                          capture_output=True, text=True, env=env, timeout=60)
    assert done.returncode == 2, done.stdout + done.stderr
    assert "writer: config" in done.stdout and "[models.builder]" in done.stdout
