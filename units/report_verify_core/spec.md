# Unit Spec: `report_verify_core`

- **Unit**: `report_verify_core` (Layer 1 — System Core, #8 in DAG)
- **Language**: Python 3.11+ (stdlib only, zero I/O, zero network, zero subprocess)
- **Dependencies**: `fact_envelope_core`, `decision_ledger_core`
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal
Enforce `#102` structured Auditor report validation and synchronous, fail-closed anti-hallucination and anti-relitigation verification on every `co_auditor` and `overall_auditor` output before `pipeline.py` accepts or forwards the report.

## Numbered Requirements

- **SPEC-RPT-01 (Required Top-Level Schema & Role/Verdict Enums)**:
  - `report` MUST be a `dict`; non-`dict` `report` MUST raise `ValueError`.
  - Required top-level keys:
    - `verdict`: exact string `"PASS"` or `"FLAG"`.
    - `role`: exact string `"co_auditor"` or `"overall_auditor"`.
    - `rule_findings`: `list` of finding dicts.
    - `ai_findings`: `list` of finding dicts.
    - `unchecked`: `list` of `{"item": non-empty str, "reason": non-empty str}` dicts.
    - `human_decisions`: `list` of `{"id": non-empty str, "topic": non-empty str, "question": non-empty str}` dicts.
    - `citations`: `list` of `{"source": non-empty str, "quote": non-empty str}` dicts.
  - Optional top-level key:
    - `challenged_decision_ids`: if present, MUST be a `list` of non-empty strings.
  - Any missing required field, wrong type, unhashable value, or invalid enum value produces a `schema_error` violation dict `{"code": "schema_error", "field": <path>, "detail": <msg>}` without raising `TypeError`.

- **SPEC-RPT-02 (Finding & Embedded Citation Structure)**:
  - Each item in `rule_findings` and `ai_findings` MUST be a `dict` with a non-empty `summary` string.
  - Optional `blocking` field on a finding, if present, MUST be a strict `bool` (rejecting non-bools).
  - Optional `citations` field on a finding, if present, MUST be a `list` of valid `{"source": non-empty str, "quote": non-empty str}` dicts.

- **SPEC-RPT-03 (Human Decision Cap — Max 3)**:
  - `human_decisions` MUST contain at most `3` items (`MAX_HUMAN_DECISIONS = 3`).
  - If `len(human_decisions) > 3`, emit a violation with `code: "human_decision_limit"`, `field: "human_decisions"`, `detail: "exceeds max 3 items"`.
  - Each item in `human_decisions` is still validated for required non-empty strings `id`, `topic`, and `question`.

- **SPEC-RPT-04 (Verdict Consistency Check)**:
  - A `rule_findings` item is blocking when it is a `dict` whose `"blocking"` field is omitted (defaults to `True`) or explicitly `True` (`blocking is True`). A `rule_finding` with `"blocking": False` is non-blocking.
  - If `verdict == "PASS"` and at least one blocking `rule_finding` exists, emit `{"code": "verdict_inconsistency", "field": "verdict", "detail": "PASS verdict conflicts with blocking rule_findings"}`.
  - If `verdict == "PASS"` and `human_decisions` is a non-empty list, emit `{"code": "verdict_inconsistency", "field": "verdict", "detail": "PASS verdict conflicts with open human_decisions"}`.
  - `verdict == "FLAG"` is valid regardless of whether `rule_findings`, `ai_findings`, `unchecked`, or `human_decisions` are empty or populated.

- **SPEC-RPT-05 (Verbatim Anti-Hallucination Citation Check)**:
  - `source_texts` MUST be a `dict` mapping unique trimmed non-empty string source names to `str` contents; invalid `source_texts` (non-`dict`, empty/non-string key, duplicate trimmed keys, non-string value) MUST raise `ValueError`.
  - Collect all well-formed citations from top-level `report["citations"]` followed by finding-level `citations` in `rule_findings` and `ai_findings` (preserving index paths: `"citations[i]"`, `"rule_findings[i].citations[j]"`, `"ai_findings[i].citations[j]"`).
  - Match `source.strip()` against `source_texts` keys, and verify `quote` (unstripped, exact case and whitespace) is an exact substring of `source_texts[source.strip()]`.
  - Unknown source emits `{"code": "citation_hallucination", "field": <loc>, "detail": "unknown source: <source>"}`.
  - Quote not found verbatim emits `{"code": "citation_hallucination", "field": <loc>, "detail": "quote not found verbatim in source: <source>"}`.

- **SPEC-RPT-06 (Honest `unchecked` Blind-Spot Disclosure)**:
  - `fact_envelope` MUST be a `dict` containing a valid `unchecked_scope` list normalized via `fact_envelope_core.normalize_unchecked_scope`; non-`dict` `fact_envelope` or invalid `unchecked_scope` MUST raise `ValueError`.
  - Supports both single envelopes (`fact_envelope_core.normalize_envelope`) and merged envelopes (`fact_envelope_core.merge_envelopes`).
  - Every unique `item` present in `fact_envelope["unchecked_scope"]` (`expected_items = {entry["item"] for entry in normalized}`) MUST appear as a trimmed `item` in `report["unchecked"]`.
  - Emit one violation per missing item in `sorted(expected_items - reported_items)` order (deduplicating repeated `item`s with different `reason`s): `{"code": "missing_unchecked_disclosure", "field": "unchecked", "detail": "missing unchecked disclosure: <item>"}`.
  - Additional `unchecked` items reported by the Auditor beyond `fact_envelope["unchecked_scope"]` are allowed.

- **SPEC-RPT-07 (Anti-Relitigation Guard via `decision_ledger_core`)**:
  - Extract all valid trimmed non-empty decision IDs from `report["challenged_decision_ids"]` (if present) and `report["human_decisions"][i]["id"]`, deduplicated and sorted.
  - Delegate directly to `decision_ledger_core.check_relitigation(reconciled_entries, challenged_ids)` (invalid `reconciled_entries` raises `ValueError`).
  - For each `decision_id` in `result["relitigated_ids"]` (sorted), emit `{"code": "decision_relitigation", "field": "decision_ledger", "detail": "relitigated signed decision: <decision_id>"}`.
  - Challenging decisions whose `effective_status` is `"open"`, `"stale"`, `"archived"`, or unknown (new IDs) is NOT a violation.

- **SPEC-RPT-08 (Synchronous Aggregate Verification Entry Point)**:
  - `verify_auditor_report(report, source_texts, fact_envelope, reconciled_entries)` runs schema validation, citation verification, `unchecked` disclosure verification, and anti-relitigation verification in deterministic order and returns:
    ```json
    {
      "ok": true,
      "violations": [],
      "summary": {
        "total_violations": 0,
        "schema_violations": 0,
        "citation_hallucinations": 0,
        "missing_unchecked": 0,
        "relitigation_violations": 0
      }
    }
    ```
  - Each `summary` counter equals the exact length of its corresponding check's returned list:
    - `schema_violations = len(validate_report_schema(report))` (covering `schema_error`, `human_decision_limit`, and `verdict_inconsistency`)
    - `citation_hallucinations = len(verify_citations(report, source_texts))`
    - `missing_unchecked = len(verify_unchecked_disclosure(report, fact_envelope))`
    - `relitigation_violations = len(verify_no_relitigation(report, reconciled_entries))`
    - `total_violations = len(violations)`
  - `ok` is `True` if and only if `violations` is empty (fail-closed).
  - None of the functions may mutate caller-supplied `report`, `source_texts`, `fact_envelope`, or `reconciled_entries`.

## Boundaries & Non-Goals
- Pure Python stdlib + Layer-0 `fact_envelope_core` and `decision_ledger_core`; zero file, network, or subprocess I/O.
- Does NOT parse raw Markdown or natural-language prose into report dicts, does NOT write `.zhiyi/events.jsonl`, and does NOT perform fuzzy or semantic citation matching.
