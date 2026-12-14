"""Pure, deterministic link & product-review core (Layer 1 — System Core)."""

import re
from typing import Any

from zhiyi.core import fact_envelope_core

ENVELOPE_SOURCE: str = "link_review_core"
MANIFEST_HASH_FIELDS: tuple[str, ...] = (
    "shipped_sha256",
    "spec_sha256",
    "design_sha256",
    "cases_sha256",
)
MANIFEST_STATUSES: frozenset[str] = frozenset(
    {"clean", "hash_drift", "path_drift", "duplicate_source", "missing_manifest"}
)
SUPPORTED_FINDING_KINDS: frozenset[str] = frozenset(
    {
        "missing_manifest",
        "hash_drift",
        "path_drift",
        "duplicate_source",
        "spec_without_code",
        "code_without_spec",
        "broken_fqn_link",
        "missing_doc_map_entry",
    }
)

_UNIT_NAME_RE: re.Pattern[str] = re.compile(r"\A[a-z][a-z0-9_]*\Z", re.ASCII)
_UNIT_FQN_RE: re.Pattern[str] = re.compile(
    r"\Aunit:([a-z][a-z0-9_]*)::([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\Z",
    re.ASCII,
)
_MODULE_FQN_RE: re.Pattern[str] = re.compile(
    r"\A([A-Za-z_][A-Za-z0-9_]*(?:[./][A-Za-z_][A-Za-z0-9_]*)*)::([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\Z",
    re.ASCII,
)
_REL_ROOT_RE: re.Pattern[str] = re.compile(
    r"\A[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\Z", re.ASCII
)
_EXT_RE: re.Pattern[str] = re.compile(r"\A\.[A-Za-z0-9]+\Z", re.ASCII)
_SHA256_RE: re.Pattern[str] = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_DIAGNOSTIC_TEMPLATES: dict[str, tuple[str | None, str, str, str, str]] = {
    "missing_manifest": (
        None,
        "manifest",
        "Unit '{unit}' is missing .build_manifest.json for hash and path verification.",
        "Run zhiyi build to generate units/{unit}/.build_manifest.json with current hashes.",
        "zhiyi build && zhiyi verify --only review",
    ),
    "hash_drift": (
        "field",
        "shipped_sha256",
        "Manifest hash '{subject}' for unit '{unit}' does not match the actual file SHA-256.",
        "Re-run zhiyi build or update '{subject}' in units/{unit}/.build_manifest.json to the actual SHA-256.",
        "zhiyi build && zhiyi verify --only review",
    ),
    "path_drift": (
        None,
        "shipped_path",
        "Manifest shipped_path for unit '{unit}' does not match the configured target_src_root path.",
        "Update shipped_path in units/{unit}/.build_manifest.json to the expected target_src_root path.",
        "zhiyi build && zhiyi verify --only review",
    ),
    "duplicate_source": (
        "duplicate_path",
        "{path}",
        "Duplicate source file '{subject}' exists in units/{unit}/ alongside target_src_root.",
        "Remove duplicate source '{subject}' and keep only the single source under target_src_root.",
        "zhiyi verify --only review",
    ),
    "spec_without_code": (
        "spec_id",
        "unknown",
        "Spec requirement '{subject}' in unit '{unit}' has no valid FQN link to a code symbol.",
        "Implement the code symbol and add a valid FQN link for '{subject}' in {path}.",
        "zhiyi verify --only review",
    ),
    "code_without_spec": (
        "symbol",
        "unknown",
        "Code symbol '{subject}' in unit '{unit}' is not linked to any spec requirement.",
        "Add a numbered spec requirement in units/{unit}/spec.md or remove orphan symbol '{subject}'.",
        "zhiyi verify --only review",
    ),
    "broken_fqn_link": (
        "fqn",
        "unknown",
        "Logical FQN link '{subject}' in unit '{unit}' is broken or unresolved.",
        "Fix FQN link '{subject}' in {path} to reference a valid spec_id, target, and symbol.",
        "zhiyi verify --only review",
    ),
    "missing_doc_map_entry": (
        "doc_path",
        "structure_map.md",
        "Unit '{unit}' is missing a corresponding entry in '{subject}'.",
        "Register unit '{unit}' and its target_src_root path in '{subject}'.",
        "zhiyi verify --only review",
    ),
}


