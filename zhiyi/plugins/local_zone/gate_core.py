"""Pure, zero-I/O deterministic compute-gate core for the local_zone plugin."""

from typing import Any

from zhiyi.core import fact_envelope_core

COMPUTE_INVARIANTS: tuple[str, ...] = (
    "token_budget_hard_stop",
    "slot_state_reset",
    "honest_truncation_timeout",
)
VALID_LIFECYCLES: frozenset[str] = frozenset({"on_demand", "warm"})
DEFAULT_MAX_TOKENS: int = 8000
DEFAULT_SLOTS: int = 1
_FLAG_REASON_PAIRS: tuple[tuple[str, str], ...] = (
    ("truncated", "output_truncated"),
    ("timed_out", "request_timed_out"),
    ("grammar_failed", "grammar_failed"),
    ("network_error", "network_error"),
)


def _require_int(value: Any, field_name: str, min_val: int) -> int:
    if type(value) is not int:
        raise ValueError(f"{field_name} must be an int")
    if value < min_val:
        raise ValueError(f"{field_name} must be >= {min_val}")
    return value


def _require_bool(value: Any, field_name: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{field_name} must be a bool")
    return value


def _require_dict(value: Any, field_name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be a dict")
    return value


def _require_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    return value.strip()


def _resolve_lifecycle(raw: Any) -> str:
    if raw is None:
        return "on_demand"
    clean = fact_envelope_core.require_non_empty_str(raw, "lifecycle").lower()
    if clean not in VALID_LIFECYCLES:
        raise ValueError(f"invalid lifecycle: {clean!r}")
    return clean


def _extract_non_neg_int(raw: dict[str, Any], primary: str, fallback: str) -> int:
    val = raw.get(primary)
    if val is None:
        val = raw.get(fallback, 0)
    return _require_int(val, primary, 0)


def _compute_prefix_hit_rate(raw: dict[str, Any], prompt_tokens: int) -> float:
    explicit = raw.get("prefix_hit_rate")
    if isinstance(explicit, (int, float)) and type(explicit) is not bool:
        return round(max(0.0, min(1.0, float(explicit))), 4)
    cached = _extract_non_neg_int(raw, "tokens_cached", "cached_tokens")
    if prompt_tokens == 0:
        return 0.0
    return round(min(1.0, cached / prompt_tokens), 4)


def _collect_pre_reasons(
    cfg: dict[str, Any], tokens: int, prefix: str, model: str, reset_ok: bool
) -> list[str]:
    reasons: list[str] = []
    if tokens > cfg["max_tokens"]:
        reasons.append("token_budget_exceeded")
    if not reset_ok:
        reasons.append("slot_state_not_reset")
    if model != cfg["expected_model"]:
        reasons.append("model_mismatch")
    if prefix != cfg["expected_prefix_sha256"]:
        reasons.append("prefix_hash_mismatch")
    return reasons


def _extract_post_flags(raw: dict[str, Any]) -> dict[str, bool]:
    return {
        "truncated": bool(raw.get("truncated") or raw.get("stopped_limit")),
        "timed_out": bool(raw.get("timed_out")),
        "grammar_failed": bool(raw.get("grammar_failed")),
        "network_error": bool(raw.get("network_error")),
    }


def _normalize_error_reason(raw_error: Any) -> str:
    if isinstance(raw_error, str):
        return raw_error.strip()
    return ""


def _collect_post_failures(
    flags: dict[str, bool], prompt_tokens: int, max_tokens: int, raw_error: Any
) -> list[str]:
    reasons = [reason for key, reason in _FLAG_REASON_PAIRS if flags[key]]
    if prompt_tokens > max_tokens:
        reasons.append("token_budget_exceeded")
    if reasons:
        return reasons
    err_text = _normalize_error_reason(raw_error)
    if err_text:
        return [err_text]
    return []


def _build_post_findings(
    reasons: list[str], evidence: dict[str, Any]
) -> list[dict[str, Any]]:
    return [
        {
            "logical_id": f"local_zone.{reason}",
            "summary": f"local_zone compute gate failed: {reason}",
            "evidence": dict(evidence),
            "confirmed_by": "rule",
            "status": "open",
        }
        for reason in reasons
    ]


def _build_post_envelope(
    reasons: list[str], evidence: dict[str, Any]
) -> dict[str, Any]:
    checked = ["local_zone.completion"] if not reasons else []
    unchecked = [{"item": "local_zone.completion", "reason": r} for r in reasons]
    return fact_envelope_core.normalize_envelope(
        source="local_zone",
        schema_version="1.0.0",
        checked_scope=checked,
        unchecked_scope=unchecked,
        findings=_build_post_findings(reasons, evidence),
    )


def validate_station_config(config: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize local_zone station configuration."""
    cfg = _require_dict(config, "config")
    raw_max = cfg.get("max_tokens")
    max_tokens = DEFAULT_MAX_TOKENS if raw_max is None else _require_int(raw_max, "max_tokens", 1)
    raw_slots = cfg.get("slots")
    slots = DEFAULT_SLOTS if raw_slots is None else _require_int(raw_slots, "slots", 1)
    expected_model = fact_envelope_core.require_non_empty_str(
        cfg.get("expected_model"), "expected_model"
    )
    expected_prefix = fact_envelope_core.require_non_empty_str(
        cfg.get("expected_prefix_sha256"), "expected_prefix_sha256"
    ).lower()
    return {
        "max_tokens": max_tokens,
        "slots": slots,
        "lifecycle": _resolve_lifecycle(cfg.get("lifecycle")),
        "expected_model": expected_model,
        "expected_prefix_sha256": expected_prefix,
        "invariants": list(COMPUTE_INVARIANTS),
    }


def evaluate_pre_flight(
    station_cfg: dict[str, Any], prompt_tokens: int,
    actual_prefix_sha256: str, actual_model: str, slot_reset_confirmed: bool,
) -> dict[str, Any]:
    """Enforce pre-flight compute invariants before dispatching a completion."""
    cfg = validate_station_config(station_cfg)
    tokens = _require_int(prompt_tokens, "prompt_tokens", 0)
    prefix = _require_str(actual_prefix_sha256, "actual_prefix_sha256").lower()
    model = _require_str(actual_model, "actual_model")
    reset_ok = _require_bool(slot_reset_confirmed, "slot_reset_confirmed")
    reasons = _collect_pre_reasons(cfg, tokens, prefix, model, reset_ok)
    return {
        "allowed": not reasons,
        "fail_closed": bool(reasons),
        "reasons": reasons,
        "prompt_tokens": tokens,
        "max_tokens": cfg["max_tokens"],
        "slot_reset_confirmed": reset_ok,
    }


def evaluate_post_flight(
    raw_result: dict[str, Any], max_tokens: int
) -> dict[str, Any]:
    """Evaluate post-call facts and enforce honest truncation/timeout reporting."""
    raw = _require_dict(raw_result, "raw_result")
    limit = _require_int(max_tokens, "max_tokens", 1)
    prompt_tokens = _extract_non_neg_int(raw, "prompt_tokens", "tokens_evaluated")
    completion_tokens = _extract_non_neg_int(raw, "completion_tokens", "tokens_predicted")
    hit_rate = _compute_prefix_hit_rate(raw, prompt_tokens)
    flags = _extract_post_flags(raw)
    reasons = _collect_post_failures(flags, prompt_tokens, limit, raw.get("error"))
    evidence = {
        "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
        "max_tokens": limit, "prefix_hit_rate": hit_rate,
    }
    return {
        "ok": not reasons, "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens, "prefix_hit_rate": hit_rate,
        "truncated": flags["truncated"], "timed_out": flags["timed_out"],
        "grammar_failed": flags["grammar_failed"],
        "failure_reasons": reasons, "envelope": _build_post_envelope(reasons, evidence),
    }
