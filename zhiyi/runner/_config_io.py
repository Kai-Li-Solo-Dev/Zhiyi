"""Private config, JSON, event-log, and custom-gate I/O helpers for pipeline."""

import json
import os
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11 fallback
    tomllib = None  # type: ignore[assignment]

from zhiyi.core import (
    cli_registry_core,
    config_sandbox_core,
    decision_ledger_core,
    fact_envelope_core,
    policy_preset_core,
)
from zhiyi.runner.cost_log import append_drift_event
from zhiyi.sandbox.runner import SandboxError, exec_step

FACTORY_TOML_TEMPLATE: str = """[harness]
preset = "guided"
schema_version = "1.0.0"
default_lang = "python"
target_src_root = "src"

[gates]
complexity = "warn"
guard = "warn"
drift = "warn"
external_tools = "warn"

[plugins.local_zone]
enabled = false
max_tokens = 8000
slots = 1
lifecycle = "on_demand"

[plugins.custom_gates]
entries = []
"""


def make_result(
    command: str, exit_code: int, summary: str, data: dict[str, Any]
) -> dict[str, Any]:
    """Build canonical pipeline return dict."""
    return {
        "ok": exit_code == cli_registry_core.EXIT_OK,
        "exit_code": exit_code,
        "command": command,
        "summary": summary,
        "data": data,
    }


def render_factory_toml(preset: str, default_lang: str) -> str:
    """Render factory zhiyi.toml with validated preset and default_lang."""
    gate_mode = "block" if preset == "strict" else "warn"
    rendered = FACTORY_TOML_TEMPLATE.replace(
        'preset = "guided"', f'preset = "{preset}"', 1
    ).replace('default_lang = "python"', f'default_lang = "{default_lang}"', 1)
    if gate_mode != "warn":
        rendered = rendered.replace('= "warn"', f'= "{gate_mode}"')
    return rendered


def load_toml_config(repo_root: str) -> tuple[dict[str, Any], bool, str | None]:
    """Read and parse <repo_root>/zhiyi.toml if present."""
    cfg_path = os.path.join(os.path.abspath(repo_root), "zhiyi.toml")
    if not os.path.isfile(cfg_path):
        return {}, False, None
    if tomllib is None:
        return {}, True, "tomllib unavailable on this Python runtime"
    try:
        with open(cfg_path, "rb") as fh:
            parsed = tomllib.load(fh)
    except (OSError, ValueError) as exc:
        return {}, True, f"failed to parse zhiyi.toml: {exc}"
    if not isinstance(parsed, dict):
        return {}, True, "zhiyi.toml root must be a table"
    return parsed, True, None


def detect_config_personal_paths(config: dict[str, Any]) -> list[dict[str, str]]:
    """Delegate personal-path hygiene scan to config_sandbox_core."""
    return config_sandbox_core.detect_personal_paths(config) if config else []


def read_json_optional(path: str) -> tuple[Any, bool, str | None]:
    """Read a JSON file if it exists, returning (data, exists, error)."""
    if not os.path.isfile(path):
        return None, False, None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh), True, None
    except (OSError, json.JSONDecodeError) as exc:
        return None, True, f"failed to read {os.path.basename(path)}: {exc}"


def repo_decisions_path(repo_root: str) -> str:
    """Return canonical .zhiyi/decisions.json path for repo_root."""
    return os.path.join(os.path.abspath(repo_root), ".zhiyi", "decisions.json")


def _reconcile_if_needed(raw_entries: list[Any]) -> list[dict[str, Any]]:
    if not raw_entries:
        return []
    if all(isinstance(e, dict) and "effective_status" in e for e in raw_entries):
        return raw_entries
    fps = {
        e["id"]: e["fingerprint"]
        for e in raw_entries
        if isinstance(e, dict)
        and isinstance(e.get("id"), str)
        and isinstance(e.get("fingerprint"), str)
    }
    return decision_ledger_core.reconcile_ledger(raw_entries, fps)


def load_unit_decisions(
    repo_root: str, unit: str
) -> tuple[list[dict[str, Any]], str | None]:
    """Load unit or repo decisions.json and reconcile via decision_ledger_core."""
    root = os.path.abspath(repo_root)
    candidates: list[str] = []
    if isinstance(unit, str) and unit.strip():
        candidates.append(os.path.join(root, "units", unit.strip(), "decisions.json"))
    candidates.append(repo_decisions_path(root))
    candidates.append(os.path.join(root, "decisions.json"))
    for path in candidates:
        raw, exists, err = read_json_optional(path)
        if not exists:
            continue
        if err is not None:
            return [], err
        entries = raw.get("decisions", []) if isinstance(raw, dict) else raw
        if not isinstance(entries, list):
            return [], "decisions.json must contain a list of entries"
        try:
            return _reconcile_if_needed(entries), None
        except (TypeError, ValueError) as exc:
            return [], f"invalid decisions.json: {exc}"
    return [], None


