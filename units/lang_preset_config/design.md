# Design: `lang_preset_config` (KP2a Architecture)

## 1. Non-Goals & File Scope

### Strict Non-Goals
- **Zero Layer 1 Core Edits**: Do NOT modify any file under `zhiyi/core/*.py` or any `.build_manifest.json`.
- **Zero Custom Non-Python AST Parsers**: Do NOT implement AST parsers for Rust, TypeScript, Go, or C in Python; non-Python units rely on declarative preset `check_cmd` / `test_cmd` inside the sandbox.
- **Zero External Dependencies / Zero Shell Execution**: Pure Python 3 stdlib (+ `zhiyi.*`) only; zero `shell=True`, zero `send.sh`, zero `exec_module` / `spec_from_file_location`, zero hardcoded `zhiyi/core` paths.
- **Single Decisions Ledger Authority**: Do NOT reference `decisions.json` outside `zhiyi/runner/_config_io.py`.

### Planned File Scope & Line-Count Budgets
Every Layer 2 file MUST remain `<= 300` total lines, and every function MUST remain `<= 40` non-empty lines (`SPEC-LPC-04`).

| File | Action | Current Lines | Planned Max Lines | Role |
| --- | --- | ---: | ---: | --- |
| `zhiyi/lang/presets.py` | **Create** | 0 | 145 | 6-field built-in Language Presets, TOML override merge, fail-closed validator, tool prober |
| `zhiyi/lang/__init__.py` | **Modify** | 20 | 35 | Re-export preset constants & functions alongside existing adapters |
| `zhiyi/runner/_config_mgr.py` | **Create** | 0 | 280 | 3-layer config resolver (`cli > env > toml > default`, incl. `[budget]` per `HD-MAP-02`), schema/hygiene validator, pure-stdlib TOML serializer, `run_config_show` / `run_config_set` |
| `zhiyi/cli/main.py` | **Modify** | 201 | 260 | Register `config` in `_GLUE_COMMANDS`, dispatch `config`, group `_format_help` by lifecycle |
| `zhiyi/runner/_exam_runner.py` | **Modify** | 147 | 230 | Preset-driven sandboxed `check_cmd`/`test_cmd` runner with `extra_env`, `unchecked` on missing probe, language-aware default module extension |
| `zhiyi/runner/_pipeline_ext.py` | **Modify** | 204 | 275 | Branch `run_build` cleanly between `_run_python_build` (`cases.json` + AST) and `_run_preset_build` |
| `zhiyi/plugins/local_zone/client.py` | **Modify** | 212 | 255 | Add `reasoning_budget`, `strip_thinking`, and `strip_thinking_blocks` |
| `zhiyi/runner/model_client.py` | **Modify** | 263 | 290 | Resolve `reasoning_budget` / `strip_thinking` from backend / env / config in `_run_local_zone` |
| `tests/test_vnext_glue.py` | **Modify** | 686 | ~840 | Add executable tests covering `ACC-LPC-01` through `ACC-LPC-04` |

Unchanged Layer 2 files: `zhiyi/lang/base.py` (65 lines), `zhiyi/lang/{python,rust,typescript,go,c}.py`, `zhiyi/runner/_config_io.py` (255 lines), `zhiyi/sandbox/runner.py` (202 lines).

---

## 2. Exact Function List Lock

### 2.1 `zhiyi/lang/presets.py` (New, <= 145 lines)

