"""Pure, deterministic scope boundary and product guard core (Layer 1 — System Core)."""

import re
from typing import Any

from zhiyi.core import fact_envelope_core

DEFAULT_WARN_THRESHOLD: int = 1
DEFAULT_ESCALATE_THRESHOLD: int = 2
DEFAULT_HALT_THRESHOLD: int = 3
GUARD_LEVELS: tuple[str, ...] = ("clear", "warn", "escalate", "halt")
VALID_EVENT_KINDS: frozenset[str] = frozenset(
    {"pass", "failure", "scope_violation", "guard_warning"}
)
VALID_COUNT_MODES: frozenset[str] = frozenset({"consecutive", "cumulative"})
DEFAULT_ENVELOPE_SOURCE: str = "guard_scope"
DEFAULT_SCHEMA_VERSION: str = "1.0.0"

_CONTROL_CHAR_RE: re.Pattern[str] = re.compile(r"[\x00-\x1f\x7f]")
_FORBIDDEN_PATH_RE: re.Pattern[str] = re.compile(r"\A(?:/|[A-Za-z]:)|/\Z")
_MULTI_SLASH_RE: re.Pattern[str] = re.compile(r"/+")
_PARTIAL_DS_RE: re.Pattern[str] = re.compile(r"[^/]\*\*|\*\*[^/]")
_SCOPE_FINDING_META: dict[str, tuple[str, str]] = {
    "excluded_hit": ("GUARD-SCOPE-EXCLUDED", "Changed file matches excluded glob"),
    "out_of_scope": ("GUARD-SCOPE-OUT", "Changed file is outside allowed scope globs"),
}


