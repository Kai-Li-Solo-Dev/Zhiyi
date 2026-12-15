"""Pure, deterministic role-based access control and dispatch boundary core (Layer 1)."""

import copy
import re
from typing import Any

from zhiyi.core.fact_envelope_core import require_non_empty_str

CANONICAL_ROLES: frozenset[str] = frozenset(
    {"maintainer", "overall_auditor", "architect", "co_auditor", "code_builder"}
)
OVERALL_AUDITOR_MODES: frozenset[str] = frozenset({"gate_map", "gate_diff"})
KNOWN_ARTIFACTS: frozenset[str] = frozenset(
    {
        "acceptance",
        "cases",
        "catalog",
        "catalog_unit_slice",
        "conversation_history",
        "decisions",
        "design",
        "diff_slice",
        "guard_scope",
        "product_code",
        "prompt_fn",
        "spec",
        "structure_map",
        "upstream_signatures",
        "zhiyienv",
        "zhiyilink",
        "zhiyimap_diff",
    }
)
SIGNED_EFFECTIVE_STATUSES: frozenset[str] = frozenset(
    {"confirmed", "rejected", "waived"}
)
VALID_EFFECTIVE_STATUSES: frozenset[str] = frozenset(
    {"open", "confirmed", "rejected", "waived", "stale", "archived"}
)
_SIGNED_VISIBILITY_MODES: frozenset[str] = frozenset(
    {"signed_non_stale_unit", "signed_non_stale"}
)
_SOURCE_TO_ARTIFACT: dict[str, str] = {
    "zhiyimap": "catalog",
    "zhiyimap_diff": "zhiyimap_diff",
    "zhiyilink": "zhiyilink",
    "zhiyienv": "zhiyienv",
    "guard_scope": "guard_scope",
}
_PROMPT_FN_RE: re.Pattern[str] = re.compile(
    r"\Aprompt_[A-Za-z0-9_]+\.txt\Z", re.ASCII
)
_PATH_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\Acases(?:_[^/]+)?\.json\Z", re.ASCII), "cases"),
    (re.compile(r"\Acatalog\.json\Z", re.ASCII), "catalog"),
    (re.compile(r"\Adecisions\.json\Z", re.ASCII), "decisions"),
    (re.compile(r"\Aacceptance\.json\Z", re.ASCII), "acceptance"),
    (re.compile(r"\Astructure_map\.md\Z", re.ASCII), "structure_map"),
    (re.compile(r"\Adesign\.md\Z", re.ASCII), "design"),
    (re.compile(r"\Aspec\.md\Z", re.ASCII), "spec"),
    (re.compile(r"\Azhiyilink(?:_[^/]+)?\.json\Z", re.ASCII), "zhiyilink"),
    (re.compile(r"\Azhiyienv(?:_[^/]+)?\.json\Z", re.ASCII), "zhiyienv"),
    (re.compile(r"\Azhiyimap_diff(?:_[^/]+)?\.json\Z", re.ASCII), "zhiyimap_diff"),
)

_RAW_POLICY_SPECS: tuple[tuple[str, str, list[str], bool, bool, bool, bool, bool, str, str], ...] = (
    (
        "maintainer",
        "default",
        ["acceptance", "catalog", "conversation_history", "decisions", "spec", "structure_map", "zhiyienv", "zhiyilink"],
        True,
        False,
        False,
        False,
        False,
        "all",
        "full",
    ),
    (
        "overall_auditor",
        "gate_map",
        ["acceptance", "decisions", "spec", "structure_map"],
        False,
        True,
        False,
        False,
        False,
        "all",
        "none",
    ),
    (
        "overall_auditor",
        "gate_diff",
        ["decisions", "diff_slice", "guard_scope", "spec", "structure_map", "zhiyienv", "zhiyilink", "zhiyimap_diff"],
        False,
        True,
        False,
        False,
        False,
        "all",
        "diff_only",
    ),
    (
        "architect",
        "default",
        ["catalog_unit_slice", "conversation_history", "decisions", "spec"],
        True,
        False,
        False,
        False,
        False,
        "signed_non_stale_unit",
        "unit_slice",
    ),
    (
        "co_auditor",
        "default",
        ["cases", "catalog_unit_slice", "decisions", "design", "spec"],
        False,
        True,
        False,
        False,
        False,
        "signed_non_stale",
        "unit_slice",
    ),
    (
        "code_builder",
        "default",
        ["prompt_fn", "upstream_signatures"],
        False,
        True,
        True,
        True,
        True,
        "none",
        "none",
    ),
)

_ROLE_POLICIES: dict[tuple[str, str], dict[str, Any]] = {
    (role, mode): {
        "role": role,
        "mode": mode,
        "allowed_artifacts": sorted(allowed),
        "forbidden_artifacts": sorted(KNOWN_ARTIFACTS - set(allowed)),
        "conversation_history": conv_hist,
        "read_only": read_only,
        "tools_disabled": tools_disabled,
        "empty_temp_dir": empty_temp_dir,
        "single_turn_no_retry": single_turn,
        "decision_visibility": dec_vis,
        "catalog_scope": cat_scope,
    }
    for (
        role,
        mode,
        allowed,
        conv_hist,
        read_only,
        tools_disabled,
        empty_temp_dir,
        single_turn,
        dec_vis,
        cat_scope,
    ) in _RAW_POLICY_SPECS
}