Constants:
- `PRESET_FIELDS: tuple[str, ...] = ("extensions", "probe", "check_cmd", "test_cmd", "sandbox_env", "test_globs")`
- `BUILTIN_LANG_PRESETS: dict[str, dict[str, Any]]` defining all 5 built-in presets:
  - `python`: `extensions=[".py"]`, `probe=["python3"]`, `check_cmd=["python3", "-m", "py_compile", "{target}"]`, `test_cmd=["python3", "-m", "unittest", "discover", "-s", "tests", "-v"]`, `sandbox_env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"}`, `test_globs=["tests/test_*.py", "tests/*_test.py"]`
  - `rust`: `extensions=[".rs"]`, `probe=["rustc", "cargo"]`, `check_cmd=["cargo", "check"]`, `test_cmd=["cargo", "test"]`, `sandbox_env={"CARGO_NET_OFFLINE": "true", "CARGO_TERM_COLOR": "never"}`, `test_globs=["tests/*.rs", "src/**/*.rs"]`
  - `typescript`: `extensions=[".ts", ".tsx"]`, `probe=["node", "npx", "npm"]`, `check_cmd=["npx", "--no-install", "tsc", "--noEmit"]`, `test_cmd=["npm", "test", "--", "--run"]`, `sandbox_env={"CI": "true", "NO_COLOR": "1"}`, `test_globs=["**/*.test.ts", "**/*.spec.ts"]`
  - `go`: `extensions=[".go"]`, `probe=["go"]`, `check_cmd=["go", "vet", "./..."]`, `test_cmd=["go", "test", "./..."]`, `sandbox_env={"CGO_ENABLED": "0", "GOPROXY": "off"}`, `test_globs=["**/*_test.go"]`
  - `c`: `extensions=[".c", ".h"]`, `probe=["cc", "ctest"]`, `check_cmd=["cc", "-fsyntax-only", "{target}"]`, `test_cmd=["ctest", "--output-on-failure"]`, `sandbox_env={"LC_ALL": "C"}`, `test_globs=["tests/test_*.c", "tests/*_test.c"]`

Functions:
1. `_validate_str_list(val: Any, field: str, allow_empty: bool = False) -> list[str]` (<= 10 lines)
   - Fail-closed: rejects non-`list` (including `str`), empty lists when `not allow_empty`, or any item where `type(item) is not str or not item.strip()`. Raises `ValueError`.
2. `_validate_env_dict(val: Any) -> dict[str, str]` (<= 10 lines)
   - Fail-closed: rejects non-`dict` or any entry where `type(k) is not str or not k.strip() or type(v) is not str`. Raises `ValueError`.
3. `validate_lang_preset(name: str, raw: dict[str, Any]) -> dict[str, Any]` (<= 22 lines)
   - Validates `name` is non-empty `str`, `raw` is `dict`, all 6 `PRESET_FIELDS` are present.
   - Validates `extensions` (non-empty `list[str]`, each starting with `"."`), `probe` (`list[str]`, may be empty only if explicitly `[]`, non-empty strings), `check_cmd` (non-empty `list[str]`), `test_cmd` (non-empty `list[str]`), `sandbox_env` (`dict[str, str]`), `test_globs` (`list[str]`).
   - Returns normalized deep copy `{"lang": clean_name, "extensions": ..., "probe": ..., "check_cmd": ..., "test_cmd": ..., "sandbox_env": ..., "test_globs": ...}`. Raises `ValueError` on any violation.
4. `resolve_lang_preset(lang: str, config: dict[str, Any] | None = None) -> dict[str, Any]` (<= 28 lines)
   - Normalizes `lang = lang.strip().lower()` (raises `ValueError` if invalid).
   - Reads `[lang.<name>]` from `config.get("lang")` when `config` is provided (raises `ValueError` if `config["lang"]` or `config["lang"][lang]` is not a `dict`).
   - If `lang` is in `BUILTIN_LANG_PRESETS`, deep-copies base and overlays override fields (`sandbox_env` merges `{**base_env, **override_env}` after validating override `sandbox_env` is a `dict`; all other fields replace).
   - If `lang` is not built-in and not in `config["lang"]`, raises `ValueError(f"unknown language preset: {lang!r}")`.
   - Returns `validate_lang_preset(lang, merged)`.
5. `list_lang_presets(config: dict[str, Any] | None = None) -> list[str]` (<= 10 lines)
   - Returns sorted union of `BUILTIN_LANG_PRESETS.keys()` and string keys in `config.get("lang", {})` (when `dict`).
