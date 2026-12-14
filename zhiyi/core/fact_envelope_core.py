"""Pure, deterministic FactEnvelope core primitives (Layer 1 — System Core)."""

import copy
import hashlib
import json
import re
from typing import Any

_CONFIDENCE_MAP: dict[str, str] = {
    "rule": "high",
    "ai": "medium",
    "unchecked": "low",
}
_VALID_STATUSES: frozenset[str] = frozenset(
    {"open", "confirmed", "rejected", "needs-info"}
)
_SEMVER_RE: re.Pattern[str] = re.compile(
    r"\A(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z",
    re.ASCII,
)


def require_non_empty_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def derive_confidence(confirmed_by: str) -> str:
    if not isinstance(confirmed_by, str) or confirmed_by not in _CONFIDENCE_MAP:
        raise ValueError(f"invalid confirmed_by: {confirmed_by!r}")
    return _CONFIDENCE_MAP[confirmed_by]


def parse_semver(version: str) -> tuple[int, int, int]:
    if not isinstance(version, str) or _SEMVER_RE.fullmatch(version) is None:
        raise ValueError(f"invalid semver: {version!r}")
    major, minor, patch = version.split(".")
    return (int(major), int(minor), int(patch))


def compute_fingerprint(source: str, logical_id: str, content: str) -> str:
    clean_source = require_non_empty_str(source, "source")
    clean_logical_id = require_non_empty_str(logical_id, "logical_id")
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    normalized_content = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    payload = json.dumps(
        [clean_source, clean_logical_id, normalized_content],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def normalize_finding(source: str, finding: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(finding, dict):
        raise ValueError("finding must be a dict")
    logical_id = require_non_empty_str(finding.get("logical_id"), "logical_id")
    summary = require_non_empty_str(finding.get("summary"), "summary")
    evidence = finding.get("evidence")
    if not isinstance(evidence, dict):
        raise ValueError("evidence must be a dict")
    confirmed_by = finding.get("confirmed_by")
    confidence = derive_confidence(confirmed_by)
    status = finding.get("status", "open")
    if not isinstance(status, str) or status not in _VALID_STATUSES:
        raise ValueError(f"invalid status: {status!r}")
    raw_content = finding.get("content", summary)
    return {
        "id": compute_fingerprint(source, logical_id, raw_content),
        "logical_id": logical_id,
        "summary": summary,
        "evidence": copy.deepcopy(evidence),
        "confirmed_by": confirmed_by,
        "confidence": confidence,
        "status": status,
    }


def normalize_checked_scope(items: list[str]) -> list[str]:
    if not isinstance(items, list):
        raise ValueError("checked_scope must be a list")
    cleaned = {require_non_empty_str(item, "checked_scope item") for item in items}
    return sorted(cleaned)


def normalize_unchecked_scope(entries: list[dict[str, str]]) -> list[dict[str, str]]:
    if not isinstance(entries, list):
        raise ValueError("unchecked_scope must be a list")
    seen: set[tuple[str, str]] = set()
    result: list[dict[str, str]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("unchecked_scope entry must be a dict")
        item = require_non_empty_str(entry.get("item"), "unchecked_scope.item")
        reason = require_non_empty_str(entry.get("reason"), "unchecked_scope.reason")
        key = (item, reason)
        if key not in seen:
            seen.add(key)
            result.append({"item": item, "reason": reason})
    return result


def normalize_envelope(
    source: str,
    schema_version: str,
    checked_scope: list[str],
    unchecked_scope: list[dict[str, str]],
    findings: list[dict[str, Any]],
) -> dict[str, Any]:
    clean_source = require_non_empty_str(source, "source")
    parse_semver(schema_version)
    if not isinstance(findings, list):
        raise ValueError("findings must be a list")
    return {
        "source": clean_source,
        "schema_version": schema_version,
        "checked_scope": normalize_checked_scope(checked_scope),
        "unchecked_scope": normalize_unchecked_scope(unchecked_scope),
        "findings": [normalize_finding(clean_source, item) for item in findings],
    }


def validate_compat_policy(min_supported: str, max_major: int) -> tuple[int, int, int]:
    min_tuple = parse_semver(min_supported)
    if type(max_major) is not int or max_major < 0:
        raise ValueError(f"max_major must be a non-negative int: {max_major!r}")
    if min_tuple[0] > max_major:
        raise ValueError(f"min_supported major {min_tuple[0]} exceeds max_major {max_major}")
    return min_tuple


def check_schema_compatibility(
    reported_version: Any, min_supported: str, max_major: int
) -> dict[str, Any]:
    min_tuple = validate_compat_policy(min_supported, max_major)
    try:
        reported_tuple = parse_semver(reported_version)
    except ValueError:
        reason = "reported_version must be a valid MAJOR.MINOR.PATCH string"
        return {"compatible": False, "status": "invalid_version", "reason": reason}
    if reported_tuple[0] > max_major:
        reason = f"major version {reported_tuple[0]} exceeds max_major {max_major}"
        return {"compatible": False, "status": "incompatible", "reason": reason}
    if reported_tuple < min_tuple:
        reason = f"version {reported_version} is below min_supported {min_supported}"
        return {"compatible": False, "status": "incompatible", "reason": reason}
    return {"compatible": True, "status": "compatible", "reason": ""}


def extract_envelope_parts(
    envelope: Any,
) -> tuple[str, list[str], list[dict[str, str]], list[tuple[str, dict[str, Any]]]]:
    if not isinstance(envelope, dict):
        raise ValueError("envelope must be a dict")
    clean_source = require_non_empty_str(envelope.get("source"), "source")
    clean_checked = normalize_checked_scope(envelope.get("checked_scope"))
    clean_unchecked = normalize_unchecked_scope(envelope.get("unchecked_scope"))
    findings = envelope.get("findings")
    if not isinstance(findings, list):
        raise ValueError("findings must be a list")
    finding_pairs: list[tuple[str, dict[str, Any]]] = []
    for finding in findings:
        if not isinstance(finding, dict):
            raise ValueError("finding must be a dict")
        finding_id = require_non_empty_str(finding.get("id"), "finding.id")
        finding_pairs.append((finding_id, copy.deepcopy(finding)))
    return (clean_source, clean_checked, clean_unchecked, finding_pairs)


def merge_envelopes(envelopes: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(envelopes, list) or not envelopes:
        raise ValueError("envelopes must be a non-empty list")
    sources: set[str] = set()
    checked_scope: set[str] = set()
    raw_unchecked: list[dict[str, str]] = []
    findings_by_id: dict[str, dict[str, Any]] = {}
    for env in envelopes:
        source, checked, unchecked, finding_pairs = extract_envelope_parts(env)
        sources.add(source)
        checked_scope.update(checked)
        raw_unchecked.extend(unchecked)
        for fid, finding_copy in finding_pairs:
            findings_by_id.setdefault(fid, finding_copy)
    merged_unchecked = normalize_unchecked_scope(raw_unchecked)
    return {
        "sources": sorted(sources),
        "checked_scope": sorted(checked_scope),
        "unchecked_scope": merged_unchecked,
        "findings": list(findings_by_id.values()),
        "has_unchecked": bool(merged_unchecked),
    }