def _validate_unit_name(unit_name: Any) -> str:
    clean = fact_envelope_core.require_non_empty_str(unit_name, "unit_name")
    if _UNIT_NAME_RE.fullmatch(clean) is None:
        raise ValueError(f"invalid unit_name: {clean!r}")
    return clean


def _normalize_rel_root(target_src_root: Any) -> str:
    raw = fact_envelope_core.require_non_empty_str(target_src_root, "target_src_root")
    stripped = raw.rstrip("/")
    if _REL_ROOT_RE.fullmatch(stripped) is None:
        raise ValueError(f"invalid target_src_root: {target_src_root!r}")
    if any(seg in (".", "..") for seg in stripped.split("/")):
        raise ValueError(f"invalid target_src_root segment: {target_src_root!r}")
    return stripped


def _normalize_str_set(items: Any, field_name: str) -> set[str]:
    if not isinstance(items, list):
        raise ValueError(f"{field_name} must be a list")
    return {fact_envelope_core.require_non_empty_str(item, f"{field_name} item") for item in items}


def _find_duplicate_sources(unit_dir_files: Any, expected_filename: str) -> list[str]:
    if not isinstance(unit_dir_files, list):
        raise ValueError("unit_dir_files must be a list")
    dups: set[str] = set()
    for entry in unit_dir_files:
        clean = fact_envelope_core.require_non_empty_str(entry, "unit_dir_files item")
        basename = clean.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        if basename == expected_filename:
            dups.add(clean)
    return sorted(dups)


def _link_failure_reason(
    sid: str, parsed: dict[str, str], unit_name: str,
    expected_module: str, spec_set: set[str], symbol_set: set[str],
) -> str | None:
    if sid not in spec_set:
        return "unknown_spec_id"
    expected_target = unit_name if parsed["kind"] == "unit" else expected_module
    if parsed["target"] != expected_target:
        return "target_mismatch"
    if parsed["symbol"] not in symbol_set:
        return "unknown_symbol"
    return None


def _evaluate_single_link(
    link: Any, unit_name: str, expected_module: str,
    spec_set: set[str], symbol_set: set[str], expected_path: str,
) -> tuple[dict[str, str] | None, dict[str, str] | None]:
    if not isinstance(link, dict):
        raise ValueError("fqn_links item must be a dict")
    sid = fact_envelope_core.require_non_empty_str(link.get("spec_id"), "fqn_links.spec_id")
    raw_fqn = fact_envelope_core.require_non_empty_str(link.get("fqn"), "fqn_links.fqn")
    try:
        parsed = parse_logical_fqn(raw_fqn)
    except ValueError:
        return (None, {"spec_id": sid, "fqn": raw_fqn, "reason": "invalid_fqn_syntax"})
    reason = _link_failure_reason(sid, parsed, unit_name, expected_module, spec_set, symbol_set)
    if reason is not None:
        return (None, {"spec_id": sid, "fqn": raw_fqn, "reason": reason})
    valid = {"spec_id": sid, "fqn": parsed["canonical"], "symbol": parsed["symbol"], "path": expected_path}
    return (valid, None)


def _evaluate_all_links(
    fqn_links: Any, unit_name: str, expected_module: str,
    spec_set: set[str], symbol_set: set[str], expected_path: str,
) -> tuple[list[dict[str, str]], list[dict[str, str]], set[str], set[str]]:
    if not isinstance(fqn_links, list):
        raise ValueError("fqn_links must be a list")
    valid_links: list[dict[str, str]] = []
    broken_links: list[dict[str, str]] = []
    linked_specs: set[str] = set()
    linked_symbols: set[str] = set()
    for link in fqn_links:
        valid, broken = _evaluate_single_link(
            link, unit_name, expected_module, spec_set, symbol_set, expected_path
        )
        if valid is not None:
            valid_links.append(valid)
            linked_specs.add(valid["spec_id"])
            linked_symbols.add(valid["symbol"])
        elif broken is not None:
            broken_links.append(broken)
    return (valid_links, broken_links, linked_specs, linked_symbols)