6. `probe_preset_tools(preset: dict[str, Any]) -> dict[str, Any]` (<= 12 lines)
   - Calls `shutil.which(bin_name)` for each entry in `preset["probe"]`.
   - Returns `{"lang": preset["lang"], "available": len(missing) == 0, "tools": tools_map, "missing": missing}`.

`zhiyi/lang/__init__.py` re-exports `BUILTIN_LANG_PRESETS`, `list_lang_presets`, `probe_preset_tools`, `resolve_lang_preset`, `validate_lang_preset`.

---

### 2.2 `zhiyi/runner/_config_mgr.py` (New, <= 280 lines)

Constants:
- `DEFAULT_CONFIG: dict[str, Any]`:
  - `harness`: `{"preset": "guided", "schema_version": "1.0.0", "default_lang": "python", "target_src_root": "src"}`
  - `gates`: `{"complexity": "warn", "guard": "warn", "drift": "warn", "external_tools": "warn"}`
  - `limits`: `{"max_tokens": 8000, "timeout_s": 30}`
  - `budget` (`HD-MAP-02`, shared with `outside_layer_v2`): `{"max_glue_files": 40, "max_glue_lines": 6000, "max_changed_files_warn": 12}`
  - `plugins`: `{"local_zone": {"enabled": False, "base_url": "http://127.0.0.1:8080", "max_tokens": 8000, "slots": 1, "lifecycle": "on_demand", "use_apply_template": True, "reasoning_budget": None, "strip_thinking": True}, "custom_gates": {"entries": []}}`
  - `models`: `{}`
  - `lang`: `{}`
- `_ENV_BINDINGS: dict[str, tuple[str, str]]` (dotted key -> `(env_var, type_tag)`):
  - `harness.preset` -> `("ZHIYI_PRESET", "str")`
  - `harness.default_lang` -> `("ZHIYI_DEFAULT_LANG", "str")`
  - `harness.target_src_root` -> `("ZHIYI_TARGET_SRC_ROOT", "str")`
  - `limits.max_tokens` -> `("ZHIYI_MAX_TOKENS", "pos_int")`
  - `limits.timeout_s` -> `("ZHIYI_TIMEOUT_S", "pos_int")`
  - `budget.max_glue_files` -> `("ZHIYI_BUDGET_MAX_GLUE_FILES", "pos_int")`
  - `budget.max_glue_lines` -> `("ZHIYI_BUDGET_MAX_GLUE_LINES", "pos_int")`
  - `budget.max_changed_files_warn` -> `("ZHIYI_BUDGET_MAX_CHANGED_FILES_WARN", "pos_int")`
  - `plugins.local_zone.enabled` -> `("ZHIYI_LOCAL_ENABLED", "bool")`
  - `plugins.local_zone.base_url` -> `("ZHIYI_LOCAL_BASE_URL", "str")`
  - `plugins.local_zone.max_tokens` -> `("ZHIYI_LOCAL_MAX_TOKENS", "pos_int")`
  - `plugins.local_zone.slots` -> `("ZHIYI_LOCAL_SLOTS", "pos_int")`
  - `plugins.local_zone.lifecycle` -> `("ZHIYI_LOCAL_LIFECYCLE", "str")`
  - `plugins.local_zone.use_apply_template` -> `("ZHIYI_LOCAL_USE_APPLY_TEMPLATE", "bool")`
  - `plugins.local_zone.reasoning_budget` -> `("ZHIYI_LOCAL_REASONING_BUDGET", "opt_nonneg_int")`
  - `plugins.local_zone.strip_thinking` -> `("ZHIYI_LOCAL_STRIP_THINKING", "bool")`
- `_FORBIDDEN_SECRET_LEAVES: frozenset[str] = frozenset({"api_key", "secret", "password", "token"})`
- `_ENV_NAME_RE: re.Pattern[str] = re.compile(r"^[A-Z][A-Z0-9_]*$")`
- `_ALLOWED_CHOICES: dict[str, frozenset[str]]`:
  - `harness.preset`: `{"strict", "guided"}`
  - `gates.*`: `{"warn", "block", "off"}`
  - `plugins.local_zone.lifecycle`: `{"on_demand", "persistent"}`

