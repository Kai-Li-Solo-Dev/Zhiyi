# Specification: `outside_layer_v2` (v0.3.0 Layer 3 Skills Rewrite & Deterministic Expansion Guard)

## Scope
Rewrite all 6 Layer 3 role files in `skills/` to achieve 100% contract alignment with Layer 1 Core and embed 80/20 anti-expansion discipline, backed by a thin deterministic Expansion Budget & Map-to-Repo check in `zhiyi verify` and `zhiyi status`.

## Requirements

- **SPEC-OL2-01 (Layer 3 Skills Rewrite & Core Contract Alignment)**:
  Rewrite `skills/README.md`, `skills/maintainer/SKILL.md`, `skills/architect/SKILL.md`, `skills/co-auditor/SKILL.md`, `skills/overall-auditor/SKILL.md`, and `skills/code-builder/PROMPT.md` so that:
  1. Every file is concise (`<= 35` total lines) and pragmatic (production engineering tone).
  2. All artifact names and schemas match Layer 1 Core verbatim: `acceptance.json` (never `acceptance.md`), `citations[].quote` (never `locator`), exact CLI commands including `zhiyi config`.
  3. `code-builder/PROMPT.md` defers complexity/line limits to `prompt_fn` (language-agnostic) instead of hardcoding Python-only `CC <= 6, lines <= 25`.
  4. Explicit 80/20 boundary triggers are stated: routine work inside `structure_map.md` runs autonomously through gates; boundary changes (new files/units, public API additions, new external deps, budget raises, overriding decisions) require `zhiyi decide` and map updates.
  5. Receipt-Only Done: `maintainer` must report `zhiyi verify --json` output and `unchecked` blind spots rather than verbal claims of completion; `architect` declares Non-Goals and file scope; `co-auditor` and `overall-auditor` explicitly audit for silent expansion (unregistered files, Glue helper-file sprawl, unapproved deps).

- **SPEC-OL2-02 (Deterministic Expansion Budget & Map-to-Repo Guard)**:
  Add a thin pure-stdlib Glue module `zhiyi/runner/_expansion_guard.py` (`<= 200` lines) reading optional `[budget]` from `zhiyi.toml` (defaults: `max_glue_files = 40`, `max_glue_lines = 6000`, `max_changed_files_warn = 12`) that deterministically checks:
  1. Layer 2 Glue total `.py` file count and total line count against budget (catching helper-file sprawl evasion).
  2. Layer 1 (`zhiyi/core/*.py`) reverse-import check ensuring zero imports from `zhiyi.runner`, `zhiyi.cli`, `zhiyi.sandbox`, `zhiyi.lang`, or `zhiyi.plugins`.
  3. Unit directory registration against `structure_map.md` (when `structure_map.md` exists, report unregistered `units/<name>` directories as warnings/findings).
  Integrate findings as a standard `FactEnvelope` in `zhiyi verify` (honoring `strict` vs `guided` preset) and surface Core-vs-Glue file/line counts in `zhiyi status`.

- **SPEC-OL2-03 (Automated Skill & Expansion Guard Tests)**:
  Add tests in `tests/test_vnext_glue.py` verifying all `skills/` contract invariants (line budget `<= 35`, `acceptance.json`, `quote`, no hardcoded Python-only limits in `PROMPT.md`, 80/20 expansion triggers) and verifying `_expansion_guard.py` catches Glue budget overflow, reverse imports, and unregistered units.

## Non-Goals
- Do NOT modify any file under `zhiyi/core/` or any `.build_manifest.json`.
- Do NOT add heavy NLP or prose-parsing heuristics to check `structure_map.md`; use simple deterministic token/unit-name presence checks.
