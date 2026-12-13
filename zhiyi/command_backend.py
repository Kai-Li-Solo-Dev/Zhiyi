"""command_backend.py: Isolated subprocess CLI backend for `mode = "command"` model slots.

Allows users to back Architect, Auditor, or Builder with local subscription CLIs
(e.g. Claude Code, Codex CLI, Gemini CLI) without an HTTP API key:
- Enforces `command` as a non-empty `list[str]` (never `shell=True`).
- Passes `(system_prompt, user_prompt)` via `stdin` (no OS argv length limits).
- Runs in a fresh empty temporary directory (`cwd=tmpdir`) so the child CLI
  cannot inspect unit files or `cases_*.json` (double blind-builder isolation).
- Fails closed on missing executable, non-zero exit code, timeout, or empty stdout.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

DEFAULT_TIMEOUT_S = 180


def is_command_slot(slot_cfg: dict[str, Any] | None) -> bool:
    """Return True when a model slot is explicitly configured with `mode = "command"`."""
    if not isinstance(slot_cfg, dict):
        return False
    return str(slot_cfg.get("mode") or "").strip().lower() == "command"


def validate_command_slot(slot_cfg: dict[str, Any], label: str = "slot") -> tuple[list[str], int]:
    """Validate `command` (non-empty list[str]) and `timeout` (positive int) for a command slot."""
    cmd = slot_cfg.get("command")
    if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) for x in cmd):
        raise ValueError(
            f"[ENV] models.{label}.command must be a non-empty array of strings "
            f'(e.g. ["claude", "-p", "--tools", ""]), got: {cmd!r}'
        )
    if not cmd[0].strip():
        raise ValueError(f"[ENV] models.{label}.command[0] (executable) cannot be empty")
    raw_timeout = slot_cfg.get("timeout", DEFAULT_TIMEOUT_S)
    if isinstance(raw_timeout, bool) or not isinstance(raw_timeout, (int, float)) or raw_timeout <= 0:
        raise ValueError(f"[ENV] models.{label}.timeout must be a positive number, got: {raw_timeout!r}")
    return list(cmd), int(raw_timeout)


def resolve_executable(executable: str) -> str | None:
    """Resolve an executable from an explicit file path or PATH."""
    p = Path(executable).expanduser()
    if p.is_file():
        return str(p)
    return shutil.which(executable)


def format_command_prompt(system_prompt: str, user_prompt: str) -> str:
    """Combine system and user prompts into a single clean stdin payload."""
    sys_txt = (system_prompt or "").strip()
    usr_txt = (user_prompt or "").strip()
    if not sys_txt:
        return usr_txt + "\n"
    return f"=== SYSTEM ===\n{sys_txt}\n\n=== USER ===\n{usr_txt}\n"


def run_command_slot(
    slot_cfg: dict[str, Any],
    system_prompt: str,
    user_prompt: str,
    label: str = "slot",
) -> tuple[str, float]:
    """Invoke a configured CLI command in an isolated empty temp dir and return (stdout, elapsed_s)."""
    cmd, timeout_s = validate_command_slot(slot_cfg, label=label)
    if resolve_executable(cmd[0]) is None:
        raise ValueError(f"[ENV] models.{label}.command executable not found: {cmd[0]!r}")
    payload = format_command_prompt(system_prompt, user_prompt)
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="zhiyi_cmd_") as tmpdir:
        try:
            proc = subprocess.run(  # nosec B603
                cmd,
                input=payload,
                cwd=tmpdir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"[CMD] models.{label} timed out after {timeout_s}s: {cmd[0]!r}") from exc
    elapsed = time.time() - t0
    if proc.returncode != 0:
        err_tail = (proc.stderr or proc.stdout or "").strip()[-400:]
        raise ValueError(f"[CMD] models.{label} exited with code {proc.returncode}: {err_tail}")
    content = (proc.stdout or "").strip()
    if not content:
        raise ValueError(f"[CMD] models.{label} returned empty stdout")
    return content, elapsed