Functions:
1. `_set_nested(mapping: dict[str, Any], dotted: str, value: Any, pop_none: bool = False) -> None` (<= 12 lines)
   - Navigates/creates intermediate dicts and sets leaf (or removes leaf when `pop_none and value is None`).
2. `_flatten_leaves(mapping: dict[str, Any], prefix: str = "") -> dict[str, Any]` (<= 12 lines)
   - Produces `{dotted_key: leaf_value}` for source-layer attribution (`sources` map).
3. `_parse_scalar(raw: str, type_tag: str) -> Any` (<= 24 lines)
   - Parses `bool` (`"true"/"1"/"yes"` vs `"false"/"0"/"no"`), `pos_int` (`> 0`), `opt_nonneg_int` (`"none"/"null"/""` -> `None`, else `int >= 0`), `env_name` (matches `_ENV_NAME_RE` `^[A-Z][A-Z0-9_]*$`), `str` (non-empty), `json_list` (JSON `list[str]`), `json_dict` (JSON `dict[str, str]`). Raises `ValueError` on mismatch.
4. `_validate_dotted_key(key: str) -> tuple[list[str], str]` (<= 26 lines)
   - Enforces `^[a-z0-9_]+(\.[a-z0-9_]+)+$`.
   - Rejects any leaf in `_FORBIDDEN_SECRET_LEAVES` (e.g., `models.builder.api_key` fails closed with `"plaintext secret key forbidden; use api_key_env"`).
   - Maps valid dotted keys under `harness.*`, `gates.*`, `limits.*`, `budget.*` (`max_glue_files`, `max_glue_lines`, `max_changed_files_warn` -> `pos_int`), `plugins.local_zone.*`, `models.<role>.<field>` (`api_key_env` -> `env_name`, `timeout` -> `pos_int`, `type`/`name`/`base_url`/`model` -> `str`), and `lang.<name>.<field>` (allowed fields: `PRESET_FIELDS`) to their expected `type_tag`. Raises `ValueError` for unknown keys.
5. `_check_choice(dotted: str, value: Any) -> None` (<= 8 lines)
   - Checks `dotted` (or `gates.*` wildcard) against `_ALLOWED_CHOICES`; raises `ValueError` on invalid choice.
6. `resolve_effective_config(repo_root: str, cli_overrides: dict[str, Any] | None = None, env_map: dict[str, str] | None = None) -> dict[str, Any]` (<= 38 lines)
   - Precedence: `cli > env (ZHIYI_*) > toml > default`.
   - Fail-closed error contract: returns `{"ok": False, "error": <msg>, "config": {}, "sources": {}, "toml_exists": exists}` (never raises uncaught `ValueError`/`TypeError`) on:
     - `zhiyi.toml` parse error from `load_toml_config(repo_root)`,
     - non-`dict` `cli_overrides` (when not `None`),
     - invalid `ZHIYI_*` env var values (unparseable scalar or disallowed choice),
     - invalid choices in TOML, env, or `cli_overrides`.
   - Initializes `effective = copy.deepcopy(DEFAULT_CONFIG)` and `sources` with `"default"` for all default leaves.
   - Merges TOML leaves (validating choices, marking `"toml"`), then `env_map` (default `os.environ`) via `_ENV_BINDINGS` (parsing via `_parse_scalar` + `_check_choice`, marking `"env"`), then `cli_overrides` (validating choices, marking `"cli"`).
   - Returns `{"ok": True, "error": None, "config": effective, "sources": sources, "toml_exists": exists}`.