def _validate_raw_text(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a str")
    if not value or value != value.strip():
        raise ValueError(f"{field_name} must be a non-empty trimmed string")
    if _CONTROL_CHAR_RE.search(value) is not None:
        raise ValueError(f"{field_name} must not contain control characters")
    return value


def _clean_posix_segments(raw_text: str, field_name: str) -> list[str]:
    posix = _MULTI_SLASH_RE.sub("/", raw_text.replace("\\", "/"))
    if _FORBIDDEN_PATH_RE.search(posix) is not None:
        raise ValueError(f"{field_name} must be a relative path without trailing slash")
    parts: list[str] = []
    for seg in posix.split("/"):
        if seg == "..":
            raise ValueError(f"{field_name} must not contain '..' traversal segments")
        if seg != ".":
            parts.append(seg)
    if not parts:
        raise ValueError(f"{field_name} must contain at least one path segment")
    return parts


def _normalize_glob_segments(raw_pattern: Any) -> list[str]:
    clean = _validate_raw_text(raw_pattern, "pattern")
    parts = _clean_posix_segments(clean, "pattern")
    if _PARTIAL_DS_RE.search("/".join(parts)) is not None:
        raise ValueError("glob pattern must use '**' only as a full path segment")
    collapsed: list[str] = []
    for seg in parts:
        if seg != "**" or collapsed[-1:] != ["**"]:
            collapsed.append(seg)
    return collapsed


def _glob_segment_piece(segments: list[str], idx: int, last: int) -> str:
    seg = segments[idx]
    if seg == "**":
        return r"(?:.+/)?" if idx == 0 else r"/.+" if idx == last else r"(?:/.*)?"
    body = re.escape(seg).replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
    prefix = "" if idx == 0 or segments[:idx] == ["**"] else "/"
    return prefix + body


def _compile_glob_regex(segments: list[str]) -> re.Pattern[str]:
    if segments == ["**"]:
        return re.compile(r"\A.+\Z")
    last = len(segments) - 1
    pieces = [_glob_segment_piece(segments, i, last) for i in range(len(segments))]
    return re.compile(r"\A" + "".join(pieces) + r"\Z")


def _compile_glob_list(globs: Any, field_name: str) -> list[re.Pattern[str]]:
    if not isinstance(globs, list):
        raise TypeError(f"{field_name} must be a list")
    return [_compile_glob_regex(_normalize_glob_segments(p)) for p in globs]


def _partition_scoped_files(
    checked_files: list[str],
    include_res: list[re.Pattern[str]],
    exclude_res: list[re.Pattern[str]],
) -> tuple[list[str], list[str], list[str]]:
    in_scope: list[str] = []
    out_of_scope: list[str] = []
    excluded_hits: list[str] = []
    for path in checked_files:
        if any(rx.fullmatch(path) is not None for rx in exclude_res):
            excluded_hits.append(path)
        elif any(rx.fullmatch(path) is not None for rx in include_res):
            in_scope.append(path)
        else:
            out_of_scope.append(path)
    return (in_scope, out_of_scope, excluded_hits)


def _validate_int_value(value: Any, field_name: str, minimum: int) -> int:
    if type(value) is not int:
        raise TypeError(f"{field_name} must be an int")
    if value < minimum:
        raise ValueError(f"{field_name} must be >= {minimum}")
    return value


def _parse_guard_event(event: Any) -> tuple[str, int]:
    if not isinstance(event, dict):
        raise TypeError("event must be a dict")
    kind = event.get("kind")
    if not isinstance(kind, str):
        raise TypeError("event.kind must be a str")
    if kind not in VALID_EVENT_KINDS:
        raise ValueError(f"invalid event.kind: {kind!r}")
    if kind == "pass":
        weight = _validate_int_value(event.get("weight", 0), "event.weight", 0)
        if weight != 0:
            raise ValueError("pass event weight must be 0")
        return (kind, weight)
    weight = _validate_int_value(event.get("weight", 1), "event.weight", 1)
    return (kind, weight)


def _tally_guard_events(events: list[dict[str, Any]], count_mode: str) -> dict[str, Any]:
    counts = {"pass": 0, "failure": 0, "scope_violation": 0, "guard_warning": 0}
    total = 0
    current = 0
    peak = 0
    for event in events:
        kind, weight = _parse_guard_event(event)
        counts[kind] += 1
        if kind == "pass":
            current = 0
        else:
            total += weight
            current += weight
            peak = max(peak, current)
    effective = current if count_mode == "consecutive" else total
    return {
        "count_mode": count_mode,
        "effective_strikes": effective,
        "total_strikes": total,
        "max_consecutive_strikes": peak,
        "event_count": len(events),
        "counts_by_kind": counts,
    }


def _require_str_list(items: Any, field_name: str) -> list[str]:
    if not isinstance(items, list):
        raise TypeError(f"{field_name} must be a list")
    return [fact_envelope_core.require_non_empty_str(item, field_name) for item in items]


def _collect_scope_findings(
    scope_result: Any, checked_scope: list[str], findings: list[dict[str, Any]]
) -> None:
    if not isinstance(scope_result, dict):
        raise TypeError("scope_result must be a dict")
    checked = _require_str_list(scope_result.get("checked_files"), "scope_result.checked_files")
    excluded = _require_str_list(scope_result.get("excluded_hits"), "scope_result.excluded_hits")
    out_scope = _require_str_list(scope_result.get("out_of_scope"), "scope_result.out_of_scope")
    checked_scope.append("scope_boundary")
    checked_scope.extend(checked)
    groups = (("excluded_hit", sorted(set(excluded))), ("out_of_scope", sorted(set(out_scope))))
    for violation, paths in groups:
        prefix, summary_prefix = _SCOPE_FINDING_META[violation]
        for path in paths:
            findings.append({
                "logical_id": f"{prefix}:{path}",
                "summary": f"{summary_prefix}: {path}",
                "evidence": {"file": path, "violation": violation},
                "confirmed_by": "rule",
                "status": "open",
            })


def _collect_guard_findings(
    guard_result: Any, checked_scope: list[str], findings: list[dict[str, Any]]
) -> None:
    if not isinstance(guard_result, dict):
        raise TypeError("guard_result must be a dict")
    level = guard_result.get("level")
    if not isinstance(level, str) or level not in GUARD_LEVELS:
        raise ValueError(f"invalid guard_result.level: {level!r}")
    strikes = _validate_int_value(guard_result.get("effective_strikes"), "guard_result.effective_strikes", 0)
    remaining = _validate_int_value(guard_result.get("remaining_before_halt"), "guard_result.remaining_before_halt", 0)
    checked_scope.append("guard_tier")
    if level == "clear":
        return
    req_human = bool(guard_result.get("requires_human", level in {"escalate", "halt"}))
    halted = bool(guard_result.get("halted", level == "halt"))
    findings.append({
        "logical_id": f"GUARD-TIER-{level.upper()}",
        "summary": f"Product guard reached level '{level}' with {strikes} strike(s)",
        "evidence": {"level": level, "effective_strikes": strikes, "remaining_before_halt": remaining, "requires_human": req_human, "halted": halted},
        "confirmed_by": "rule",
        "status": "open",
    })


def normalize_rel_path(raw_path: Any) -> str:
    clean = _validate_raw_text(raw_path, "path")
    return "/".join(_clean_posix_segments(clean, "path"))


def match_glob(path: Any, pattern: Any) -> bool:
    norm_path = normalize_rel_path(path)
    regex = _compile_glob_regex(_normalize_glob_segments(pattern))
    return regex.fullmatch(norm_path) is not None


def evaluate_scope_boundary(
    changed_files: Any,
    include_globs: Any,
    exclude_globs: Any = None,
) -> dict[str, Any]:
    if not isinstance(changed_files, list):
        raise TypeError("changed_files must be a list")
    include_res = _compile_glob_list(include_globs, "include_globs")
    raw_excludes = [] if exclude_globs is None else exclude_globs
    exclude_res = _compile_glob_list(raw_excludes, "exclude_globs")
    checked_files = sorted({normalize_rel_path(p) for p in changed_files})
    in_scope, out_of_scope, excluded_hits = _partition_scoped_files(
        checked_files, include_res, exclude_res
    )
    violation_count = len(out_of_scope) + len(excluded_hits)
    return {
        "passed": violation_count == 0,
        "in_scope": in_scope,
        "out_of_scope": out_of_scope,
        "excluded_hits": excluded_hits,
        "checked_files": checked_files,
        "violation_count": violation_count,
    }


def classify_guard_level(
    strikes: Any,
    warn_threshold: Any = DEFAULT_WARN_THRESHOLD,
    escalate_threshold: Any = DEFAULT_ESCALATE_THRESHOLD,
    halt_threshold: Any = DEFAULT_HALT_THRESHOLD,
) -> dict[str, Any]:
    s = _validate_int_value(strikes, "strikes", 0)
    warn = _validate_int_value(warn_threshold, "warn_threshold", 1)
    escalate = _validate_int_value(escalate_threshold, "escalate_threshold", 1)
    halt = _validate_int_value(halt_threshold, "halt_threshold", 1)
    if not (warn < escalate < halt):
        raise ValueError("thresholds must satisfy 1 <= warn < escalate < halt")
    level = "halt" if s >= halt else "escalate" if s >= escalate else "warn" if s >= warn else "clear"
    return {
        "strikes": s,
        "level": level,
        "remaining_before_halt": max(0, halt - s),
        "requires_human": level in {"escalate", "halt"},
        "halted": level == "halt",
        "thresholds": {"warn": warn, "escalate": escalate, "halt": halt},
    }


def evaluate_guard_strikes(
    events: Any,
    warn_threshold: Any = DEFAULT_WARN_THRESHOLD,
    escalate_threshold: Any = DEFAULT_ESCALATE_THRESHOLD,
    halt_threshold: Any = DEFAULT_HALT_THRESHOLD,
    count_mode: Any = "consecutive",
) -> dict[str, Any]:
    if not isinstance(events, list):
        raise TypeError("events must be a list")
    if not isinstance(count_mode, str):
        raise TypeError("count_mode must be a str")
    if count_mode not in VALID_COUNT_MODES:
        raise ValueError(f"invalid count_mode: {count_mode!r}")
    tally = _tally_guard_events(events, count_mode)
    tier = classify_guard_level(tally["effective_strikes"], warn_threshold, escalate_threshold, halt_threshold)
    return {
        **tally,
        "level": tier["level"],
        "remaining_before_halt": tier["remaining_before_halt"],
        "requires_human": tier["requires_human"],
        "halted": tier["halted"],
        "thresholds": tier["thresholds"],
    }


def build_guard_envelope(
    scope_result: Any = None,
    guard_result: Any = None,
    source: str = DEFAULT_ENVELOPE_SOURCE,
    schema_version: str = DEFAULT_SCHEMA_VERSION,
    unchecked_scope: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    if scope_result is None and guard_result is None:
        raise ValueError("at least one of scope_result or guard_result is required")
    checked_scope: list[str] = []
    findings: list[dict[str, Any]] = []
    if scope_result is not None:
        _collect_scope_findings(scope_result, checked_scope, findings)
    if guard_result is not None:
        _collect_guard_findings(guard_result, checked_scope, findings)
    unchecked = [] if unchecked_scope is None else unchecked_scope
    return fact_envelope_core.normalize_envelope(
        source, schema_version, checked_scope, unchecked, findings
    )