def save_repo_decision(
    repo_root: str, entry: dict[str, Any]
) -> tuple[str, str | None]:
    """Upsert a normalized decision into .zhiyi/decisions.json (fail-closed)."""
    path = repo_decisions_path(repo_root)
    raw, exists, err = read_json_optional(path)
    if err is not None:
        return (path, err)
    if exists and not isinstance(raw, list):
        return (path, f"corrupted decisions ledger (expected list): {path}")
    try:
        normalized = decision_ledger_core.normalize_decision_entry(entry)
    except (TypeError, ValueError) as exc:
        return (path, f"invalid decision entry: {exc}")
    updated = [
        e for e in (raw or [])
        if not (isinstance(e, dict) and e.get("id") == normalized["id"])
    ] + [normalized]
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(updated, fh, indent=2)
    except OSError as exc:
        return (path, str(exc))
    return (path, None)


def events_log_path(repo_root: str) -> str:
    """Return canonical .zhiyi/events.jsonl path for repo_root."""
    return os.path.join(os.path.abspath(repo_root), ".zhiyi", "events.jsonl")


def safe_log_event(
    repo_root: str, unit: str, event_type: str, payload: dict[str, Any]
) -> None:
    """Append an event to .zhiyi/events.jsonl without crashing on I/O errors."""
    try:
        append_drift_event(events_log_path(repo_root), unit, event_type, payload)
    except (OSError, TypeError, ValueError):
        return


def _wrap_custom_gate_output(name: str, step_res: dict[str, Any]) -> dict[str, Any]:
    """Convert custom gate stdout JSON or exit status into a FactEnvelope."""
    try:
        parsed = json.loads(step_res.get("stdout", ""))
    except (json.JSONDecodeError, TypeError):
        parsed = None
    if isinstance(parsed, dict) and "findings" in parsed:
        return fact_envelope_core.normalize_envelope(
            source=name,
            schema_version=str(parsed.get("schema_version", "1.0.0")),
            checked_scope=list(parsed.get("checked_scope", [name])),
            unchecked_scope=list(parsed.get("unchecked_scope", [])),
            findings=list(parsed.get("findings", [])),
        )
    findings = [] if step_res.get("ok") else [{
        "id": f"custom:{name}", "status": "fail", "confirmed_by": "rule",
        "message": (step_res.get("stderr") or "custom gate failed").strip(),
    }]
    return fact_envelope_core.normalize_envelope(name, "1.0.0", [name], [], findings)


def _exec_single_custom_gate(
    repo_root: str, name: str, argv: list[Any], timeout_s: float, sandbox_probe: dict[str, Any]
) -> dict[str, Any]:
    """Run one allowed custom gate in sandbox/runner.py and return a FactEnvelope."""
    try:
        res = exec_step(argv=[str(a) for a in argv], cwd=repo_root, timeout_s=timeout_s, probe=sandbox_probe)
        return _wrap_custom_gate_output(name, res)
    except (SandboxError, ValueError, OSError) as exc:
        return fact_envelope_core.normalize_envelope(
            name, "1.0.0", [], [{"item": f"custom_gate:{name}", "reason": str(exc)}], [],
        )


def run_custom_gates(
    repo_root: str, entries: list[Any], sandbox_probe: dict[str, Any], only: str | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Check invariant policy and run configured custom gates inside sandbox."""
    envelopes: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name", "")).strip()
        argv = raw.get("argv")
        if not name or not isinstance(argv, list) or not argv:
            continue
        if only is not None and only != name:
            continue
        src = str(raw.get("config_source", "repo")).strip() or "repo"
        check = policy_preset_core.check_custom_gate_execution(
            name, src, bool(sandbox_probe.get("allowed")),
            user_trusted=bool(raw.get("user_trusted", False)),
        )
        checks.append(check)
        if not check["allowed"]:
            envelopes.append(fact_envelope_core.normalize_envelope(
                name, "1.0.0", [],
                [{"item": f"custom_gate:{name}", "reason": check["invariant_violation"]}], [],
            ))
            continue
        envelopes.append(_exec_single_custom_gate(
            repo_root, name, argv, float(raw.get("timeout_s", 30.0)), sandbox_probe,
        ))
    return envelopes, checks