7. `_format_toml_value(value: Any) -> str` (<= 20 lines)
   - Pure-stdlib TOML value formatter supporting `bool` (`true`/`false`), `int`/`float`, `str` (`json.dumps(value)`), `list` (including `list[dict]` such as `[plugins.custom_gates].entries` rendered as inline tables `[{ k = "v", ... }]`), and `dict` (inline table `{ k = "v", ... }` with sorted keys). Raises `ValueError` on unsupported types.
8. `_dump_toml(data: dict[str, Any], prefix: str = "") -> str` (<= 24 lines)
   - Deterministic pure-stdlib TOML serializer emitting scalar & list keys (including `list[dict]` via `_format_toml_value`) first, then sorted `[section]` / `[section.subsection]` tables (keeping `sandbox_env` as a sub-table `[lang.<name>.sandbox_env]`), omitting `None` values.
9. `run_config_show(repo_root: str, cli_overrides: dict[str, Any] | None = None) -> dict[str, Any]` (<= 14 lines)
   - Calls `resolve_effective_config(repo_root, cli_overrides=cli_overrides)`.
   - Returns `make_result("config", EXIT_OK, "Resolved effective configuration", {"config": ..., "sources": ..., "toml_exists": ...})` (or `EXIT_SYSTEM_ERROR` when `not res["ok"]`).
10. `run_config_set(repo_root: str, key: str | None, raw_value: str | None) -> dict[str, Any]` (<= 36 lines)
    - Validates `key` and `raw_value` present (else `EXIT_USAGE_ERROR`).
    - Validates key via `_validate_dotted_key`, parses typed value via `_parse_scalar`, validates `_check_choice` (on `ValueError`, returns `EXIT_USAGE_ERROR`).
    - Loads existing `zhiyi.toml` via `load_toml_config(repo_root)`, applies update into a copy (`pop_none=True`).
    - Runs `config_sandbox_core.detect_personal_paths(updated)` — if any finding, returns `make_result("config", EXIT_GATE_BLOCK, "blocked personal path in config", {"findings": findings})` without writing.
    - Serializes via `_dump_toml(updated)`, verifies round-trip via `tomllib.loads` when available, writes `<repo_root>/zhiyi.toml`, logs via `safe_log_event`, and returns `make_result("config", EXIT_OK, f"Updated {key}", {"key": key, "value": parsed, "config_path": cfg_path})`.

---

### 2.3 `zhiyi/cli/main.py` (Modify, 201 -> <= 260 lines)

1. `_GLUE_COMMANDS`: append `config` command spec:
   - `name`: `"config"`, `mcp_exposed`: `False`, `flags`: `[]`
   - `positional`:
     - `action` (`required=True`, `choices=["show", "set"]`)
     - `key` (`required=False`, `choices=None`)
     - `value` (`required=False`, `choices=None`)
2. `_HELP_GROUPS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]`:
   - `("Workspace", (("setup", "tool"), ("init", "tool"), ("config", "tool"), ("doctor", "tool")))`
   - `("Pipeline", (("check-prep", "gate"), ("design", "gate"), ("audit", "gate"), ("build", "gate"), ("verify", "gate"), ("decide", "tool")))`
   - `("Observe & Bridge", (("status", "tool"), ("board", "tool"), ("mcp", "tool")))`
3. `_format_help(registry: dict[str, dict[str, Any]], command: str | None = None) -> str` (<= 26 lines)
   - Single-command help unchanged.
   - Top-level help renders `Usage: zhiyi <command> [options] [--json]` followed by the three lifecycle groups (`Workspace`, `Pipeline`, `Observe & Bridge`) with `[gate]` / `[tool]` tags on each command, plus any remaining registered commands under `Other`.
4. `dispatch_command(command: str, args: dict[str, Any], repo_root: str) -> dict[str, Any]` (<= 22 lines)
   - Routes `command == "config"` to `zhiyi.runner._config_mgr.run_config_show` (when `action == "show"`) or `run_config_set` (when `action == "set"`).

---

### 2.4 `zhiyi/runner/_exam_runner.py` & `zhiyi/runner/_pipeline_ext.py`