def _validate_actual_hashes(actual_hashes: Any) -> dict[str, str]:
    if not isinstance(actual_hashes, dict):
        raise ValueError("actual_hashes must be a dict")
    clean: dict[str, str] = {}
    for field in MANIFEST_HASH_FIELDS:
        val = actual_hashes.get(field)
        if not isinstance(val, str) or _SHA256_RE.fullmatch(val) is None:
            raise ValueError(f"invalid SHA-256 for {field}: {val!r}")
        clean[field] = val
    return clean


def _normalize_manifest_path(raw_path: Any) -> str | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    cleaned = raw_path.strip().removeprefix("./").rstrip("/")
    return cleaned or None


def _collect_hash_drift(
    manifest: dict[str, Any], clean_hashes: dict[str, str]
) -> list[dict[str, str]]:
    drifted: list[dict[str, str]] = []
    for field in MANIFEST_HASH_FIELDS:
        raw_rec = manifest.get(field)
        rec = raw_rec if isinstance(raw_rec, str) else ""
        actual = clean_hashes[field]
        if rec != actual:
            drifted.append({"field": field, "recorded": rec, "actual": actual})
    return drifted


def _classify_manifest_status(
    is_missing: bool, has_duplicate: bool, path_mismatch: bool, has_hash_drift: bool
) -> str:
    if is_missing:
        return "missing_manifest"
    if has_duplicate:
        return "duplicate_source"
    if path_mismatch:
        return "path_drift"
    if has_hash_drift:
        return "hash_drift"
    return "clean"


def _build_patch(kind: str, unit: str, path: str, detail: dict[str, Any]) -> dict[str, Any]:
    mpath = f"units/{unit}/.build_manifest.json"
    patches: dict[str, dict[str, Any]] = {
        "missing_manifest": {"op": "add", "path": mpath, "value": {"unit": unit, "shipped_path": detail.get("expected_path", path)}},
        "hash_drift": {"op": "replace", "path": f"{mpath}#/{detail.get('field', 'shipped_sha256')}", "value": detail.get("actual", "")},
        "path_drift": {"op": "replace", "path": f"{mpath}#/shipped_path", "value": detail.get("expected_path", path)},
        "duplicate_source": {"op": "remove", "path": detail.get("duplicate_path", path), "value": None},
        "spec_without_code": {"op": "add", "path": path, "value": {"spec_id": detail.get("spec_id", ""), "unit": unit}},
        "code_without_spec": {"op": "add", "path": f"units/{unit}/spec.md", "value": {"symbol": detail.get("symbol", ""), "unit": unit}},
        "broken_fqn_link": {"op": "replace", "path": path, "value": {"spec_id": detail.get("spec_id", ""), "fqn": f"unit:{unit}::<symbol>"}},
        "missing_doc_map_entry": {"op": "add", "path": detail.get("doc_path", "structure_map.md"), "value": {"unit": unit, "path": path}},
    }
    return patches[kind]


def _collect_link_findings(unit: str, link_audit: Any) -> list[dict[str, Any]]:
    if not isinstance(link_audit, dict):
        raise ValueError("link_audit must be a dict")
    expected = link_audit.get("expected_shipped_path", "")
    spec_path = f"units/{unit}/spec.md"
    out: list[dict[str, Any]] = []
    for dup in link_audit.get("duplicate_sources", []):
        out.append({"kind": "duplicate_source", "unit": unit, "path": dup, "detail": {"duplicate_path": dup, "expected_path": expected}})
    for sid in link_audit.get("spec_without_code", []):
        out.append({"kind": "spec_without_code", "unit": unit, "path": spec_path, "detail": {"spec_id": sid}})
    for sym in link_audit.get("code_without_spec", []):
        out.append({"kind": "code_without_spec", "unit": unit, "path": expected, "detail": {"symbol": sym}})
    for entry in link_audit.get("broken_fqn_links", []):
        out.append({"kind": "broken_fqn_link", "unit": unit, "path": spec_path, "detail": entry})
    return out


