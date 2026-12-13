# Harness Map

> **English** | [繁體中文](harness-map.zh-TW.md)

One line per file in the `zhiyi/` package: what it does, who uses it, and its status. Product code is disposable;
**this harness is not**, so this map is meant to be read.

"Used by" comes from a static scan of imports and script names. The package refactor ([#15](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/15))
is done: `tools/` and `zhiyi_entry.py` are gone, the command is `zhiyi` (`zhiyi.cli.main:main`, also `python -m zhiyi`),
and identifiers are English. The **Was** column gives the old name, for reading older docs, issues and git history.
Some modules still import others under their old names (`from zhiyi import config as zhiyi_config`), so each move
stayed a pure move.

**Status**
- **core**: on the main KP1→KP4 path
- **generated**: built by Zhiyi's own pipeline; rebuild from its spec, do not hand-edit
- **support**: CLI, config, board, reports
- **experimental**: research tools not on the main path; some are marked 臨時 (temporary) in the code

Removed in the refactor: `寫_architect_dsh.py`, `寫_deepseek.py`, `重放.py`/`.json`, `dsh_*.patch.yml` (5),
`工人設定.json`, `工人_mcp.json`; the Inkling, Flint, Bolt and Haiku presets; the dsh and `連做.sh` runners; six old
`實驗/` sandbox environments.

## How a unit flows through the files

```
zhiyi (cli/main.py) ─► cli/server.py ─┬─ check-prep   ─► pipeline/keypoints.py ─► kp_prep.py                    (KP1)
                                      ├─ architect    ─► pipeline/architect_direct.py                           (Architect)
                                      ├─ check-design ─► pipeline/keypoints.py ─► kp_design.py / kp_precheck.py (KP2a)
                                      ├─ audit        ─► pipeline/audit_kp.py ─► kp_audit_pack.py               (KP2b)
                                      ├─ build-unit   ─► pipeline/send.sh ─► builder_direct.py ─► exam.py
                                      │                                      ─► sandbox/agent_entry.py ─► sandbox/box.py  (KP3)
                                      └─ build        ─► kp_build.py, assemble_py.py, guard/guard.py            (KP4)
```

## `zhiyi/cli/` — command line

| File | Was | What it does | Used by | Status |
|---|---|---|---|---|
| `cli/main.py` | `tools/cli/bin/zhiyi` | Command-line entry; `zhiyi/__main__.py` makes `python -m zhiyi` work | console script | support |
| `cli/server.py` | `tools/cli/server.py` | Registry of every command (`TOOLS`) and their implementations; also an MCP server (`python -m zhiyi.cli.server`) | `cli/main.py` | core |
| `cli/fact_report.py` | `tools/cli/fact_report.py` | Factual report for one Builder run (`zhiyi report`) | `cli/server.py` | support |

Tests live in `tests/` (Chinese-named ones renamed: `test_考` → `test_exam`, `test_關鍵點` → `test_keypoints`,
`test_函式清單` → `test_function_list`, `test_已有的函式` → `test_passed_functions`, `test_看設計` → `test_design_mirror`).

## `zhiyi/pipeline/` — the four keypoints and the roles

| File | Was | What it does | Used by | Status |
|---|---|---|---|---|
| `keypoints.py` | `關鍵點.py` | Thin facade over the four keypoint modules | `cli/server.py`, `send.sh`, `audit_kp.py`, `guard/guard.py` | core |
| `kp_prep.py` | `kp_prep.py` | KP1: reads mode, structure map, spec, acceptance; checks readiness | `keypoints.py`, `kp_*`, `status_io.py` | core |
| `kp_design.py` | `kp_design.py` | KP2a: parses `design.md`, complexity thresholds, compiles prompts | `keypoints.py`, `kp_build.py`, `kp_precheck.py` | core |
| `kp_precheck.py` | `kp_precheck.py` | Prompt checks, design release, and the KP2a empty-shell precheck: writes one `ZHIYI_STUB` stub per function and runs it through `exam.check`; rules in `precheck_core` | `keypoints.py`, `kp_build.py`, `doctor.py` | core (rebuilt in #30) |
| `precheck_core.py` | new (#30) | Language-free precheck rules: case-file problems, runner results vs the stub marker | `kp_precheck.py` | generated |
| `go_case_program.py` | `exam._go_program` | Go exam program: one `recover` per case; imports follow Go's naming rules | `exam.py` | generated |
| `c_case_program.py` | `exam.c_case` / `c_program` | C exam program: `judge1_stub_reached()`, the two real case shapes, `#error` for any other | `exam.py` | generated |
| `ts_typecheck_program.py` | new (#30) | TypeScript file for `tsc --noEmit`: one literal call per case, typed expected values | `exam.py` | generated |
| `python_param_types.py` | new (#30) | Parameters annotated with a type JSON cannot carry, read with `ast` | `kp_precheck.py` | generated |
| `kp_build.py` | `kp_build.py` | KP3/KP4: post-build complexity reconciliation, rebuild detection, failure attribution | `keypoints.py` | core |
| `case_contract_check.py` | `case_contract_check.py` | Checks test cases against the spec (dict keys, exception format) | `kp_precheck.py` | core |
| `architect_direct.py` | `寫_architect_direct.py` | Architect: packs context, two direct model calls, writes `design.md` and cases | `cli/server.py` | core |
| `arch_structured.py` | `arch_structured.py` | Architect output schemas and `design.md` rendering | `architect_direct.py` | core |
| `design_patcher.py` | `design_patcher.py` | Merges partial design updates (`architect --only`) | `architect_direct.py` | core |
| `audit_kp.py` | `audit_kp.py` | KP2b: cold, read-only cross-document audit | `cli/server.py` | core |
| `kp_audit_pack.py` | `kp_audit_pack.py` | Builds audit prompts, parses PASS/FLAG verdicts | `audit_kp.py` | core |
| `gemma12b_zone.py` | `gemma12b_zone.py` | Starts the local Gemma 4 12B Auditor on demand and stops it when idle | `audit_kp.py` | core |
| `send.sh` | `送.sh` | Sends one function card to the Builder, runs tests, records the run | `cli/server.py` | core (Phase 4: → `send.py`) |
| `builder_direct.py` | `寫_code_direct.py` | Builder: one direct model call per function, then `exam.py` | `send.sh` | core |
| `direct_code_pack.py` | `direct_code_pack.py` | Builds Builder messages, strips code fences, picks upstream signatures | `builder_direct.py`, `kp_design.py` | core |
| `exam.py` | `考.py` | Runs a function against its test cases inside the sandbox | `send.sh`, `builder_direct.py`, `kp_*`, `cli/server.py` | core |
| `function_list.py` | `函式清單.py` | Locks a unit's function list; blocks renames, additions and removals and prints the Law | `send.sh`, `kp_*`, `cli/server.py` | core |
| `passed_functions.py` | `已有的函式.py` | Supplies already-passed functions so a new one can call them | `send.sh`, `exam.py`, `kp_*`, `cli/server.py` | core |
| `design_mirror.py` | `看設計.py` | "Mirror" printed to the Architect after `design.md` is written | `cli/server.py` | core |
| `assemble_py.py` | `assemble_py.py` | Assembles passed functions into the final module | `cli/server.py` | core |

## `zhiyi/` top level — config, status, setup

| File | Was | What it does | Used by | Status |
|---|---|---|---|---|
| `config.py` | `zhiyi_config.py` | Loads `zhiyi.toml` and `ZHIYI_*` environment variables | many | support |
| `paths.py` | `zhiyi_paths.py` | Resolves English/Chinese project file names (English first) | many | support |
| `command_backend.py` | `command_backend.py` | Runs `mode = "command"` subscription CLIs in an empty temp dir | `audit_kp.py`, `architect_direct.py`, `builder_direct.py`, `doctor.py` | core |
| `cost_log.py` | `cost_log.py` | Token/cost ledger (`usage.jsonl`) and `zhiyi cost` | `cli/server.py`, `audit_kp.py`, `*_direct.py` | support |
| `data_dir.py` | `外面.py` | Returns the data directory outside the harness | many | core |
| `harness_status.py` | `harness_status.py` | Pure logic: unit stages, error ownership, focus unit | `status_io.py` | support |
| `status_io.py` | `status_io.py` | Reads product and unit files and feeds `harness_status.py` | `cli/server.py`, `board/server.py`, `doctor.py` | support |
| `doctor.py` | `zhiyi_doctor.py` | `zhiyi doctor` | `cli/server.py` | support |
| `models.py` | (new) | `zhiyi models`: show each role's model, switch `[models.*]` with a preset | `cli/server.py` | support |
| `init_product.py` | `zhiyi_init.py` | `zhiyi init-product` / `init-unit` | `cli/server.py` | support |
| `rules.py` | `zhiyi_rules.py` | `zhiyi rules`: the `[guard]` layers in `zhiyi.toml` | `cli/server.py` | support |

## `zhiyi/board/`

| File | Was | What it does | Used by | Status |
|---|---|---|---|---|
| `board/server.py`, `board/board.html` | `board_server.py`, `board.html` | Zhiyi Board web server and UI | `cli/server.py` | support |

## `zhiyi/guard/` — product guard and scope

| File | Was | What it does | Used by | Status |
|---|---|---|---|---|
| `guard/guard.py` | `tools/product_guard/guard.py` | Git guard: tracks accepted changes by commit and staged tree; `product-review` and `product-status` | `cli/server.py`, `status_io.py`, `init_product.py` | core |
| `guard/gitconfig` | `tools/product_guard/gitconfig` | Example config-based hook for Git 2.54+ | — | support |
| `guard/scope.py` | new (#48) | Thin I/O shell for `zhiyi scope`: the per-worktree change boundary (allow/forbid) for existing codebases | `cli/server.py`, `status_io.py`, `scout/gate.py` | support |
| `guard/scope_core.py` | new (#48) | Pure scope logic: glob matching, allow/forbid, diff parsing, messages | `guard/scope.py`, `guard/guard.py` | generated |

## `zhiyi/sandbox/` and `zhiyi/metrics/` — sandbox and measurement

| File | Was | What it does | Used by | Status |
|---|---|---|---|---|
| `sandbox/agent_entry.py` | `core/入口.py` | Sandboxed `execute_bash` for running code (no network, no home dir) | `exam.py` | core *(marked 臨時)* |
| `sandbox/box.py` | `core/箱子.py` | Builds the working "box" where code actually runs | `agent_entry.py` | core *(marked 臨時)* |
| `sandbox/box_inner.py` | `core/箱子_inner.py` | The half that runs inside the box: loads code, runs inputs | `box.py` | core *(marked 臨時)* |
| `metrics/complexity.py` | `core/簡單分數.py` | Measures complexity (ruff C901), nesting, length | `kp_*`, `cli/server.py`, `cli/fact_report.py` | core |
| `metrics/strip_comments.py` | `core/拿掉註解.py` | Strips `#` comments without touching anything else | `complexity.py`, `plan_check.py` | core |
| `metrics/plan_check.py`, `metrics/method_library/` | `plan_check.py`, `方法庫/` | Checks whether a function follows a known "plan" pattern | `cli/fact_report.py`, `sandbox/agent_entry.py` | experimental |
| `metrics/question_trace.py` | `core/問句落點.py` | Counts the local model's self-questions per prompt word | `cli/fact_report.py` | experimental |

## `zhiyi/scout/` — Scout, Compressor, Gate

| File | Was | What it does | Used by | Status |
|---|---|---|---|---|
| `scout/scout.py` | `tools/scout_bench/scout.py` | `zhiyi scout`: local helper that finds code pointers for a question | `cli/server.py` | support |
| `scout/compressor.py` | `compressor.py` | `zhiyi compress`: ≤3 KB handoff card from AST hotspots | `cli/server.py` | support |
| `scout/gate.py` | `gate.py` | `zhiyi gate`: filters large failure logs, first-pass diff review | `cli/server.py` | support |
| `scout/prompt.py`, `cases.py`, `run_bench.py`, `gate_bench.py` | same names | Scout/Gate prompts and blind benchmarks | `scout.py`, `gate.py` | experimental |

## Known loose ends

- `sandbox/box.run_full()` and `box_inner.py` are not called by the current pipeline (`agent_entry.py` only borrows
  `SECRET` and `hide_args` from `box.py`). Candidate for removal once confirmed.
- The default llama-server path still uses the author's build folder name (`~/llama-build/inkling-2card/...`) in
  `send.sh`, `gemma12b_zone.py` and `scout.py`; override with `ZHIYI_LLAMA_BIN` or `zhiyi.toml`. To become a plain
  config value.
- `send.sh` keeps the optional GPU booking table (`ZHIYI_SCHEDULE_FILE`, the author's own); skipped when the file does
  not exist.
- `data_dir.py` still reads an existing `tools/judge1/core/外面.json` from before the refactor.
- The `experimental` modules are kept for now; whether they stay is still open.