In `zhiyi/runner/_exam_runner.py` (147 -> <= 230 lines):
1. `resolve_unit_lang(repo_root: str, unit: str, cfg: dict[str, Any], rel_mod: str | None = None) -> str` (<= 24 lines)
   - Non-circular priority order:
     1. `units/<unit>/lang.txt` (if present and non-empty),
     2. `rel_mod` file extension match against `list_lang_presets(cfg)` (only when `rel_mod` is provided),
     3. `cfg.get("harness", {}).get("default_lang", "python")`, falling back cleanly to `"python"`.
2. `resolve_unit_module_path(repo_root: str, unit: str) -> tuple[str, str, str | None]` (existing, <= 36 lines)
   - Preserves `module_path.txt` override and `target_src_root` traversal guard.
   - When `module_path.txt` is absent, resolves `unit_lang = resolve_unit_lang(root, clean_unit, cfg)` (no `rel_mod`, zero circularity) and calls `resolve_lang_preset(unit_lang, cfg)` to obtain default extension `preset["extensions"][0]` (defaults to `".py"` for Python).
   - If `resolve_lang_preset` raises `ValueError` (unknown/invalid language), fails closed by returning `("", "", str(exc))`.
3. `_render_preset_argv(cmd: list[str], target_rel: str) -> list[str]` (<= 6 lines)
   - Substitutes exact `"{target}"` tokens with `target_rel` in a fresh `list[str]` (never shell expansion).
4. `run_preset_build_checks(repo_root: str, preset: dict[str, Any], target_rel: str, timeout_s: float = 60.0) -> dict[str, Any]` (<= 34 lines)
   - Calls `probe_preset_tools(preset)`. If `not probe["available"]`, returns `{"status": "unchecked", "ok": False, "unchecked": [{"item": f"lang_probe:{preset['lang']}", "reason": f"missing_tools: {', '.join(probe['missing'])}"}], "check": None, "test": None, "failures": []}`.
   - Runs `check_cmd` via `exec_step(argv=..., cwd=real_root, timeout_s=timeout_s, extra_env=preset["sandbox_env"])`.
   - **Short-circuit on `check_cmd` failure**: if `check_cmd` raises `(SandboxError, ValueError, OSError)` or returns `ok=False`, records the failure in `failures` and returns immediately with `test=None`, `ok=False`, `status="failed"` without running `test_cmd`.
   - Only when `check_cmd` passes (`ok=True`), runs `test_cmd` via `exec_step(..., extra_env=preset["sandbox_env"])`, recording any error or non-zero return into `failures`.
   - Returns `{"status": "passed" | "failed", "ok": bool, "unchecked": [], "check": check_step, "test": test_step, "failures": failures}`.

In `zhiyi/runner/_pipeline_ext.py` (204 -> <= 275 lines):
1. `_run_python_build(root: str, unit: str, rel_mod: str, mod_path: str, unit_dir: str, cases_path: str) -> dict[str, Any]` (<= 28 lines)
   - Extracted existing Python `cases.json` + AST `complexity_core.analyze_code("python", src)` + `run_sandboxed_exam` flow and `.build_manifest.json` sealing (100% backward-compatible).
2. `_run_preset_build(root: str, unit: str, lang: str, rel_mod: str, mod_path: str, unit_dir: str, cfg: dict[str, Any]) -> dict[str, Any]` (<= 34 lines)
   - Verifies `os.path.isfile(mod_path)` first (fail-closed `EXIT_USAGE_ERROR` `"missing target module for '<unit>'"`, preventing empty `shipped_sha256`).
   - Resolves preset via `resolve_lang_preset(lang, cfg)` (on `ValueError`, returns `EXIT_USAGE_ERROR`).
   - Calls `run_preset_build_checks(root, preset, rel_mod)`.
   - If `res["status"] == "unchecked"`: returns `make_result("build", EXIT_GATE_BLOCK, f"build unchecked for '{unit}' ({lang})", {"unit": unit, "lang": lang, "status": "unchecked", "unchecked": res["unchecked"]})` without writing `.build_manifest.json`.
   - If `not res["ok"]`: returns `make_result("build", EXIT_GATE_BLOCK, f"preset build failed for '{unit}' ({lang})", {"unit": unit, "lang": lang, "failures": res["failures"], "check": res["check"], "test": res["test"]})`.
   - On pass: seals `.build_manifest.json` via `_build_manifest_dict(unit, rel_mod, mod_path, unit_dir, {"functions": []}, 1, 1)` (adding `"lang": lang`), logs event, returns `EXIT_OK`.
