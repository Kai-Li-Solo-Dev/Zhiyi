"""Thin I/O JSONL logger for model usage and drift events (Layer 2 — System Glue)."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from zhiyi.core.fact_envelope_core import require_non_empty_str


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _require_non_negative_int(value: Any, field_name: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{field_name} must be a non-negative int")
    return value


def _append_jsonl_record(log_path: str, record: dict[str, Any]) -> dict[str, Any]:
    clean_path = require_non_empty_str(log_path, "log_path")
    target = Path(clean_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, sort_keys=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(f"{line}\n")
    return record


def append_usage_event(
    log_path: str,
    role: str,
    unit: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    ok: bool,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    clean_role = require_non_empty_str(role, "role")
    clean_unit = require_non_empty_str(unit, "unit")
    clean_model = require_non_empty_str(model, "model")
    clean_prompt = _require_non_negative_int(prompt_tokens, "prompt_tokens")
    clean_completion = _require_non_negative_int(completion_tokens, "completion_tokens")
    if not isinstance(ok, bool):
        raise ValueError("ok must be a bool")
    if extra is not None and not isinstance(extra, dict):
        raise ValueError("extra must be a dict or None")
    record: dict[str, Any] = {
        "timestamp": _utc_now_iso(),
        "event_type": "usage",
        "role": clean_role,
        "unit": clean_unit,
        "model": clean_model,
        "prompt_tokens": clean_prompt,
        "completion_tokens": clean_completion,
        "total_tokens": clean_prompt + clean_completion,
        "ok": ok,
    }
    if extra is not None:
        record["extra"] = dict(extra)
    return _append_jsonl_record(log_path, record)


def append_drift_event(
    log_path: str,
    unit: str,
    event_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    clean_unit = require_non_empty_str(unit, "unit")
    clean_event_type = require_non_empty_str(event_type, "event_type")
    if not isinstance(payload, dict):
        raise ValueError("payload must be a dict")
    record: dict[str, Any] = {
        "timestamp": _utc_now_iso(),
        "unit": clean_unit,
        "event_type": clean_event_type,
        "payload": dict(payload),
    }
    return _append_jsonl_record(log_path, record)


def read_jsonl_events(log_path: str) -> list[dict[str, Any]]:
    clean_path = require_non_empty_str(log_path, "log_path")
    target = Path(clean_path)
    if not target.exists():
        return []
    events: list[dict[str, Any]] = []
    with target.open("r", encoding="utf-8") as handle:
        for lineno, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"corrupted JSONL at line {lineno} in {target}: {exc.msg}") from exc
            if not isinstance(parsed, dict):
                raise ValueError(f"corrupted JSONL at line {lineno} in {target}: expected JSON object")
            events.append(parsed)
    return events
