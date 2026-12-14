"""Core deterministic decision ledger validation, reconciliation, and gating."""

import copy
import hashlib
import json
import re
from typing import Any

_FINGERPRINT_RE = re.compile(r"[0-9a-f]{16}", re.ASCII)
_VALID_STATUSES = frozenset({"open", "confirmed", "rejected", "waived"})
_SIGNED_STATUSES = frozenset({"confirmed", "rejected", "waived"})
_OPEN_STATUSES = frozenset({"open"})
_STALE_STATUSES = frozenset({"stale"})
_VALID_EFFECTIVE_STATUSES = frozenset(
    {"open", "confirmed", "rejected", "waived", "stale", "archived"}
)


def _require_non_empty_str(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string")
    trimmed = value.strip()
    if not trimmed:
        raise ValueError(f"{field} must be a non-empty string")
    return trimmed


def _require_fingerprint(value: Any, field: str = "fingerprint") -> str:
    if not isinstance(value, str) or not _FINGERPRINT_RE.fullmatch(value):
        raise ValueError(f"{field} must be a 16-char lowercase hex string")
    return value


def _require_status(value: Any) -> str:
    if not isinstance(value, str) or value not in _VALID_STATUSES:
        raise ValueError("status must be one of open, confirmed, rejected, waived")
    return value


def _require_effective_status(value: Any) -> str:
    if not isinstance(value, str) or value not in _VALID_EFFECTIVE_STATUSES:
        raise ValueError("effective_status is invalid")
    return value


def _require_round(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("round must be an integer >= 1")
    return value


def _normalize_resolution(entry: dict[str, Any], status: str) -> str:
    raw = entry.get("resolution", "" if status == "open" else None)
    if not isinstance(raw, str):
        raise ValueError("resolution must be a string")
    trimmed = raw.strip()
    if status != "open" and not trimmed:
        raise ValueError("resolution must be non-empty when status is not open")
    return trimmed


def _normalize_actor(entry: dict[str, Any], status: str) -> str:
    if status == "open":
        raw = entry.get("actor", "system")
        if not isinstance(raw, str):
            raise ValueError("actor must be a string")
        return raw.strip() or "system"
    actor = _require_non_empty_str(entry.get("actor"), "actor")
    if actor != "human":
        raise ValueError("actor must be 'human' when status is not open")
    return actor


def _validate_current_fingerprints(current_fingerprints: Any) -> dict[str, str]:
    if not isinstance(current_fingerprints, dict):
        raise ValueError("current_fingerprints must be a dict")
    validated: dict[str, str] = {}
    for raw_id, raw_fp in current_fingerprints.items():
        entry_id = _require_non_empty_str(raw_id, "current_fingerprints key")
        if entry_id in validated:
            raise ValueError(f"duplicate id in current_fingerprints: {entry_id}")
        validated[entry_id] = _require_fingerprint(raw_fp, f"fingerprint for {entry_id}")
    return validated


def _resolve_effective_status(entry: dict[str, Any], current_fps: dict[str, str]) -> str:
    entry_id = entry["id"]
    if entry_id not in current_fps:
        return "archived"
    if entry["status"] != "open" and entry["fingerprint"] != current_fps[entry_id]:
        return "stale"
    return entry["status"]


def _extract_reconciled_map(reconciled_entries: Any) -> dict[str, str]:
    if not isinstance(reconciled_entries, list):
        raise ValueError("reconciled_entries must be a list")
    status_by_id: dict[str, str] = {}
    for item in reconciled_entries:
        if not isinstance(item, dict):
            raise ValueError("each reconciled entry must be a dict")
        entry_id = _require_non_empty_str(item.get("id"), "id")
        if entry_id in status_by_id:
            raise ValueError(f"duplicate id in reconciled_entries: {entry_id}")
        status_by_id[entry_id] = _require_effective_status(item.get("effective_status"))
    return status_by_id


def _filter_ids_by_status(status_by_id: dict[str, str], allowed: frozenset[str]) -> list[str]:
    return sorted(entry_id for entry_id, status in status_by_id.items() if status in allowed)


def compute_subject_fingerprint(scope: Any, topic: Any, text: Any) -> str:
    trimmed_scope = _require_non_empty_str(scope, "scope")
    trimmed_topic = _require_non_empty_str(topic, "topic")
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    normalized_text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    payload = json.dumps(
        [trimmed_scope, trimmed_topic, normalized_text],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def normalize_decision_entry(entry: Any) -> dict[str, Any]:
    if not isinstance(entry, dict):
        raise ValueError("entry must be a dict")
    status = _require_status(entry.get("status"))
    normalized = {
        "id": _require_non_empty_str(entry.get("id"), "id"),
        "scope": _require_non_empty_str(entry.get("scope"), "scope"),
        "topic": _require_non_empty_str(entry.get("topic"), "topic"),
        "fingerprint": _require_fingerprint(entry.get("fingerprint")),
        "status": status,
        "resolution": _normalize_resolution(entry, status),
        "actor": _normalize_actor(entry, status),
        "round": _require_round(entry.get("round")),
    }
    return copy.deepcopy(normalized)


def reconcile_ledger(entries: Any, current_fingerprints: Any) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    current_fps = _validate_current_fingerprints(current_fingerprints)
    seen_ids: set[str] = set()
    reconciled: list[dict[str, Any]] = []
    for raw_entry in entries:
        normalized = normalize_decision_entry(raw_entry)
        entry_id = normalized["id"]
        if entry_id in seen_ids:
            raise ValueError(f"duplicate id in entries: {entry_id}")
        seen_ids.add(entry_id)
        normalized["effective_status"] = _resolve_effective_status(normalized, current_fps)
        reconciled.append(normalized)
    return copy.deepcopy(reconciled)


def evaluate_blocking_gate(reconciled_entries: Any) -> dict[str, Any]:
    status_by_id = _extract_reconciled_map(reconciled_entries)
    open_ids = _filter_ids_by_status(status_by_id, _OPEN_STATUSES)
    stale_ids = _filter_ids_by_status(status_by_id, _STALE_STATUSES)
    signed_ids = _filter_ids_by_status(status_by_id, _SIGNED_STATUSES)
    return {
        "blocked": bool(open_ids or stale_ids),
        "open_ids": open_ids,
        "stale_ids": stale_ids,
        "signed_ids": signed_ids,
    }


def check_relitigation(reconciled_entries: Any, challenged_ids: Any) -> dict[str, Any]:
    status_by_id = _extract_reconciled_map(reconciled_entries)
    if not isinstance(challenged_ids, list):
        raise ValueError("challenged_ids must be a list")
    relitigated: set[str] = set()
    for raw_id in challenged_ids:
        entry_id = _require_non_empty_str(raw_id, "challenged_id")
        if status_by_id.get(entry_id) in _SIGNED_STATUSES:
            relitigated.add(entry_id)
    relitigated_ids = sorted(relitigated)
    return {
        "relitigated_ids": relitigated_ids,
        "violation": bool(relitigated_ids),
    }
