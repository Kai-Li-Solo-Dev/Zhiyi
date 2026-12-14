# Unit Design: `report_verify_core`

- **Unit**: `report_verify_core` (Layer 1 — System Core, #8 in DAG)
- **Language**: Python 3.11+
- **Allowed Imports (stdlib + Layer-0 Core, zero I/O)**: `typing.Any`, `zhiyi.core.decision_ledger_core.check_relitigation`, `zhiyi.core.fact_envelope_core.normalize_unchecked_scope`, `zhiyi.core.fact_envelope_core.require_non_empty_str`
- **Complexity Budget (strict)**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## 1. Module Constants

| Constant | Value / Definition | Purpose |
| --- | --- | --- |
| `VALID_VERDICTS` | `frozenset({"PASS", "FLAG"})` | Allowed `report["verdict"]` values (SPEC-RPT-01) |
| `VALID_ROLES` | `frozenset({"co_auditor", "overall_auditor"})` | Allowed `report["role"]` values (SPEC-RPT-01) |
| `MAX_HUMAN_DECISIONS` | `3` | Maximum allowed items in `report["human_decisions"]` (SPEC-RPT-03) |
| `_CODE_SCHEMA` | `"schema_error"` | Violation code for structural/type/enum defects (SPEC-RPT-01, 02) |
| `_CODE_DECISION_LIMIT` | `"human_decision_limit"` | Violation code when `len(human_decisions) > 3` (SPEC-RPT-03) |
| `_CODE_VERDICT_INCONSISTENCY` | `"verdict_inconsistency"` | Violation code when `PASS` conflicts with blocking findings or open decisions (SPEC-RPT-04) |
| `_CODE_CITATION_HALLUCINATION` | `"citation_hallucination"` | Violation code for unknown source or non-verbatim quote (SPEC-RPT-05) |
| `_CODE_MISSING_UNCHECKED` | `"missing_unchecked_disclosure"` | Violation code for undisclosed `FactEnvelope` `unchecked_scope` item (SPEC-RPT-06) |
| `_CODE_RELITIGATION` | `"decision_relitigation"` | Violation code for challenging a signed non-`stale` decision (SPEC-RPT-07) |

## 2. Violation & Return Schemas

- **Violation dict** (uniform across all checks):
  ```python
  {"code": str, "field": str, "detail": str}
  ```
- **`verify_auditor_report` return dict**:
  ```python
  {
      "ok": bool,
      "violations": list[dict[str, str]],
      "summary": {
          "total_violations": int,        # len(violations)
          "schema_violations": int,       # len(validate_report_schema(report)) — covers schema_error, human_decision_limit, verdict_inconsistency
          "citation_hallucinations": int, # len(verify_citations(report, source_texts))
          "missing_unchecked": int,       # len(verify_unchecked_disclosure(report, fact_envelope))
          "relitigation_violations": int, # len(verify_no_relitigation(report, reconciled_entries))
      },
  }
  ```
  Each `summary` counter equals the exact length of its corresponding check's returned violation list.

## 3. Exact Function List Lock ("法") — Public API (5 Functions)

| Function | Exact Signature | Spec | Est. CC / Nesting / Lines | Contract Summary |
| --- | --- | --- | --- | --- |
| `validate_report_schema` | `(report: Any) -> list[dict[str, str]]` | SPEC-RPT-01..04 | `6 / 1 / 18` | Raises `ValueError("report must be a dict")` if `report` is not a `dict`. Validates `verdict`, `role`, `rule_findings`, `ai_findings`, `unchecked`, `human_decisions` (incl. max-3 cap), `citations`, optional `challenged_decision_ids`, and `PASS` consistency in that exact order. Returns list of violation dicts. |
| `verify_citations` | `(report: Any, source_texts: Any) -> list[dict[str, str]]` | SPEC-RPT-05 | `5 / 3 / 11` | Raises `ValueError` if `report` is not a `dict` or `source_texts` is invalid. Collects all valid `{source, quote}` citations from `report["citations"]`, `rule_findings[*].citations`, and `ai_findings[*].citations`. Checks `source.strip() in validated_sources` and exact substring `quote in validated_sources[source.strip()]`. Returns `citation_hallucination` violations. |
| `verify_unchecked_disclosure` | `(report: Any, fact_envelope: Any) -> list[dict[str, str]]` | SPEC-RPT-06 | `5 / 1 / 12` | Raises `ValueError` if `report` or `fact_envelope` is not a `dict`, or if `fact_envelope.get("unchecked_scope")` fails `fact_envelope_core.normalize_unchecked_scope`. Computes `expected_items = {entry["item"] for entry in normalized}` and `reported_items = _extract_dict_str_field(report.get("unchecked"), "item")`, then emits one `missing_unchecked_disclosure` violation per item in `sorted(expected_items - reported_items)` order so duplicate `item`s with different `reason`s never produce duplicate violations. |
| `verify_no_relitigation` | `(report: Any, reconciled_entries: Any) -> list[dict[str, str]]` | SPEC-RPT-07 | `6 / 1 / 11` | Raises `ValueError` if `report` is not a `dict` or `reconciled_entries` fails `decision_ledger_core.check_relitigation`. Unions trimmed non-empty IDs from `human_decisions[*].id` and `challenged_decision_ids`, delegates to `check_relitigation(reconciled_entries, sorted(ids))`, and emits sorted `decision_relitigation` violations. |
| `verify_auditor_report` | `(report: Any, source_texts: Any, fact_envelope: Any, reconciled_entries: Any) -> dict[str, Any]` | SPEC-RPT-08 | `1 / 0 / 21` | Synchronous fail-closed aggregator. Calls `validate_report_schema`, `verify_citations`, `verify_unchecked_disclosure`, and `verify_no_relitigation` in order; concatenates their returned lists into `violations`; sets each `summary` counter to the exact length of its corresponding check's returned list (`schema_violations = len(validate_report_schema(report))` covering `schema_error`, `human_decision_limit`, and `verdict_inconsistency`; `citation_hallucinations = len(verify_citations(...))`; `missing_unchecked = len(verify_unchecked_disclosure(...))`; `relitigation_violations = len(verify_no_relitigation(...))`; `total_violations = len(violations)`); returns `{"ok": len(violations) == 0, "violations": violations, "summary": ...}`. |

## 4. Exact Function List Lock ("法") — Internal Helpers (13 Helpers)

Total module functions: **5 public + 13 internal = 18 functions**.

| Helper | Exact Signature | Est. CC / Nesting / Lines | Responsibility |
| --- | --- | --- | --- |
| `_is_non_empty_str` | `(value: Any) -> bool` | `2 / 0 / 2` | Returns `isinstance(value, str) and bool(value.strip())`. |
| `_validate_source_texts` | `(source_texts: Any) -> dict[str, str]` | `5 / 2 / 11` | Validates `source_texts` is a `dict`, trims keys via `fact_envelope_core.require_non_empty_str`, rejects duplicate trimmed keys and non-`str` values, returns normalized `{key: text}`. Raises `ValueError` on invalid input. |
| `_validate_pair_dict_list` | `(raw_items: Any, field: str, key_a: str, key_b: str) -> list[dict[str, str]]` | `6 / 2 / 12` | Shared validator for `citations` (`source`, `quote`) and `unchecked` (`item`, `reason`). Validates `list` of `dict`s where both `key_a` and `key_b` satisfy `_is_non_empty_str`. |
| `_validate_finding_item` | `(item: Any, loc: str) -> list[dict[str, str]]` | `6 / 1 / 12` | Validates a single finding dict: requires non-empty `str` `summary`; if `"blocking"` present, requires `isinstance(..., bool)`; if `"citations"` present, validates via `_validate_pair_dict_list`. |
| `_validate_findings_list` | `(raw_findings: Any, field: str) -> list[dict[str, str]]` | `3 / 1 / 7` | Validates `raw_findings` is a `list` and runs `_validate_finding_item` on each element at `f"{field}[{idx}]"`. |
| `_is_valid_human_decision` | `(item: Any) -> bool` | `3 / 1 / 4` | Returns `True` iff `item` is a `dict` with non-empty `str` values for `"id"`, `"topic"`, and `"question"`. |
| `_validate_human_decisions` | `(raw_decisions: Any) -> list[dict[str, str]]` | `5 / 2 / 10` | Validates `raw_decisions` is a `list`, checks `len(raw_decisions) <= MAX_HUMAN_DECISIONS` (emitting `human_decision_limit`), and validates each element via `_is_valid_human_decision`. |
| `_validate_challenged_ids` | `(report: dict[str, Any]) -> list[dict[str, str]]` | `5 / 2 / 10` | Optional field check: if `"challenged_decision_ids"` is present, validates it is a `list` of non-empty strings. |
| `_has_blocking_rule_finding` | `(rule_findings: Any) -> bool` | `5 / 2 / 6` | Returns `True` iff `rule_findings` is a `list` containing any `dict` where `item.get("blocking", True) is True`. |
| `_check_verdict_consistency` | `(report: dict[str, Any]) -> list[dict[str, str]]` | `5 / 1 / 10` | When `report.get("verdict") == "PASS"`, emits `verdict_inconsistency` if `_has_blocking_rule_finding` is `True` and/or `human_decisions` is a non-empty `list`. |
| `_extract_valid_citations` | `(raw_citations: Any, prefix: str) -> list[tuple[str, str, str]]` | `6 / 2 / 8` | Extracts `(f"{prefix}[{idx}]", item["source"].strip(), item["quote"])` for every well-formed citation dict in `raw_citations` (skipping malformed entries already flagged by schema validation). |
| `_collect_report_citations` | `(report: dict[str, Any]) -> list[tuple[str, str, str]]` | `5 / 3 / 10` | Collects all valid citations from `report.get("citations")`, then `rule_findings[*].citations`, then `ai_findings[*].citations`. |
| `_extract_dict_str_field` | `(raw_items: Any, key: str) -> set[str]` | `5 / 1 / 7` | Extracts `{item[key].strip()}` for every `dict` element in `raw_items` where `_is_non_empty_str(item.get(key))` holds. Used by both `verify_unchecked_disclosure` and `verify_no_relitigation`. |

## 5. Exact Violation Message Contract

To keep black-box test assertions deterministic across implementations:

- `validate_report_schema`:
  - Invalid `verdict`: `{"code": "schema_error", "field": "verdict", "detail": "must be 'PASS' or 'FLAG'"}`
  - Invalid `role`: `{"code": "schema_error", "field": "role", "detail": "must be 'co_auditor' or 'overall_auditor'"}`
  - Non-list container (`rule_findings`, `ai_findings`, `unchecked`, `human_decisions`, `citations`, `challenged_decision_ids`, `<loc>.citations`): `{"code": "schema_error", "field": <field>, "detail": "must be a list"}`
  - Non-dict finding: `{"code": "schema_error", "field": "<field>[<idx>]", "detail": "finding must be a dict"}`
  - Missing/empty finding `summary`: `{"code": "schema_error", "field": "<field>[<idx>].summary", "detail": "must be a non-empty string"}`
  - Non-bool finding `blocking`: `{"code": "schema_error", "field": "<field>[<idx>].blocking", "detail": "must be a bool"}`
  - Non-dict pair item (`unchecked[i]`, `citations[i]`, `<loc>.citations[i]`): `{"code": "schema_error", "field": <loc>, "detail": "must be a dict"}`
  - Invalid pair fields: `{"code": "schema_error", "field": <loc>, "detail": "<key_a> and <key_b> must be non-empty strings"}`
  - Exceeded human decision limit: `{"code": "human_decision_limit", "field": "human_decisions", "detail": "exceeds max 3 items"}`
  - Invalid human decision item: `{"code": "schema_error", "field": "human_decisions[<idx>]", "detail": "must be a dict with non-empty id, topic, and question"}`
  - Invalid challenged ID item: `{"code": "schema_error", "field": "challenged_decision_ids[<idx>]", "detail": "must be a non-empty string"}`
  - `PASS` with blocking `rule_findings`: `{"code": "verdict_inconsistency", "field": "verdict", "detail": "PASS verdict conflicts with blocking rule_findings"}`
  - `PASS` with open `human_decisions`: `{"code": "verdict_inconsistency", "field": "verdict", "detail": "PASS verdict conflicts with open human_decisions"}`
- `verify_citations`:
  - Unknown source: `{"code": "citation_hallucination", "field": <loc>, "detail": "unknown source: <source>"}`
  - Non-verbatim quote: `{"code": "citation_hallucination", "field": <loc>, "detail": "quote not found verbatim in source: <source>"}`
- `verify_unchecked_disclosure`:
  - Missing item: `{"code": "missing_unchecked_disclosure", "field": "unchecked", "detail": "missing unchecked disclosure: <item>"}`
- `verify_no_relitigation`:
  - Relitigated signed ID: `{"code": "decision_relitigation", "field": "decision_ledger", "detail": "relitigated signed decision: <decision_id>"}`

## 6. Edge-Case & Python Pitfall Guardrails

1. **Unhashable values**: `isinstance(verdict, str)` and `isinstance(role, str)` MUST precede `not in VALID_VERDICTS` / `not in VALID_ROLES` so `list`/`dict` values produce `schema_error` instead of `TypeError`.
2. **Exact verbatim quote matching**: `quote` is NOT stripped before `quote in validated_sources[source]` (leading/trailing spaces or exact casing inside a quote are preserved), while `_is_non_empty_str(quote)` still rejects empty or whitespace-only quotes. `source` IS trimmed via `.strip()` on both `source_texts` keys and citation `source` fields.
3. **`bool` vs `int` for `blocking`**: `_validate_finding_item` checks `isinstance(item["blocking"], bool)` (rejecting `1`, `0`, `"true"`). `_has_blocking_rule_finding` uses `item.get("blocking", True) is True` so malformed non-bool `blocking` values do not spuriously trigger `verdict_inconsistency`.
4. **No double-crash on malformed report**: When `report` is a `dict` with malformed fields (e.g., `unchecked: "none"` or `citations: [123]`), `validate_report_schema` records `schema_error` violations while `verify_citations`, `verify_unchecked_disclosure`, and `verify_no_relitigation` safely skip malformed entries without raising `ValueError`/`TypeError`.
5. **Caller contract errors raise `ValueError`**: Non-`dict` `report`, invalid `source_texts`, non-`dict` `fact_envelope`, malformed `fact_envelope["unchecked_scope"]`, and malformed `reconciled_entries` all raise `ValueError` (never `TypeError` or `AttributeError`).
6. **Immutability**: No function mutates `report`, `source_texts`, `fact_envelope`, or `reconciled_entries`.

## 7. Spec Traceability Matrix

| Spec | Covered By |
| --- | --- |
| SPEC-RPT-01 | `validate_report_schema`, `_is_non_empty_str`, `_validate_pair_dict_list`, `_validate_challenged_ids` |
| SPEC-RPT-02 | `_validate_findings_list`, `_validate_finding_item`, `_validate_pair_dict_list` |
| SPEC-RPT-03 | `_validate_human_decisions`, `_is_valid_human_decision`, `MAX_HUMAN_DECISIONS` |
| SPEC-RPT-04 | `_check_verdict_consistency`, `_has_blocking_rule_finding` |
| SPEC-RPT-05 | `verify_citations`, `_validate_source_texts`, `_collect_report_citations`, `_extract_valid_citations` |
| SPEC-RPT-06 | `verify_unchecked_disclosure`, `_extract_dict_str_field`, `fact_envelope_core.normalize_unchecked_scope` |
| SPEC-RPT-07 | `verify_no_relitigation`, `_extract_dict_str_field`, `decision_ledger_core.check_relitigation` |
| SPEC-RPT-08 | `verify_auditor_report` |
