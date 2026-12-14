"""Pure, deterministic auditor report verification core (Layer 1 — System Core)."""

from typing import Any

from zhiyi.core import decision_ledger_core, fact_envelope_core

VALID_VERDICTS: frozenset[str] = frozenset({"PASS", "FLAG"})
VALID_ROLES: frozenset[str] = frozenset({"co_auditor", "overall_auditor"})
MAX_HUMAN_DECISIONS: int = 3
_CODE_SCHEMA: str = "schema_error"
_CODE_DECISION_LIMIT: str = "human_decision_limit"
_CODE_VERDICT_INCONSISTENCY: str = "verdict_inconsistency"
_CODE_CITATION_HALLUCINATION: str = "citation_hallucination"
_CODE_MISSING_UNCHECKED: str = "missing_unchecked_disclosure"
_CODE_RELITIGATION: str = "decision_relitigation"


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_source_texts(source_texts: Any) -> dict[str, str]:
    if not isinstance(source_texts, dict):
        raise ValueError("source_texts must be a dict")
    validated: dict[str, str] = {}
    for raw_key, text in source_texts.items():
        key = fact_envelope_core.require_non_empty_str(raw_key, "source_texts key")
        if key in validated:
            raise ValueError(f"duplicate source_texts key: {key}")
        if not isinstance(text, str):
            raise ValueError(f"source_texts value for {key} must be a string")
        validated[key] = text
    return validated


def _validate_pair_dict_list(
    raw_items: Any, field: str, key_a: str, key_b: str
) -> list[dict[str, str]]:
    if not isinstance(raw_items, list):
        return [{"code": _CODE_SCHEMA, "field": field, "detail": "must be a list"}]
    violations: list[dict[str, str]] = []
    for idx, item in enumerate(raw_items):
        loc = f"{field}[{idx}]"
        if not isinstance(item, dict):
            violations.append({"code": _CODE_SCHEMA, "field": loc, "detail": "must be a dict"})
        elif not (_is_non_empty_str(item.get(key_a)) and _is_non_empty_str(item.get(key_b))):
            detail = f"{key_a} and {key_b} must be non-empty strings"
            violations.append({"code": _CODE_SCHEMA, "field": loc, "detail": detail})
    return violations


def _validate_finding_item(item: Any, loc: str) -> list[dict[str, str]]:
    if not isinstance(item, dict):
        return [{"code": _CODE_SCHEMA, "field": loc, "detail": "finding must be a dict"}]
    violations: list[dict[str, str]] = []
    if not _is_non_empty_str(item.get("summary")):
        violations.append(
            {"code": _CODE_SCHEMA, "field": f"{loc}.summary", "detail": "must be a non-empty string"}
        )
    if "blocking" in item and not isinstance(item["blocking"], bool):
        violations.append(
            {"code": _CODE_SCHEMA, "field": f"{loc}.blocking", "detail": "must be a bool"}
        )
    if "citations" in item:
        violations.extend(
            _validate_pair_dict_list(item["citations"], f"{loc}.citations", "source", "quote")
        )
    return violations


def _validate_findings_list(raw_findings: Any, field: str) -> list[dict[str, str]]:
    if not isinstance(raw_findings, list):
        return [{"code": _CODE_SCHEMA, "field": field, "detail": "must be a list"}]
    violations: list[dict[str, str]] = []
    for idx, item in enumerate(raw_findings):
        violations.extend(_validate_finding_item(item, f"{field}[{idx}]"))
    return violations