def _collect_manifest_findings(unit: str, manifest_result: Any) -> list[dict[str, Any]]:
    if not isinstance(manifest_result, dict):
        raise ValueError("manifest_result must be a dict")
    mpath = f"units/{unit}/.build_manifest.json"
    expected = manifest_result.get("expected_shipped_path", "")
    out: list[dict[str, Any]] = []
    if manifest_result.get("status") == "missing_manifest":
        out.append({"kind": "missing_manifest", "unit": unit, "path": mpath, "detail": {"expected_path": expected}})
    if manifest_result.get("path_mismatch") is True:
        out.append({"kind": "path_drift", "unit": unit, "path": mpath, "detail": {"expected_path": expected}})
    for entry in manifest_result.get("drifted_hashes", []):
        out.append({"kind": "hash_drift", "unit": unit, "path": mpath, "detail": entry})
    return out


def _to_envelope_finding(diag: dict[str, Any]) -> dict[str, Any]:
    return {
        "logical_id": diag["logical_id"],
        "summary": f"{diag['where']}: {diag['why']}",
        "evidence": {
            "kind": diag["kind"], "unit": diag["unit"], "where": diag["where"],
            "why": diag["why"], "how": diag["how"], "next": diag["next"], "patch": diag["patch"],
        },
        "confirmed_by": "rule",
        "status": "open",
    }


def parse_logical_fqn(fqn: Any) -> dict[str, str]:
    clean = fact_envelope_core.require_non_empty_str(fqn, "fqn")
    unit_match = _UNIT_FQN_RE.fullmatch(clean)
    if unit_match is not None:
        target, symbol = unit_match.groups()
        return {"kind": "unit", "target": target, "symbol": symbol, "canonical": f"unit:{target}::{symbol}"}
    mod_match = _MODULE_FQN_RE.fullmatch(clean)
    if mod_match is not None:
        raw_target, symbol = mod_match.groups()
        target = raw_target.replace("/", ".")
        return {"kind": "module", "target": target, "symbol": symbol, "canonical": f"{target}::{symbol}"}
    raise ValueError(f"invalid logical FQN: {fqn!r}")


def resolve_unit_source_path(unit_name: Any, target_src_root: Any, ext: str = ".py") -> str:
    clean_unit = _validate_unit_name(unit_name)
    clean_root = _normalize_rel_root(target_src_root)
    clean_ext = fact_envelope_core.require_non_empty_str(ext, "ext")
    if _EXT_RE.fullmatch(clean_ext) is None:
        raise ValueError(f"invalid ext: {ext!r}")
    return f"{clean_root}/{clean_unit}{clean_ext}"


def audit_unit_links(
    unit_name: Any, target_src_root: Any, spec_ids: Any, code_symbols: Any,
    fqn_links: Any, unit_dir_files: Any, ext: str = ".py",
) -> dict[str, Any]:
    clean_unit = _validate_unit_name(unit_name)
    clean_root = _normalize_rel_root(target_src_root)
    expected_path = resolve_unit_source_path(clean_unit, clean_root, ext)
    expected_module = f"{clean_root.replace('/', '.')}.{clean_unit}"
    spec_set = _normalize_str_set(spec_ids, "spec_ids")
    symbol_set = _normalize_str_set(code_symbols, "code_symbols")
    duplicate_sources = _find_duplicate_sources(unit_dir_files, expected_path.rsplit("/", 1)[-1])
    valid_links, broken_fqn_links, linked_specs, linked_symbols = _evaluate_all_links(
        fqn_links, clean_unit, expected_module, spec_set, symbol_set, expected_path
    )
    spec_without_code = sorted(spec_set - linked_specs)
    code_without_spec = sorted(symbol_set - linked_symbols)
    ok = not any((duplicate_sources, spec_without_code, code_without_spec, broken_fqn_links))
    return {
        "unit": clean_unit, "expected_shipped_path": expected_path,
        "duplicate_sources": duplicate_sources, "spec_without_code": spec_without_code,
        "code_without_spec": code_without_spec, "broken_fqn_links": broken_fqn_links,
        "valid_links": valid_links, "ok": ok,
    }


