"""Thin CLI bridge for zhiyimap v2.1.0 (Layer 2 — System Glue)."""

import json
import os
import tempfile
from typing import Any

from zhiyi.bridges._common import (
    _normalize_payload,
    _unchecked_envelope,
    is_canonical_envelope,
    run_subprocess_tool,
)
from zhiyi.core import fact_envelope_core

_FINDING_STATUSES: frozenset[str] = frozenset({"conflict", "gap", "stale"})


def _normalize_schema_version(raw: Any) -> str:
    """Convert 2-part X.Y schema versions to X.Y.0; default to 1.0.0."""
    if not isinstance(raw, str) or not raw.strip():
        return "1.0.0"
    clean = raw.strip()
    parts = clean.split(".")
    if len(parts) == 2 and all(p.isdigit() for p in parts):
        clean = f"{int(parts[0])}.{int(parts[1])}.0"
    try:
        fact_envelope_core.parse_semver(clean)
        return clean
    except ValueError:
        return "1.0.0"


def _load_zhiyimap_payload(out_path: str, stdout: str) -> dict[str, Any] | None:
    """Load JSON dict from tmp catalog file if present/valid, else fall back to stdout."""
    if os.path.isfile(out_path):
        try:
            with open(out_path, "r", encoding="utf-8") as fh:
                parsed = json.load(fh)
            if isinstance(parsed, dict):
                return parsed
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    try:
        parsed = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _build_zhiyimap_finding(fact: dict[str, Any], fid: str, status: str) -> dict[str, Any]:
    """Build a canonical rule finding entry from a native zhiyimap fact."""
    return {
        "logical_id": fid,
        "summary": str(fact.get("summary") or f"{status}: {fid}"),
        "confirmed_by": "rule",
        "evidence": {
            "fact_id": fid,
            "category": fact.get("category"),
            "subcategory": fact.get("subcategory"),
            "scope": fact.get("scope"),
            "status": status,
            "source_ref": fact.get("source_ref"),
            "fingerprint": fact.get("fingerprint"),
        },
    }


def adapt_zhiyimap_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Translate native zhiyimap catalog.json payload into a FactEnvelope dict."""
    schema_version = _normalize_schema_version(payload.get("schema_version"))
    summary = payload.get("summary")
    by_scope = summary.get("by_scope") if isinstance(summary, dict) else None
    checked_scope = (
        [f"zhiyimap:{k}" for k in sorted(by_scope) if str(k).strip()]
        if isinstance(by_scope, dict) and by_scope
        else ["zhiyimap:scan"]
    )
    facts_by_id = payload.get("facts_by_id")
    facts = list(facts_by_id.values()) if isinstance(facts_by_id, dict) else []
    facts_sorted = sorted(
        (f for f in facts if isinstance(f, dict) and f.get("fact_id")),
        key=lambda f: str(f["fact_id"]),
    )
    findings: list[dict[str, Any]] = []
    unchecked_scope: list[dict[str, str]] = []
    for fact in facts_sorted:
        status = fact.get("status")
        fid = str(fact["fact_id"])
        if status in _FINDING_STATUSES:
            findings.append(_build_zhiyimap_finding(fact, fid, status))
        elif status == "unknown":
            unchecked_scope.append({"item": fid, "reason": str(fact.get("summary") or "unknown")})
    return {
        "source": "zhiyimap",
        "schema_version": schema_version,
        "checked_scope": checked_scope,
        "unchecked_scope": unchecked_scope,
        "findings": findings,
    }


def run_zhiyimap(
    cwd: str,
    mode: str = "scan",
    extra_args: list[str] | None = None,
    timeout_s: float = 30.0,
) -> dict[str, Any]:
    """Run zhiyimap read-only into a temp catalog file and return a FactEnvelope."""
    with tempfile.TemporaryDirectory(prefix="zhiyimap_") as tmp_dir:
        out_path = os.path.join(tmp_dir, "catalog.json")
        argv = [mode, cwd, "--out", out_path, *(extra_args or [])]
        proc, err_env = run_subprocess_tool(
            "zhiyimap", "zhiyimap", argv, cwd, timeout_s=timeout_s
        )
        if err_env is not None or proc is None:
            return err_env or _unchecked_envelope("zhiyimap", "1.0.0", "tool_exec_error")
        payload = _load_zhiyimap_payload(out_path, proc.stdout)
    if payload is None:
        return _unchecked_envelope("zhiyimap", "1.0.0", "invalid_json")
    if not is_canonical_envelope(payload):
        try:
            payload = adapt_zhiyimap_payload(payload)
        except (ValueError, TypeError, KeyError):
            return _unchecked_envelope("zhiyimap", "1.0.0", "schema_incompatible")
    return _normalize_payload("zhiyimap", payload, "1.0.0", 1)
