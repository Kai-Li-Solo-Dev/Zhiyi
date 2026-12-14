# Specification: `lang_preset_config` (v0.3.0 Field Readiness — Language Presets & Layered Config)

## Scope
Replace regex/Python-only assumptions in Layer 2 Glue with declarative 6-field Language Presets, 3-layer config precedence (`CLI > ZHIYI_* env > zhiyi.toml > defaults`), a `zhiyi config` CLI command, lifecycle-grouped `--help`, and `local_zone` reasoning/thinking controls—without modifying any sealed Layer 1 core (`zhiyi/core/*.py`) or `.build_manifest.json`.

## Requirements

- **SPEC-LPC-01 (6-Field Declarative Language Presets)**:
  Provide built-in 6-field Language Presets (`python`, `rust`, `typescript`, `go`, `c`) in `zhiyi/lang/presets.py`, each declaring: `extensions` (`list[str]`), `probe` (`list[str]`), `check_cmd` (`list[str]`), `test_cmd` (`list[str]`), `sandbox_env` (`dict[str, str]`), and `test_globs` (`list[str]`). Allow projects to override any preset field or declare brand-new custom languages (e.g., `[lang.zig]`) in `zhiyi.toml` with zero Python code edits. Reject non-list commands or non-string env entries fail-closed (never `shell=True`).

- **SPEC-LPC-02 (3-Layer Config Resolution & `zhiyi config` CLI)**:
  Provide deterministic config resolution in `zhiyi/runner/_config_mgr.py` with precedence `cli > env (ZHIYI_*) > zhiyi.toml > default`, recording the source layer for each resolved key. Support `[models.<role>]` (storing only `api_key_env`, never plaintext keys), `[limits]`, `[plugins.local_zone]` (`base_url`, `use_apply_template`, `reasoning_budget`, `strip_thinking`), and `[lang.<name>]`. Register `config` in `zhiyi/cli/main.py` (`_GLUE_COMMANDS`) supporting `zhiyi config show [--json]` and `zhiyi config set <dotted.key> <value>` (validating schema and `config_sandbox_core.detect_personal_paths` before writing `zhiyi.toml`), and group `zhiyi --help` by lifecycle (`Workspace`, `Pipeline`, `Observe & Bridge`) with `[gate]`/`[tool]` clarity.

- **SPEC-LPC-03 (Preset-Driven Sandboxed Multi-Language `run_build` & `local_zone` Thinking Control)**:
  Extend `zhiyi/runner/_exam_runner.py` so units whose language preset defines `check_cmd` / `test_cmd` (or non-Python units without `cases.json`) execute `check_cmd` and `test_cmd` inside `zhiyi.sandbox.runner.exec_step` with `extra_env=preset["sandbox_env"]` (while keeping Python `cases.json` + AST `complexity_core` 100% intact). If a preset's probe binary is missing, report `unchecked` honestly rather than faking pass. Add optional `reasoning_budget: int | None` and `strip_thinking: bool = True` (stripping `<|thought>...<thought|>` and `<think>...</think>`) to `zhiyi/plugins/local_zone/client.py` and `zhiyi/runner/model_client.py`.

- **SPEC-LPC-04 (Layer 2 Discipline & Verification)**:
  Every Layer 2 file remains `<= 300` total lines, every function `<= 40` non-empty lines, pure Python 3 stdlib only, zero `shell=True`, and all existing Layer 1 cores and `SPEC-L2-04` static guardrails remain 100% passing.

## Non-Goals
- Do NOT modify any file under `zhiyi/core/` or any `.build_manifest.json`.
- Do NOT write custom AST parsers for Rust, TypeScript, Go, or C in Python.