def reconcile_manifest(
    unit_name: Any, target_src_root: Any, manifest: Any,
    actual_hashes: Any, has_duplicate_source: bool = False, ext: str = ".py",
) -> dict[str, Any]:
    clean_unit = _validate_unit_name(unit_name)
    expected_path = resolve_unit_source_path(clean_unit, target_src_root, ext)
    clean_hashes = _validate_actual_hashes(actual_hashes)
    if type(has_duplicate_source) is not bool:
        raise ValueError("has_duplicate_source must be a bool")
    if manifest is not None and not isinstance(manifest, dict):
        raise ValueError("manifest must be a dict or None")
    is_missing = not manifest
    if is_missing:
        recorded_path, path_mismatch, drifted_hashes = None, False, []
    else:
        recorded_path = _normalize_manifest_path(manifest.get("shipped_path"))
        path_mismatch = recorded_path != expected_path
        drifted_hashes = _collect_hash_drift(manifest, clean_hashes)
    status = _classify_manifest_status(is_missing, has_duplicate_source, path_mismatch, bool(drifted_hashes))
    return {
        "unit": clean_unit, "status": status, "expected_shipped_path": expected_path,
        "recorded_shipped_path": recorded_path, "path_mismatch": path_mismatch,
        "drifted_hashes": drifted_hashes, "has_duplicate_source": has_duplicate_source,
        "ok": status == "clean",
    }


def build_review_diagnostic(finding: Any) -> dict[str, Any]:
    if not isinstance(finding, dict):
        raise ValueError("finding must be a dict")
    kind = fact_envelope_core.require_non_empty_str(finding.get("kind"), "kind")
    if kind not in SUPPORTED_FINDING_KINDS:
        raise ValueError(f"unsupported finding kind: {kind!r}")
    unit = _validate_unit_name(finding.get("unit"))
    path = fact_envelope_core.require_non_empty_str(finding.get("path"), "path")
    detail = finding.get("detail")
    if detail is None:
        detail = {}
    if not isinstance(detail, dict):
        raise ValueError("detail must be a dict or None")
    subj_key, default_subj, why_tpl, how_tpl, next_cmd = _DIAGNOSTIC_TEMPLATES[kind]
    subject = detail.get(subj_key) or default_subj.format(path=path)
    return {
        "kind": kind, "unit": unit, "logical_id": f"link_review:{unit}:{kind}:{subject}",
        "where": f"{path} ({unit})", "why": why_tpl.format(unit=unit, subject=subject, path=path),
        "how": how_tpl.format(unit=unit, subject=subject, path=path), "next": next_cmd,
        "patch": _build_patch(kind, unit, path, detail),
    }


def build_link_review_envelope(
    unit_name: Any, target_src_root: Any, link_audit: Any, manifest_result: Any,
    extra_findings: Any = None, unchecked_scope: Any = None, schema_version: str = "1.0.0",
) -> dict[str, Any]:
    clean_unit = _validate_unit_name(unit_name)
    clean_root = _normalize_rel_root(target_src_root)
    extras = [] if extra_findings is None else extra_findings
    if not isinstance(extras, list):
        raise ValueError("extra_findings must be a list or None")
    unchecked = [] if unchecked_scope is None else unchecked_scope
    checked = [f"manifest:{clean_unit}", f"src_root:{clean_root}", f"unit:{clean_unit}"]
    raw_findings = (
        _collect_link_findings(clean_unit, link_audit)
        + _collect_manifest_findings(clean_unit, manifest_result)
        + extras
    )
    env_findings = [_to_envelope_finding(build_review_diagnostic(item)) for item in raw_findings]
    return fact_envelope_core.normalize_envelope(
        ENVELOPE_SOURCE, schema_version, checked, unchecked, env_findings
    )