def _is_valid_human_decision(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    return all(_is_non_empty_str(item.get(key)) for key in ("id", "topic", "question"))


def _validate_human_decisions(raw_decisions: Any) -> list[dict[str, str]]:
    if not isinstance(raw_decisions, list):
        return [{"code": _CODE_SCHEMA, "field": "human_decisions", "detail": "must be a list"}]
    violations: list[dict[str, str]] = []
    if len(raw_decisions) > MAX_HUMAN_DECISIONS:
        detail = f"exceeds max {MAX_HUMAN_DECISIONS} items"
        violations.append({"code": _CODE_DECISION_LIMIT, "field": "human_decisions", "detail": detail})
    for idx, item in enumerate(raw_decisions):
        if not _is_valid_human_decision(item):
            detail = "must be a dict with non-empty id, topic, and question"
            violations.append(
                {"code": _CODE_SCHEMA, "field": f"human_decisions[{idx}]", "detail": detail}
            )
    return violations


def _validate_challenged_ids(report: dict[str, Any]) -> list[dict[str, str]]:
    if "challenged_decision_ids" not in report:
        return []
    raw_ids = report["challenged_decision_ids"]
    if not isinstance(raw_ids, list):
        return [{"code": _CODE_SCHEMA, "field": "challenged_decision_ids", "detail": "must be a list"}]
    violations: list[dict[str, str]] = []
    for idx, item in enumerate(raw_ids):
        if not _is_non_empty_str(item):
            loc = f"challenged_decision_ids[{idx}]"
            violations.append(
                {"code": _CODE_SCHEMA, "field": loc, "detail": "must be a non-empty string"}
            )
    return violations


def _has_blocking_rule_finding(rule_findings: Any) -> bool:
    if not isinstance(rule_findings, list):
        return False
    for item in rule_findings:
        if isinstance(item, dict) and item.get("blocking", True) is True:
            return True
    return False


def _check_verdict_consistency(report: dict[str, Any]) -> list[dict[str, str]]:
    if report.get("verdict") != "PASS":
        return []
    violations: list[dict[str, str]] = []
    if _has_blocking_rule_finding(report.get("rule_findings")):
        detail = "PASS verdict conflicts with blocking rule_findings"
        violations.append({"code": _CODE_VERDICT_INCONSISTENCY, "field": "verdict", "detail": detail})
    decisions = report.get("human_decisions")
    if isinstance(decisions, list) and len(decisions) > 0:
        detail = "PASS verdict conflicts with open human_decisions"
        violations.append({"code": _CODE_VERDICT_INCONSISTENCY, "field": "verdict", "detail": detail})
    return violations


def _extract_valid_citations(raw_citations: Any, prefix: str) -> list[tuple[str, str, str]]:
    if not isinstance(raw_citations, list):
        return []
    extracted: list[tuple[str, str, str]] = []
    for idx, item in enumerate(raw_citations):
        if (
            isinstance(item, dict)
            and _is_non_empty_str(item.get("source"))
            and _is_non_empty_str(item.get("quote"))
        ):
            extracted.append((f"{prefix}[{idx}]", item["source"].strip(), item["quote"]))
    return extracted


def _collect_report_citations(report: dict[str, Any]) -> list[tuple[str, str, str]]:
    collected = _extract_valid_citations(report.get("citations"), "citations")
    for field in ("rule_findings", "ai_findings"):
        raw_findings = report.get(field)
        if not isinstance(raw_findings, list):
            continue
        for idx, item in enumerate(raw_findings):
            if isinstance(item, dict):
                prefix = f"{field}[{idx}].citations"
                collected.extend(_extract_valid_citations(item.get("citations"), prefix))
    return collected


def _extract_dict_str_field(raw_items: Any, key: str) -> set[str]:
    if not isinstance(raw_items, list):
        return set()
    extracted: set[str] = set()
    for item in raw_items:
        if isinstance(item, dict) and _is_non_empty_str(item.get(key)):
            extracted.add(item[key].strip())
    return extracted


def validate_report_schema(report: Any) -> list[dict[str, str]]:
    if not isinstance(report, dict):
        raise ValueError("report must be a dict")
    violations: list[dict[str, str]] = []
    verdict = report.get("verdict")
    if not isinstance(verdict, str) or verdict not in VALID_VERDICTS:
        violations.append({"code": _CODE_SCHEMA, "field": "verdict", "detail": "must be 'PASS' or 'FLAG'"})
    role = report.get("role")
    if not isinstance(role, str) or role not in VALID_ROLES:
        violations.append(
            {"code": _CODE_SCHEMA, "field": "role", "detail": "must be 'co_auditor' or 'overall_auditor'"}
        )
    violations.extend(_validate_findings_list(report.get("rule_findings"), "rule_findings"))
    violations.extend(_validate_findings_list(report.get("ai_findings"), "ai_findings"))
    violations.extend(_validate_pair_dict_list(report.get("unchecked"), "unchecked", "item", "reason"))
    violations.extend(_validate_human_decisions(report.get("human_decisions")))
    violations.extend(_validate_pair_dict_list(report.get("citations"), "citations", "source", "quote"))
    violations.extend(_validate_challenged_ids(report))
    violations.extend(_check_verdict_consistency(report))
    return violations


def verify_citations(report: Any, source_texts: Any) -> list[dict[str, str]]:
    if not isinstance(report, dict):
        raise ValueError("report must be a dict")
    validated_sources = _validate_source_texts(source_texts)
    violations: list[dict[str, str]] = []
    for loc, source, quote in _collect_report_citations(report):
        if source not in validated_sources:
            violations.append(
                {"code": _CODE_CITATION_HALLUCINATION, "field": loc, "detail": f"unknown source: {source}"}
            )
        elif quote not in validated_sources[source]:
            detail = f"quote not found verbatim in source: {source}"
            violations.append({"code": _CODE_CITATION_HALLUCINATION, "field": loc, "detail": detail})
    return violations


def verify_unchecked_disclosure(report: Any, fact_envelope: Any) -> list[dict[str, str]]:
    if not isinstance(report, dict):
        raise ValueError("report must be a dict")
    if not isinstance(fact_envelope, dict):
        raise ValueError("fact_envelope must be a dict")
    normalized = fact_envelope_core.normalize_unchecked_scope(fact_envelope.get("unchecked_scope"))
    expected_items = {entry["item"] for entry in normalized}
    reported_items = _extract_dict_str_field(report.get("unchecked"), "item")
    return [
        {
            "code": _CODE_MISSING_UNCHECKED,
            "field": "unchecked",
            "detail": f"missing unchecked disclosure: {item}",
        }
        for item in sorted(expected_items - reported_items)
    ]


def verify_no_relitigation(report: Any, reconciled_entries: Any) -> list[dict[str, str]]:
    if not isinstance(report, dict):
        raise ValueError("report must be a dict")
    ids = _extract_dict_str_field(report.get("human_decisions"), "id")
    raw_challenged = report.get("challenged_decision_ids")
    if isinstance(raw_challenged, list):
        ids.update(item.strip() for item in raw_challenged if _is_non_empty_str(item))
    result = decision_ledger_core.check_relitigation(reconciled_entries, sorted(ids))
    return [
        {
            "code": _CODE_RELITIGATION,
            "field": "decision_ledger",
            "detail": f"relitigated signed decision: {decision_id}",
        }
        for decision_id in result["relitigated_ids"]
    ]


def verify_auditor_report(
    report: Any, source_texts: Any, fact_envelope: Any, reconciled_entries: Any
) -> dict[str, Any]:
    schema_violations = validate_report_schema(report)
    citation_violations = verify_citations(report, source_texts)
    unchecked_violations = verify_unchecked_disclosure(report, fact_envelope)
    relitigation_violations = verify_no_relitigation(report, reconciled_entries)
    violations = [
        *schema_violations,
        *citation_violations,
        *unchecked_violations,
        *relitigation_violations,
    ]
    return {
        "ok": len(violations) == 0,
        "violations": violations,
        "summary": {
            "total_violations": len(violations),
            "schema_violations": len(schema_violations),
            "citation_hallucinations": len(citation_violations),
            "missing_unchecked": len(unchecked_violations),
            "relitigation_violations": len(relitigation_violations),
        },
    }
