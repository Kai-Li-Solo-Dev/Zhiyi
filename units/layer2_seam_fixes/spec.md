# Layer 2 Seam Fixes & Guardrails Specification

## Goal
Eliminate the 3 Layer-2 Glue seam bugs discovered during real-machine testing and lock Layer-2 single-I/O-authority guardrails in automated tests.

## Requirements
- **SPEC-L2-01 (Single Decision Ledger I/O Authority)**:
  - `zhiyi/runner/_config_io.py` MUST be the sole I/O authority for reading and writing `decisions.json`.
  - Standardize repo-level decision ledger path on `.zhiyi/decisions.json` (while `load_unit_decisions` checks `units/<unit>/decisions.json`, `.zhiyi/decisions.json`, and legacy `<repo>/decisions.json` in priority order, always reconciling via `decision_ledger_core.reconcile_ledger` and failing closed on corrupted JSON).
  - Add `save_repo_decision(repo_root, entry)` in `_config_io.py` (fail-closed if existing ledger is corrupted/non-list).
  - `zhiyi/runner/_pipeline_ext.py` MUST delegate all decision reads/writes to `_config_io` (`load_unit_decisions`, `save_repo_decision`) and NEVER directly open `decisions.json`.
- **SPEC-L2-02 (Sandboxed `run_build` & Configurable `target_src_root`)**:
  - `FACTORY_TOML_TEMPLATE` and `zhiyi.toml` `[harness]` MUST support `target_src_root` (default `"src"` when omitted, configurable e.g. `"zhiyi/core"` for self-hosting).
  - `zhiyi/runner/_pipeline_ext.py` MUST NEVER execute untrusted unit code via in-process `importlib` / `exec_module` and MUST NEVER hardcode `"zhiyi/core"`.
  - `run_build` MUST resolve the unit module path from `zhiyi.toml` (`[harness].target_src_root`, with optional `units/<unit>/module_path.txt` override), run `cases.json` inside `zhiyi.sandbox.runner.exec_step` (`bwrap`/Seatbelt) using a pure-stdlib Python runner invocation, check `complexity_core`, and write the canonical `.build_manifest.json` schema.
- **SPEC-L2-03 (`local_zone` Native `/apply-template` Before `/tokenize`)**:
  - `zhiyi/plugins/local_zone/client.py` MUST add `apply_template(base_url, messages, timeout_s=10.0)` calling `POST /apply-template` on `llama-server` to render chat/instruct prompts using the model's native GGUF Jinja template (returning `{"ok", "prompt", "timed_out", "error"}`).
  - `complete_guarded` MUST accept optional `messages: list[dict[str, str]] | None = None` (or `use_apply_template: bool = False`): when `messages` is provided, call `apply_template` FIRST, fail closed if template rendering fails, then run `/tokenize` -> `reset_slot` -> `gate_core.evaluate_pre_flight` -> `/completion` on the rendered prompt (preserving all 3 compute invariants).
  - `model_client._run_local_zone` MUST support passing `messages` (defaulting to `[{"role": "user", "content": prompt}]` when `backend.get("use_apply_template", True)` is True, and raw `prompt` when `False`).
- **SPEC-L2-04 (Permanent Layer-2 Static Guardrails & Full-Chain E2E Test)**:
  - `tests/test_vnext_glue.py` MUST enforce static Layer-2 discipline:
    1. No `exec_module` / `spec_from_file_location` anywhere in `zhiyi/runner/` or `zhiyi/cli/`.
    2. No direct `decisions.json` file I/O outside `zhiyi/runner/_config_io.py`.
    3. No hardcoded `"zhiyi/core"` inside `zhiyi/runner/` or `zhiyi/cli/`.
    4. All Glue files `<= 300` lines, all functions `<= 40` non-empty lines, pure Python 3 stdlib.
  - Add a full continuous CLI chain E2E test (`init -> setup -> doctor -> check-prep -> decide -> check-prep -> design -> audit -> build [sandboxed via bwrap] -> verify -> status -> board`) using a non-`zhiyi/core` `target_src_root` (`src`) AND a local HTTPServer test for `/apply-template` -> `/tokenize` -> `reset_slot` -> `/completion`.
