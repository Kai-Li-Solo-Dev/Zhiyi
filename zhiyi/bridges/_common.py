"""Shared subprocess execution and FactEnvelope normalization for tool bridges."""

import json
import shutil
import subprocess
from collections.abc import Callable
from typing import Any

from zhiyi.core import fact_envelope_core


def probe_tool(binary: str) -> dict[str, Any]:
    """Check whether an external CLI binary is installed on PATH."""
    clean_binary = fact_envelope_core.require_non_empty_str(binary, "binary")
    path = shutil.which(clean_binary)
    return {
        "tool": clean_binary,
        "installed": path is not None,
        "path": path,
    }


def _unchecked_envelope(
    tool_name: str, schema_version: str, reason: str
) -> dict[str, Any]:
    return fact_envelope_core.normalize_envelope(
        source=tool_name,
        schema_version=schema_version,
        checked_scope=[],
        unchecked_scope=[{"item": tool_name, "reason": reason}],
        findings=[],
    )


def is_canonical_envelope(payload: dict[str, Any]) -> bool:
    """Return True if payload already conforms to canonical FactEnvelope shape."""
    if not isinstance(payload.get("checked_scope"), list):
        return False
    if not isinstance(payload.get("findings"), list):
        return False
    try:
        fact_envelope_core.parse_semver(payload.get("schema_version"))
    except ValueError:
        return False
    return True


def _normalize_payload(
    tool_name: str,
    payload: dict[str, Any],
    min_schema_version: str,
    max_major: int,
) -> dict[str, Any]:
    reported_version = payload.get("schema_version")
    compat = fact_envelope_core.check_schema_compatibility(
        reported_version, min_schema_version, max_major
    )
    if not compat["compatible"]:
        return _unchecked_envelope(
            tool_name, min_schema_version, "schema_incompatible"
        )
    try:
        return fact_envelope_core.normalize_envelope(
            source=payload.get("source") or tool_name,
            schema_version=reported_version,
            checked_scope=payload.get("checked_scope", []),
            unchecked_scope=payload.get("unchecked_scope", []),
            findings=payload.get("findings", []),
        )
    except ValueError:
        return _unchecked_envelope(
            tool_name, min_schema_version, "schema_incompatible"
        )


def run_subprocess_tool(
    tool_name: str,
    binary: str,
    argv: list[str],
    cwd: str,
    timeout_s: float = 30.0,
    min_schema_version: str = "1.0.0",
) -> tuple[subprocess.CompletedProcess[str] | None, dict[str, Any] | None]:
    """Probe and execute an external CLI tool without shell expansion."""
    clean_tool = fact_envelope_core.require_non_empty_str(tool_name, "tool_name")
    probe = probe_tool(binary)
    if not probe["installed"] or probe["path"] is None:
        return (None, _unchecked_envelope(clean_tool, min_schema_version, "tool_not_installed"))
    try:
        proc = subprocess.run(
            [probe["path"], *argv],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return (None, _unchecked_envelope(clean_tool, min_schema_version, "tool_timeout"))
    except OSError:
        return (None, _unchecked_envelope(clean_tool, min_schema_version, "tool_exec_error"))
    return (proc, None)


def run_tool_bridge(
    tool_name: str,
    binary: str,
    argv: list[str],
    cwd: str,
    timeout_s: float = 30.0,
    min_schema_version: str = "1.0.0",
    adapter: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    on_proc: Callable[[subprocess.CompletedProcess[str]], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Invoke an external CLI tool and wrap output into a normalized FactEnvelope."""
    clean_tool = fact_envelope_core.require_non_empty_str(tool_name, "tool_name")
    max_major = fact_envelope_core.parse_semver(min_schema_version)[0]
    proc, err_env = run_subprocess_tool(
        clean_tool, binary, argv, cwd, timeout_s=timeout_s, min_schema_version=min_schema_version
    )
    if err_env is not None or proc is None:
        return err_env or _unchecked_envelope(clean_tool, min_schema_version, "tool_exec_error")
    if on_proc is not None:
        early = on_proc(proc)
        if early is not None:
            return early
    try:
        payload = json.loads(proc.stdout)
    except (json.JSONDecodeError, TypeError):
        return _unchecked_envelope(clean_tool, min_schema_version, "invalid_json")
    if not isinstance(payload, dict):
        return _unchecked_envelope(clean_tool, min_schema_version, "invalid_json")
    if adapter is not None and not is_canonical_envelope(payload):
        try:
            payload = adapter(payload)
        except (ValueError, TypeError, KeyError):
            return _unchecked_envelope(clean_tool, min_schema_version, "schema_incompatible")
    return _normalize_payload(clean_tool, payload, min_schema_version, max_major)
