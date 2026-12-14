"""Thin CLI bridge for zhiyilink (Layer 2 — System Glue)."""

import subprocess
from typing import Any

from zhiyi.bridges._common import _unchecked_envelope, run_tool_bridge

_DRIFT_KINDS: frozenset[str] = frozenset({"Lost", "Orphan", "Suspect"})


def _check_baseline_missing(
    proc: subprocess.CompletedProcess[str],
) -> dict[str, Any] | None:
    """Return baseline_missing unchecked envelope when zhiyilink reports no baseline."""
    combined = f"{proc.stdout or ''}\n{proc.stderr or ''}".lower()
    if proc.returncode == 2 or "no_baseline" in combined:
        return _unchecked_envelope("zhiyilink", "1.0.0", "baseline_missing")
    return None


def adapt_zhiyilink_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Translate native zhiyilink check JSON output into a FactEnvelope dict."""
    raw_findings = payload.get("findings")
    items = raw_findings if isinstance(raw_findings, list) else []
    findings: list[dict[str, Any]] = []
    unchecked_scope: list[dict[str, str]] = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        kind = entry.get("kind")
        spec_id = str(entry.get("spec_id") or "")
        reason = str(entry.get("reason") or "")
        if kind == "Undecided":
            unchecked_scope.append({
                "item": spec_id or "zhiyilink",
                "reason": reason or "undecided",
            })
        elif kind in _DRIFT_KINDS:
            findings.append({
                "logical_id": f"{kind}:{spec_id or 'unknown'}",
                "summary": f"{kind}: {reason} ({spec_id})".strip(),
                "confirmed_by": "rule",
                "evidence": {
                    "kind": kind,
                    "rule_id": entry.get("rule_id", ""),
                    "spec_id": spec_id,
                    "detail_targets": entry.get("detail_targets", []),
                },
            })
    return {
        "source": "zhiyilink",
        "schema_version": "1.0.0",
        "checked_scope": ["zhiyilink:check"],
        "unchecked_scope": unchecked_scope,
        "findings": findings,
    }


def run_zhiyilink(
    cwd: str,
    extra_args: list[str] | None = None,
    timeout_s: float = 30.0,
) -> dict[str, Any]:
    """Run zhiyilink check . --json and return a normalized FactEnvelope."""
    argv = ["check", ".", "--json", *(extra_args or [])]
    return run_tool_bridge(
        tool_name="zhiyilink",
        binary="zhiyilink",
        argv=argv,
        cwd=cwd,
        timeout_s=timeout_s,
        adapter=adapt_zhiyilink_payload,
        on_proc=_check_baseline_missing,
    )
