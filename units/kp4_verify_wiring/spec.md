# Specification: `kp4_verify_wiring` (v0.2.x — KP4 Review/Acceptance Wiring & Multi-Language Complexity Gate)

## Scope
Wire existing sealed Layer 1 cores (`link_review_core`, `kp_exam_attrib_core`, `complexity_core`) into Layer 2 `zhiyi verify` and `zhiyi build` (`_run_preset_build`), so KP4 deterministically checks `.build_manifest.json` hash/path drift + `structure_map.md` unit registration (`review`), runs `acceptance.json` `executable` cases inside the Tier-1 sandbox while blocking `paper`-only PR proofs (`acceptance`), and enforces `complexity_core` on all built-in preset language builds (`python`, `rust`, `typescript`, `go`, `c`) while explicitly marking unsupported custom languages as `unchecked`.

## Requirements

- **SPEC-KP4W-01 (`review` Gate — Manifest & Structure Map Reconciliation)**:
  Provide `zhiyi/runner/_verify_wiring.py` with `run_review_gate(repo_root, config)` that scans units under `units/` containing a `spec.md`, reconciles each unit's `.build_manifest.json` (`shipped_sha256`, `spec_sha256`, `design_sha256`, `cases_sha256`, `shipped_path`, duplicate unit-dir source) via `link_review_core.reconcile_manifest`, verifies that each unit is registered in `structure_map.md` (emitting `missing_doc_map_entry` if absent), and returns a normalized `FactEnvelope` via `link_review_core.build_link_review_envelope`. Wire into `pipeline.py::run_verify` for `only in (None, "review")`.

- **SPEC-KP4W-02 (`acceptance` Gate — Sandboxed Executable Acceptance)**:
  Provide `run_acceptance_gate(repo_root, config, sandbox)` in `zhiyi/runner/_verify_wiring.py` that discovers all `units/*/acceptance.json` files, executes each `kind == "executable"` case via `zhiyi.sandbox.runner.exec_step` (argv-tokenized without `shell=True`, fail-closed if sandbox unavailable), grades outcomes via `kp_exam_attrib_core.evaluate_kp4_acceptance` (blocking `paper`-only acceptance contracts from passing as PR proof), and returns a normalized `FactEnvelope` with rule findings for any failed or non-PR-eligible acceptance contract. Wire into `pipeline.py::run_verify` for `only in (None, "acceptance")`.

- **SPEC-KP4W-03 (Multi-Language `complexity_core` Parity in `_run_preset_build`)**:
  Update `zhiyi/runner/_pipeline_ext.py::_run_preset_build` so when `lang in complexity_core.DEFAULT_LIMITS` (`python`, `rust`, `typescript`, `go`, `c`), it reads the target source file, calls `complexity_core.analyze_code(lang, src)`, blocks `zhiyi build` (exit code `1`, matching `_run_python_build` KP3 parity) if `not cx["passed"]`, and records real `max_cc`, `max_nesting`, and `max_non_empty_lines` into `.build_manifest.json`. For custom `[lang.<name>]` presets not in `DEFAULT_LIMITS`, record an explicit `unchecked` entry (`{"item": f"complexity:{lang}", "reason": "no_complexity_provider"}`) in the build result and manifest so blind spots are never disguised as Clean.

- **SPEC-KP4W-04 (Layer 2 Discipline & Guardrails)**:
  All modified/new Layer 2 files remain `<= 300` total lines, every function `<= 40` non-empty lines, pure Python 3 stdlib only, zero `shell=True`, and all existing tests + `SPEC-L2-04` static guardrails remain 100% passing.

## Non-Goals
- Do NOT modify any file under `zhiyi/core/` (the `role_access_core` `gate_diff` whitelist change is owned exclusively by `units/role_access_core/`).
- Do NOT execute `acceptance.json` commands via `shell=True` or outside `sandbox/runner.py`.
