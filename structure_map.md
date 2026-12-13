# Zhiyi Structure Map

## 0. Usage & Needs (CLI v2 Replacement — Prototype-Distilled Checklist)
Every item below is a concrete user/AI need distilled from the CLI v2 prototype. `zhiyi gate map` (before coding) and `zhiyi gate diff` (before PR) verify that nothing is silently dropped, left as a dry-run stub, or bolted on instead of replacing the old surface:

- **Need 1 (Real `zhiyi setup`)**: Actually creates/updates `zhiyi.toml` (auto-creating parent dirs if missing, or targeting `--config <path>`), configures all core roles (`architect`, `auditor`, `builder`) + optional Overall Auditor (`gate` on/off) in one command via `zhiyi.models`, sets `lang` if passed, and runs `doctor` checks. Never a text-only stub.
- **Need 2 (Real `zhiyi run <unit>`)**: Actually executes pending pipeline gears (`check-prep` -> `architect` -> `check-design` -> `audit` -> `build-unit` -> `build`) in order, streams live progress to `stderr`, stops fail-closed on any `BLOCK` or `[HUMAN_DECISION]` (preserving the failing gear's exact `Next:`), and honors `--stop-after <gear>`. Only skips execution when `--dry-run` is explicitly passed.
- **Need 3 (`--help` subtraction + human-default `status`)**: `zhiyi --help` shows the concise grouped v2 surface (~12–14 main commands with `[zero-LLM / LLM]` tags; 6 single gears behind `zhiyi --gears`, legacy primitives hidden from default `--help`). `zhiyi status [path]` defaults to concise human-readable summary (`--json` emits the full 3-layer machine payload).
- **Need 4 (Real fail-closed `zhiyi verify`)**: Already shipped in PR #141 — runs deterministic zero-LLM checks (`scope check`, `check-repo`, `audit-product`), fails closed on any non-zero step, `[PLAN]` on `--dry-run`, single-line JSON summary via `cli_verify_core`.
- **Need 5 (Single Command Registry replacing 1,336-line `cli/server.py`, #124)**: Follow-up PR after Needs 1–3 land — split `cli/server.py` into `cli/commands/*.py` + one registry feeding both CLI and MCP.
- **Need 6 (Actionable `product-review` diagnostics, `review_diag_core`)**: Replace the single generic error in `zhiyi/guard/guard.py::review()` with a concise Where / Why / How / Next diagnostic showing: (1) exact acceptance file path read (`acceptance.json` vs fallback `產品驗收.json`), (2) per-field mismatch (`method` mixed EN/ZH, `unit`, `reason`, `changed_files` missing/extra/unsorted), and (3) a minimal JSON patch for only the failing fields, using unescaped git paths (`-c core.quotepath=false`).

- **Need 7 (Clean Layering, Lazy Config, Zero Personal Paths, Import Hygiene — #126)**: Low-level layers (`guard`, `metrics`, `sandbox`, `config`) must never import high-level layers (`pipeline`, `cli`) — move pure prep/structure-map checks into `zhiyi/prep_checks.py` and `zhiyi/structure_map_parser.py` and enforce fail-closed `ready_check` on declared units via `zhiyi/cli/review_entry.py` invoked with `python -P`; remove module-level config/env reads and machine-specific personal paths from `zhiyi/pipeline/gemma12b_zone.py`, `zhiyi/scout/scout.py`, and `zhiyi/sandbox/box.py`; clean `noqa: E402` import-order workarounds across `zhiyi/`; enforce all invariants in `tests/test_layering.py` (CI) via pure `layer_check_core`.

## 0b. Platform Stability Baseline (Cross-Platform Sandbox Contract)
Every supported platform and sandbox backend must align to this 3-layer baseline before being marked ready:

- **Layer A — Day-1 Usability Floor (Mandatory on ALL platforms: Linux, macOS, Windows, containers)**:
  - `setup` -> `doctor` -> `init-product` -> `init-unit` -> `check-prep` -> `status` -> `verify` must run with zero crashes or raw tracebacks.
  - `doctor`, runtime execution, and `pytest` must share a single sandbox probe source (`zhiyi/sandbox/backend.py`). Hosts without a working sandbox must fail closed with clear remediation and zero false test failures (#128).
- **Layer B — Sandbox Isolation Contract (Mandatory 6-Point Live Escape Suite for every Tier-1 backend)**:
  1. **Network deny**: outbound socket connections fail inside the sandbox.
  2. **Write lock**: writes succeed only inside the work folder and isolated temp dir; writes outside (including repo and `$HOME`) fail.
  3. **Home & secret isolation**: host `$HOME` secrets and `KEY|TOKEN|SECRET|PASSWORD|AUTH|CREDENTIAL|SSH_|GPG_|COOKIE|PRIVATE|BEARER|NETRC` env vars are hidden.
  4. **Shell-free structured execution primitive**: `exec_step(argv, folder, env_extra, timeout)` executes structured `argv` directly without mandatory POSIX `bash -c` wrapping (preserving `execute_bash` as a thin compatibility wrapper).
  5. **Process & resource hygiene**: full process group reaped in `finally` on both normal exit and timeout; file-size and output caps enforced; non-UTF-8 output handled with `errors="replace"`.
  6. **Fail-closed & capability transparency**: probe failure raises `SandboxUnavailableError` (never falls back to unsandboxed execution); OS-level capability differences (e.g. `pid_isolation`, `memory_limit`) are explicitly surfaced in `SandboxStatus.capabilities`.
- **Layer C — Platform Tier Matrix & CI Gates**:
  - **Tier 1 (Full support — Layer A + Layer B)**: Linux (`bwrap`), macOS native (`seatbelt` via `/usr/bin/sandbox-exec`, verified on `macos-latest` CI), Windows via WSL2.
  - **Tier 2 (Explicit degraded / transitional — Layer A + Fail-Closed)**: native Windows (`windows-latest` CI, until AppContainer / WSL2 bridge passes Layer B) and no-`bwrap` / userns-restricted Linux containers.

## 1. Reference Structure
- **Scope Guard reference**: GitHub `CODEOWNERS` + Git `pathspec` boundary enforcement (rule source outside editable working tree, POSIX globs where `*` stays within one segment and `**` crosses `/`, rename/copy expansion via `git diff --name-status -z -M -C`).
- **CLI v2 reference**: `zhiyienv/cli.py` + `core_reconcile.py` (`~/products/zunenv/cli.py`) — 3-layer separation:
  1. Pure argv & contract layer (`parse_argv`, `compute_exit_code`, unified text/`--json` renderer, zero I/O).
  2. Single command definition source (one constant table driving help and dispatch; no triplicated metadata).
  3. Thin I/O shell (`main()` + focused command handlers owning file I/O, subprocesses, and live progress).

## 2. Current Structure
- **Scope & Guard**: `zhiyi/guard/scope.py` + `scope_core` + `guard_proof_core` are already built and verified (PR #48, #131).
- **CLI v2 gaps against `## 0. Usage & Needs`**:
  1. `zhiyi/cli/commands_v2.py::run_setup_command` is still a preview stub: prints instructions instead of creating/updating `zhiyi.toml` via `zhiyi.models` and running `doctor`.
  2. `zhiyi/cli/commands_v2.py::run_gear_plan_command` is still plan-only: prints gear steps instead of executing pending gears in order with live `stderr` streaming and fail-closed stopping.
  3. `zhiyi/cli/main.py` still lists 28+ commands in default `--help` (appended v2 on top of legacy instead of subtracting), and `zhiyi status` still dumps raw JSON by default unless `--summary` is passed.
  4. `zhiyi/cli/server.py` (1,336 lines) still duplicates command definitions across `main.py`, `server.py::TOOLS`, and `mcp_en.py` (tracked as Need 5 / `#124` follow-up PR).

## 3. Target Structure
- **Existing pure cores (already built via KP1–KP4, zero I/O)**:
  - `scope_core`, `architect_guards`, `product_audit_core`, `guard_proof_core`, `ts_typecheck_program` (units 1–5)
  - `cli_contract_core` (unit 6): `parse_cli_argv`, `normalize_result`, `render_result` (text / `--json`, exit codes `0/1/2/3`)
  - `cli_status_core` (unit 7): `reconcile_unit_stages`, `parse_run_log_lines`, `compute_next_command`, `plan_gear_run`
  - `cli_verify_core` (unit 8): `is_audit_pass`, `summarize_subcmd_output`
- **Thin I/O shells owning every Need in `## 0. Usage & Needs`**:
  - **Need 1 (`zhiyi setup`) -> `zhiyi/cli/commands_v2.py::run_setup_command` + `zhiyi/models.py` + `zhiyi/doctor.py`**:
    - Accepts `--preset <name> [--gate on|off] [--lang en|zh-TW] [--config <path>] [--model M] [--url U] [--dry-run] [--json]`.
    - Creates parent dir and `zhiyi.toml` from `zhiyi.toml.example` (or minimal template) if missing; writes core slots (`architect`, `auditor`, `builder`) and optional `gate` slot via `zhiyi.models.apply_preset`; applies `zhiyi.config.set_lang` if `--lang` passed; runs `zhiyi.doctor.run_doctor` and renders summary via `cli_contract_core.render_result`.
  - **Need 2 (`zhiyi run <unit>`) -> `zhiyi/cli/commands_v2.py::run_gear_plan_command`**:
    - Calls `cli_status_core.plan_gear_run(unit_rel, stages, stop_after)`.
    - With `--dry-run`: prints `[PLAN]` without executing.
    - Default (real execution): runs each step with `action == "run"` sequentially via `[sys.executable, "-m", "zhiyi.cli.main", step["command"], str(unit_dir)]`, streaming subprocess output live to `sys.stderr`; stops immediately (fail-closed, `exit 1`) on first non-zero exit or `[HUMAN_DECISION]`, preserving the failing gear's `Next:` command (or falling back to `cli_status_core.compute_next_command`).
  - **Need 3 (`--help` subtraction + human-default `status`) -> `zhiyi/cli/main.py` + `zhiyi/cli/commands_v2.py::run_status_summary` + `zhiyi/status_io.py`**:
    - `zhiyi --help` renders the concise 4-group v2 surface (~12 commands tagged `[zero-LLM]` / `[LLM]` / `[mixed]`), hiding the 6 single gears under `zhiyi --gears` and legacy primitives under `zhiyi --all` (keeping all existing commands callable for backward compatibility).
    - `zhiyi status [path]` defaults to concise human-readable summary via `commands_v2.run_status_summary`; `zhiyi status [path] --json` emits the full 3-layer machine payload used by `zhiyi board` and CI.
  - **Need 4 (`zhiyi verify`) -> `zhiyi/cli/commands_v2.py::run_verify_command`** (shipped in PR #141, verified against `zhiyimail` and `Zunft`).
  - **Need 5 (Single Command Registry, `#124`) -> Follow-up PR**: `zhiyi/cli/registry.py` + `zhiyi/cli/commands/*.py` replacing `zhiyi/cli/server.py` (1,336 -> ~80 lines MCP adapter).
  - **Need 6 (Actionable `product-review` -> `zhiyi/guard/guard.py::review()`)**: Delegates acceptance-report validation and error formatting to `review_diag_core.diagnose_review(...)`, passing unescaped staged paths (`-c core.quotepath=false`).
  - **Need 7 (Layering & Hygiene, `#126`) -> `zhiyi/guard/layer_check_core.py` + `zhiyi/prep_checks.py` + `zhiyi/structure_map_parser.py` + `tests/test_layering.py`**: `guard.py::review()` calls `zhiyi.prep_checks` (zero `pipeline` imports) and fails closed if a declared unit is reviewed without `ready_check`; `zhiyi/cli/review_entry.py` wires `kp_build.check_ready_to_build` and `server.py` runs it via `python -P`; `gemma12b_zone.py`, `scout.py`, and `box.py` resolve config/env lazily without personal fallback paths; `tests/test_layering.py` scans `zhiyi/` via `layer_check_core` (import layering, personal paths, module-level config/env reads) and asserts zero `noqa: E402` regressions.
  - **Scope shell**: `zhiyi/guard/scope.py` continues to own `<git-dir>/zhiyi-scope.json` and `git diff` I/O delegating matching to `scope_core`.
- **Seam dry-run (CLI v2)**:
  - `zhiyi setup --preset claude-cli --gate on --config /tmp/test_zhiyi.toml --json` -> creates `/tmp/test_zhiyi.toml` with `[models.architect]`, `[models.auditor]`, `[models.builder]`, `[models.gate]`, runs `doctor`, returns `exit 0` JSON with `"passed": true`.
  - `zhiyi run units/cli_verify_core --stop-after audit` -> `plan_gear_run` sees all 6 stages `pass`, skips execution, returns `[PASS] run units/cli_verify_core` with `Next: zhiyi verify .`.
  - `zhiyi status .` -> prints concise 10-line summary (`exit 0`); `zhiyi status . --json` -> prints valid 3-layer JSON (`exit 0`).

## 4. Units
1. scope_core (lang: python | deps: none): Pure POSIX path glob matching, allow/forbid boundary evaluation, git name-status -z parsing, alert extraction, and violation message formatting
2. architect_guards (lang: python | deps: none): Pure preflight, truncation, usage-detail, and case-file validation helpers for `architect_direct.py`
3. product_audit_core (lang: python | deps: none): Pure cross-unit contract drift, classification end-to-end flow, E2E coverage/isolation audit, and audit summary formatting for `zhiyi/pipeline/product_audit.py`
4. guard_proof_core (lang: python | deps: none): Pure single-source-of-proof manifest hash verification, test/meta exemption, touched-file classification, and remote-sync detection for `zhiyi/guard/guard.py`
5. ts_typecheck_program (lang: python | deps: none): Pure TypeScript typecheck program generator supporting exact cases, throw cases, and union-aware property checks (性質) for `exam.py`
6. cli_contract_core (lang: python | deps: none): Pure CLI argv parsing and unified CommandResult normalization and text/JSON rendering for `zhiyi/cli/`
7. cli_status_core (lang: python | deps: none): Pure manifest-backed unit stage reconciliation, read-only run-log parsing, runnable Next-command calculation, and ordered fail-closed gear planning for `zhiyi/cli/` and `zhiyi/status_io.py`
8. cli_verify_core (lang: python | deps: none): Pure KP2b audit PASS verdict detection and subcommand JSON/text single-line summary extraction for `zhiyi/status_io.py` and `zhiyi/cli/commands_v2.py`
9. cli_v2_format_core (lang: python | deps: none): Pure CommandResult builders, gear stream signal extraction (`Next:` / `[HUMAN_DECISION]`), and dry-run `[PLAN]` formatting for `zhiyi/cli/commands_v2.py`
10. review_diag_core (lang: python | deps: none): Pure actionable acceptance-report validation and Where/Why/How/Patch formatter for `zhiyi/guard/guard.py::review()`
11. sandbox_policy_core (lang: python | deps: none): Pure cross-platform sandbox backend selection, secret env filtering, SBPL quoting and Seatbelt profile generation, Linux bwrap argv assembly, toolchain root filtering, and capability-aware doctor status classification for `zhiyi/sandbox/backend.py` and `zhiyi/doctor.py`
12. layer_check_core (lang: python | deps: none): Pure AST import-layer boundary checker, personal/machine-specific path scanner, module-level config-read detector, and CI violation summary formatter for `zhiyi/guard/layer_check_core.py` and `tests/test_layering.py`