def _require_exact_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{field_name} must be a non-empty exact string")
    return value


def _resolve_role_mode(role: Any, mode: Any) -> tuple[str, str]:
    if not isinstance(role, str) or role not in CANONICAL_ROLES:
        raise ValueError(f"invalid role: {role!r}")
    resolved = "default" if mode is None else mode
    if not isinstance(resolved, str) or (role, resolved) not in _ROLE_POLICIES:
        raise ValueError(f"invalid mode {mode!r} for role {role!r}")
    return (role, resolved)


def _normalize_optional_unit_id(unit_id: Any, required: bool = False) -> str | None:
    if unit_id is None:
        if required:
            raise ValueError("unit_id is required")
        return None
    return require_non_empty_str(unit_id, "unit_id")


def _normalize_path(raw_path: Any) -> str:
    clean = _require_exact_str(raw_path, "path")
    norm = re.sub(r"/+", "/", clean.replace("\\", "/"))
    while norm.startswith("./"):
        norm = norm[2:]
    if not norm:
        raise ValueError("path must not be empty")
    return norm


def _normalize_changed_files(changed_files: Any) -> frozenset[str] | None:
    if changed_files is None:
        return None
    if not isinstance(changed_files, list):
        raise ValueError("changed_files must be a list")
    return frozenset(_normalize_path(path) for path in changed_files)


def _extract_unit_catalog_slice(catalog: dict[str, Any], unit_id: Any) -> dict[str, Any]:
    clean_unit = _normalize_optional_unit_id(unit_id, required=True)
    units = catalog.get("units")
    if not isinstance(units, dict):
        raise ValueError("catalog.units must be a dict")
    if clean_unit not in units:
        return {"unit_id": clean_unit, "interfaces": [], "importers": [], "env_vars": [], "spec": None}
    entry = units[clean_unit]
    if not isinstance(entry, dict):
        raise ValueError(f"catalog.units[{clean_unit!r}] must be a dict")
    return {
        "unit_id": clean_unit,
        "interfaces": copy.deepcopy(entry.get("interfaces", [])),
        "importers": copy.deepcopy(entry.get("importers", [])),
        "env_vars": copy.deepcopy(entry.get("env_vars", [])),
        "spec": copy.deepcopy(entry.get("spec")),
    }


def _validate_envelope_structure(envelope: Any) -> tuple[str, dict[str, Any]]:
    if not isinstance(envelope, dict):
        raise ValueError("envelope must be a dict")
    source = require_non_empty_str(envelope.get("source"), "envelope.source")
    for key in ("checked_scope", "unchecked_scope", "findings"):
        if not isinstance(envelope.get(key), list):
            raise ValueError(f"envelope.{key} must be a list")
    if any(not isinstance(item, dict) for item in envelope["findings"]):
        raise ValueError("each envelope finding must be a dict")
    return (source, envelope)


def _matches_changed_files(evidence: dict[str, Any], changed_set: frozenset[str]) -> bool:
    raw = evidence.get("file") if "file" in evidence else evidence.get("path")
    if not isinstance(raw, str):
        return False
    try:
        norm = _normalize_path(raw)
    except ValueError:
        return False
    return norm in changed_set


def _finding_matches_filters(
    finding: dict[str, Any], unit_id: str | None, changed_set: frozenset[str] | None
) -> bool:
    evidence = finding.get("evidence")
    if not isinstance(evidence, dict):
        return unit_id is None and changed_set is None
    if unit_id is not None and evidence.get("unit_id") != unit_id:
        return False
    if changed_set is not None:
        return _matches_changed_files(evidence, changed_set)
    return True


def _validate_reconciled_entries(entries: Any) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        raise ValueError("reconciled_entries must be a list")
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("each reconciled entry must be a dict")
        require_non_empty_str(entry.get("id"), "entry.id")
        require_non_empty_str(entry.get("scope"), "entry.scope")
        status = entry.get("effective_status")
        if not isinstance(status, str) or status not in VALID_EFFECTIVE_STATUSES:
            raise ValueError(f"invalid effective_status: {status!r}")
    return entries


def _decision_visible_for_policy(
    entry: dict[str, Any], visibility: str, unit_id: str | None
) -> bool:
    status = entry["effective_status"]
    if visibility == "none" or status == "archived":
        return False
    if visibility in _SIGNED_VISIBILITY_MODES and status not in SIGNED_EFFECTIVE_STATUSES:
        return False
    if unit_id is not None:
        return entry["scope"].strip() in {unit_id, f"unit:{unit_id}", "global"}
    return True


def _check_artifact_keys(
    artifact_map: dict[str, Any], allowed_set: frozenset[str]
) -> tuple[list[str], list[str]]:
    keys = sorted(_require_exact_str(k, "artifact_map key") for k in artifact_map)
    sanitized: list[str] = []
    violations: list[str] = []
    for key in keys:
        if key in allowed_set:
            sanitized.append(key)
        elif key in KNOWN_ARTIFACTS:
            violations.append(f"forbidden_artifact:{key}")
        else:
            violations.append(f"unknown_artifact:{key}")
    return (sanitized, violations)


