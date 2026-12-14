"""Thin CLI bridge for zhiyienv v0.3.1 (Layer 2 — System Glue)."""

from typing import Any

from zhiyi.bridges._common import run_tool_bridge


def _collect_unchecked(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Extract unchecked_scope entries from coverage gaps and undecided items."""
    unchecked: list[dict[str, str]] = []
    coverage = payload.get("coverage")
    if isinstance(coverage, dict):
        for field in ("unreadable", "partial_parse", "unsupported"):
            items = coverage.get(field)
            if isinstance(items, list):
                for item in items:
                    if str(item).strip():
                        unchecked.append({"item": str(item).strip(), "reason": field})
    undecided = payload.get("undecided")
    if isinstance(undecided, list):
        for entry in undecided:
            if not isinstance(entry, dict):
                continue
            item = f"{entry.get('file', 'unknown')}:{entry.get('line', 0)}"
            reason = f"{entry.get('kind', 'undecided')}: {entry.get('reason', '')}".strip(": ")
            unchecked.append({"item": item, "reason": reason or "undecided"})
    return unchecked


def _collect_findings(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract drift findings from zhiyienv verdicts."""
    findings: list[dict[str, Any]] = []
    verdicts = payload.get("verdicts")
    if not isinstance(verdicts, list):
        return findings
    for verdict in verdicts:
        if not isinstance(verdict, dict):
            continue
        detail = str(verdict.get("detail") or "").strip()
        is_drift = (
            verdict.get("status") == "drift"
            or bool(verdict.get("drift"))
            or (verdict.get("decision") is None and bool(detail))
        )
        if not is_drift:
            continue
        boundary = str(verdict.get("boundary") or "unknown").strip() or "unknown"
        findings.append({
            "logical_id": f"env:{boundary}",
            "summary": detail or f"env drift in {boundary}",
            "confirmed_by": "rule",
            "evidence": {
                "boundary": boundary,
                "detail": detail,
                "evidence": verdict.get("evidence", []),
            },
        })
    return findings


def adapt_zhiyienv_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Translate native zhiyienv JSON output into a FactEnvelope dict."""
    coverage = payload.get("coverage")
    raw_scanned = coverage.get("scanned") if isinstance(coverage, dict) else None
    checked_scope = (
        [str(s).strip() for s in raw_scanned if str(s).strip()]
        if isinstance(raw_scanned, list)
        else []
    )
    if not checked_scope:
        checked_scope = ["zhiyienv:check"]
    return {
        "source": "zhiyienv",
        "schema_version": "1.0.0",
        "checked_scope": checked_scope,
        "unchecked_scope": _collect_unchecked(payload),
        "findings": _collect_findings(payload),
    }


def run_zhiyienv(
    cwd: str,
    extra_args: list[str] | None = None,
    timeout_s: float = 30.0,
) -> dict[str, Any]:
    """Run zhiyienv check . --json and return a normalized FactEnvelope."""
    argv = ["check", ".", "--json", *(extra_args or [])]
    return run_tool_bridge(
        tool_name="zhiyienv",
        binary="zhiyienv",
        argv=argv,
        cwd=cwd,
        timeout_s=timeout_s,
        adapter=adapt_zhiyienv_payload,
    )