3. `run_build(repo_root: str, unit: str, dry_run: bool = False) -> dict[str, Any]` (<= 28 lines)
   - Keeps `role_access_core.validate_dispatch_boundary`, `resolve_unit_module_path`, and `dry_run` intact.
   - Calls `resolve_effective_config(root)` (if `not cfg_res["ok"]`, returns `EXIT_SYSTEM_ERROR`) and resolves `lang = resolve_unit_lang(root, unit, cfg_res["config"], rel_mod=rel_mod)`.
   - If `lang == "python"` and `os.path.isfile(cases_path)`: delegates to `_run_python_build(...)`.
   - Otherwise delegates to `_run_preset_build(...)`.

---

### 2.5 `zhiyi/plugins/local_zone/client.py` & `zhiyi/runner/model_client.py`

In `zhiyi/plugins/local_zone/client.py` (212 -> <= 255 lines):
1. `_THINK_BLOCK_RE: re.Pattern[str] = re.compile(r"(?:<\|thought>.*?<thought\|>|<think>.*?</think>)", re.DOTALL)`
2. `strip_thinking_blocks(text: str) -> str` (<= 6 lines)
   - Removes all `<|thought>...<thought|>` and `<think>...</think>` spans and strips surrounding whitespace.
3. `_build_completion_payload(..., reasoning_budget: int | None = None) -> dict[str, Any]` (<= 24 lines)
   - When `reasoning_budget is not None`: validates `type(reasoning_budget) is int and reasoning_budget >= 0` (else raises `ValueError("reasoning_budget must be a non-negative int")`) and sets `payload["reasoning_budget"] = reasoning_budget`.
4. `_dispatch_completion(..., reasoning_budget: int | None = None, strip_thinking: bool = True) -> dict[str, Any]` (<= 24 lines)
   - Forwards `reasoning_budget` to `_build_completion_payload`.
   - When `post["ok"]`, applies `strip_thinking_blocks` if `strip_thinking` is `True`, else returns raw `content`.
5. `complete_guarded(..., reasoning_budget: int | None = None, strip_thinking: bool = True) -> dict[str, Any]` (<= 26 lines)
   - Validates `type(strip_thinking) is bool` (else raises `ValueError`), forwards `reasoning_budget` and `strip_thinking` to `_dispatch_completion`.

In `zhiyi/runner/model_client.py` (263 -> <= 290 lines):
1. `_resolve_local_zone_thinking(backend: dict[str, Any]) -> tuple[int | None, bool]` (<= 18 lines)
   - Calls `res = resolve_effective_config(backend.get("cwd") or os.getcwd())`.
   - Checks `if not res["ok"]: raise ValueError(res["error"] or "invalid config")` so `_run_local_zone`'s `except (ValueError, TypeError)` converts config/env errors cleanly into `ModelDispatchError`.
   - Resolves `reasoning_budget` and `strip_thinking` with precedence: explicit `backend` dict keys > `res["config"]["plugins"]["local_zone"]` (which already applies `ZHIYI_LOCAL_REASONING_BUDGET` / `ZHIYI_LOCAL_STRIP_THINKING` > `zhiyi.toml` > defaults `None` / `True`).