def _classify_path_artifact(norm_path: str) -> str | None:
    base = norm_path.rsplit("/", 1)[-1]
    if _PROMPT_FN_RE.fullmatch(base) is not None:
        return "prompt_fn"
    lowered = base.lower()
    for pattern, artifact_class in _PATH_PATTERNS:
        if pattern.fullmatch(lowered) is not None:
            return artifact_class
    return None


def _is_path_permitted(norm_path: str, role: str, allowed_set: frozenset[str]) -> bool:
    if not norm_path.rsplit("/", 1)[-1]:
        return False
    if {"..", ".zhiyi"}.intersection(norm_path.lower().split("/")):
        return False
    artifact_class = _classify_path_artifact(norm_path)
    if role == "code_builder":
        return "/" not in norm_path and artifact_class == "prompt_fn"
    return artifact_class is None or artifact_class in allowed_set


def _check_file_paths(
    file_paths: list[Any] | None, role: str, allowed_set: frozenset[str]
) -> list[str]:
    if file_paths is None:
        return []
    violations: list[str] = []
    for raw_path in file_paths:
        norm = _normalize_path(raw_path)
        if not _is_path_permitted(norm, role, allowed_set):
            violations.append(f"forbidden_path:{norm}")
    return violations


def get_role_policy(role: Any, mode: Any = None) -> dict[str, Any]:
    clean_role, clean_mode = _resolve_role_mode(role, mode)
    return copy.deepcopy(_ROLE_POLICIES[(clean_role, clean_mode)])


def is_artifact_allowed(role: Any, artifact_class: Any, mode: Any = None) -> bool:
    policy = get_role_policy(role, mode)
    clean_artifact = _require_exact_str(artifact_class, "artifact_class")
    return clean_artifact in policy["allowed_artifacts"]


def slice_catalog_for_role(
    role: Any, catalog: Any, unit_id: Any = None, mode: Any = None
) -> dict[str, Any]:
    policy = get_role_policy(role, mode)
    if not isinstance(catalog, dict):
        raise ValueError("catalog must be a dict")
    scope = policy["catalog_scope"]
    if scope == "unit_slice":
        return _extract_unit_catalog_slice(catalog, unit_id)
    _normalize_optional_unit_id(unit_id, required=False)
    if scope == "full":
        return copy.deepcopy(catalog)
    return {}


def slice_envelope_for_role(
    role: Any, envelope: Any, unit_id: Any = None, changed_files: Any = None, mode: Any = None
) -> dict[str, Any]:
    policy = get_role_policy(role, mode)
    source, valid_env = _validate_envelope_structure(envelope)
    clean_unit = _normalize_optional_unit_id(unit_id, required=False)
    changed_set = _normalize_changed_files(changed_files)
    artifact_class = _SOURCE_TO_ARTIFACT.get(source)
    if artifact_class not in policy["allowed_artifacts"]:
        return {}
    filtered = [
        copy.deepcopy(f) for f in valid_env["findings"]
        if _finding_matches_filters(f, clean_unit, changed_set)
    ]
    result: dict[str, Any] = {"source": source}
    if "schema_version" in valid_env:
        result["schema_version"] = copy.deepcopy(valid_env["schema_version"])
    result["checked_scope"] = copy.deepcopy(valid_env["checked_scope"])
    result["unchecked_scope"] = copy.deepcopy(valid_env["unchecked_scope"])
    result["findings"] = filtered
    return result


def slice_decisions_for_role(
    role: Any, reconciled_entries: Any, unit_id: Any = None, mode: Any = None
) -> list[dict[str, Any]]:
    policy = get_role_policy(role, mode)
    entries = _validate_reconciled_entries(reconciled_entries)
    visibility = policy["decision_visibility"]
    need_unit = visibility == "signed_non_stale_unit"
    clean_unit = _normalize_optional_unit_id(unit_id, required=need_unit)
    return [
        copy.deepcopy(entry)
        for entry in entries
        if _decision_visible_for_policy(entry, visibility, clean_unit)
    ]


def validate_dispatch_boundary(
    role: Any, artifact_map: Any, file_paths: Any = None, mode: Any = None
) -> dict[str, Any]:
    if not isinstance(artifact_map, dict):
        raise ValueError("artifact_map must be a dict")
    if file_paths is not None and not isinstance(file_paths, list):
        raise ValueError("file_paths must be a list or None")
    try:
        policy = get_role_policy(role, mode)
    except ValueError:
        return {"allowed": False, "violations": ["invalid_role_or_mode"], "sanitized_keys": []}
    allowed_set = frozenset(policy["allowed_artifacts"])
    sanitized, violations = _check_artifact_keys(artifact_map, allowed_set)
    violations.extend(_check_file_paths(file_paths, policy["role"], allowed_set))
    return {"allowed": not violations, "violations": violations, "sanitized_keys": sanitized}