2. `_run_local_zone(backend: dict[str, Any], prompt: str) -> tuple[bool, str]` (<= 28 lines)
   - Calls `_resolve_local_zone_thinking(backend)` inside the existing `try ... except (ValueError, TypeError)` block and passes `reasoning_budget` and `strip_thinking` to `lz_client.complete_guarded(...)`.

---

## 3. Test Plan (`tests/test_vnext_glue.py`)

Add four focused test methods to `TestZhiyiVNextGlue`:
1. **`test_acc_lpc_01_lang_presets_and_custom_toml`** (`ACC-LPC-01`):
   - Verify `BUILTIN_LANG_PRESETS` contains `python`, `rust`, `typescript`, `go`, `c`, each with all 6 required fields and valid types (including `probe=["cc", "ctest"]` for `c` and `probe=["node", "npx", "npm"]` for `typescript`).
   - Verify `[lang.zig]` declared in `zhiyi.toml` resolves via `resolve_lang_preset("zig", cfg)` with zero Python code edits.
   - Verify partial override on `[lang.rust]` merges `sandbox_env` and replaces `test_cmd`.
   - Verify fail-closed `ValueError` on string `check_cmd` (`"cargo check"`) and non-string `sandbox_env` values.
2. **`test_acc_lpc_02_layered_config_and_cli`** (`ACC-LPC-02`):
   - Verify `zhiyi config show --json` reports `config` (including `[budget]` defaults `40`/`6000`/`12`) and `sources` across all 4 layers (`cli > env (ZHIYI_*) > toml > default`, including `ZHIYI_BUDGET_MAX_GLUE_FILES`), and fails closed on invalid `ZHIYI_*` env values or non-dict `cli_overrides`.
   - Verify `zhiyi config set harness.preset strict` and `zhiyi config set budget.max_glue_files 50` persist cleanly to `zhiyi.toml` (readable by `tomllib`) while preserving existing list-of-dict `[plugins.custom_gates].entries`.
   - Verify `zhiyi config set` fails closed (`exit_code == 1`) on personal paths (`/Users/alice/x`, `/home/bob/y`) without modifying `zhiyi.toml`.
   - Verify `zhiyi config set models.builder.api_key sk-secret` and invalid env var identifier `models.builder.api_key_env bad-name` fail closed (`exit_code == 2`), while `models.builder.api_key_env OPENAI_API_KEY` succeeds.
   - Verify `zhiyi --help` groups commands under `Workspace`, `Pipeline`, and `Observe & Bridge` with `[gate]` / `[tool]` markers.
3. **`test_acc_lpc_03_preset_sandbox_build_and_local_zone_thinking`** (`ACC-LPC-03`):
   - Live `bwrap` test with a custom preset (`[lang.custom_py]`) setting `sandbox_env = {"ZHIYI_TEST_ENV": "preset_ok"}` and verifying `check_cmd` & `test_cmd` see `ZHIYI_TEST_ENV=preset_ok` inside `bwrap` and seal `.build_manifest.json`.
   - Short-circuit test: when `check_cmd` fails, `test_cmd` is NOT executed (`test is None`) and build blocks cleanly.
   - Missing probe binary test (`probe = ["zhiyi_nonexistent_bin_xyz"]`) verifies `run_build` returns `exit_code == 1`, `status == "unchecked"`, and does NOT write `.build_manifest.json`.
   - Local HTTPServer test for `local_zone`: verifies `reasoning_budget` is sent in `/completion` JSON payload (from `ZHIYI_LOCAL_REASONING_BUDGET` env and explicit backend arg), invalid `ZHIYI_LOCAL_REASONING_BUDGET` raises `ModelDispatchError`, and `<|thought>...<thought|>` and `<think>...</think>` blocks are stripped when `strip_thinking=True` and retained when `strip_thinking=False`.
4. **`ACC-LPC-04` Verification**:
   - Run `python3 -m unittest discover -s tests -v` confirming all Layer 1 sealed cores, manifest hashes, `test_glue_discipline_stdlib_and_line_limits`, and `test_layer2_static_guardrails` remain 100% green.
