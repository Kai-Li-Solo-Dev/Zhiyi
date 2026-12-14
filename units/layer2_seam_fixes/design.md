# Layer 2 Seam Fixes & Guardrails — Architecture & Design (KP2a)

## 1. Scope & Hard Constraints
- **Pure Python 3 stdlib only** across all modified and new files under `zhiyi/` and `tests/`.
- **Size budgets**: every Layer-2 Glue file (`zhiyi/{sandbox,lang,bridges,runner,cli,plugins}/**/*.py`) MUST stay `<= 300` total lines (target `<= 260` lines) and every function MUST stay `<= 40` non-empty lines.
- **Zero Layer-1 Core changes**: all fixes live strictly in Layer-2 Glue (`zhiyi/runner/`, `zhiyi/plugins/local_zone/`) and `tests/test_vnext_glue.py`.
- **Fail-closed semantics**: corrupted JSON, path/symlink traversal, invalid unit names, sandbox failure/timeout, invalid `messages` or empty `prompt`, or `/apply-template` HTTP/schema errors MUST fail closed and never fall back silently.

---

## 2. File-by-File Plan & Line Budgets

| File | Action | Target Lines | Spec Coverage |
| :--- | :--- | :---: | :--- |
| `zhiyi/runner/_config_io.py` | Modify | `<= 260` (max 300) | SPEC-L2-01, SPEC-L2-02 |
| `zhiyi/runner/_exam_runner.py` | **New** | `~125` | SPEC-L2-02 |
| `zhiyi/runner/_pipeline_ext.py` | Modify | `~185` | SPEC-L2-01, SPEC-L2-02 |
| `zhiyi/plugins/local_zone/_http.py` | **New** | `~50` | SPEC-L2-03 |
| `zhiyi/plugins/local_zone/client.py` | Modify | `<= 260` (max 300) | SPEC-L2-03 |
| `zhiyi/plugins/local_zone/__init__.py` | Modify | `~28` | SPEC-L2-03 |
| `zhiyi/runner/model_client.py` | Modify | `<= 260` (max 300) | SPEC-L2-03 |
| `tests/test_vnext_glue.py` | Modify | test file | SPEC-L2-04 |

---

## 3. Detailed File & Function Specifications

### 3.1 `zhiyi/runner/_config_io.py` (SPEC-L2-01 & SPEC-L2-02)
Sole I/O authority for `decisions.json` across the entire codebase.

1. **`FACTORY_TOML_TEMPLATE`**:
   Add `target_src_root = "src"` inside `[harness]`:
   ```toml
   [harness]
   preset = "guided"
   schema_version = "1.0.0"
   default_lang = "python"
   target_src_root = "src"
   ```
2. **`repo_decisions_path(repo_root: str) -> str`** (new, ~3 lines):
   Returns `os.path.join(os.path.abspath(repo_root), ".zhiyi", "decisions.json")`.
3. **`load_unit_decisions(repo_root: str, unit: str) -> tuple[list[dict[str, Any]], str | None]`** (update):
   Check candidates in exact priority order:
   1. `<repo_root>/units/<unit>/decisions.json` (when `unit` is a non-empty string)
   2. `<repo_root>/.zhiyi/decisions.json` (canonical repo ledger via `repo_decisions_path(repo_root)`)
   3. `<repo_root>/decisions.json` (legacy fallback)
   On the first existing file:
   - Fail closed (return `([], err)`) if JSON is corrupted, unreadable, or non-list (accepting either a bare JSON `list` or `{"decisions": [...]}`).
   - Always reconcile via `_reconcile_if_needed(entries)` (which calls `decision_ledger_core.reconcile_ledger` whenever entries lack `effective_status`), returning `([], f"invalid decisions.json: {exc}")` on `(TypeError, ValueError)`.
4. **`save_repo_decision(repo_root: str, entry: dict[str, Any]) -> tuple[str, str | None]`** (new, ~20 lines):
   - `path = repo_decisions_path(repo_root)`.
   - Call `raw, exists, err = read_json_optional(path)`.
   - If `err is not None`: return `(path, err)` (fail closed; do NOT overwrite corrupted ledger).
   - If `exists and not isinstance(raw, list)`: return `(path, f"corrupted decisions ledger (expected list): {path}")`.
   - Normalize via `normalized = decision_ledger_core.normalize_decision_entry(entry)` (catching `(TypeError, ValueError)` -> return `(path, f"invalid decision entry: {exc}")`).
   - Upsert by `id`:
     `updated = [e for e in (raw or []) if not (isinstance(e, dict) and e.get("id") == normalized["id"])] + [normalized]`
   - Ensure `.zhiyi/` directory exists and write `json.dump(updated, fh, indent=2)` (catching `OSError` -> return `(path, str(exc))`).
   - Return `(path, None)`.
5. **Line budget**: Compact verbose multi-line dict/call formatting in `_wrap_custom_gate_output` / `run_custom_gates` if needed so `_config_io.py` remains `<= 260` lines (strictly `<= 300`), with every function `<= 40` non-empty lines.

---

### 3.2 `zhiyi/runner/_exam_runner.py` (NEW — SPEC-L2-02)
Pure-stdlib sandboxed `cases.json` exam runner and module path resolver.
**Critical guardrail compliance**: This module lives in `zhiyi/runner/`, so it MUST NOT contain the identifiers/substrings `exec_module`, `spec_from_file_location`, `zhiyi/core`, or `decisions.json` anywhere (not even inside the inline child script).

1. **`_SANDBOX_EXAM_SCRIPT: str`** (module constant, ~28 lines):
   Executed inside the sandboxed child `python3` process with `sys.argv[1] = mod_path` and `sys.argv[2] = cases_path`:
   - Imports only stdlib: `contextlib`, `io`, `json`, `os`, `runpy`, `sys`.
   - Inserts `os.getcwd()` at `sys.path[0]` so repo-local imports work inside the sandbox.
   - Loads `cases_doc` from `sys.argv[2]`; `cases = cases_doc.get("cases", [])`.
   - Executes `ns = runpy.run_path(sys.argv[1])` inside `contextlib.redirect_stdout(io.StringIO())` so user `print()` calls cannot corrupt JSON stdout. On any exception during module load, prints `{"passed": 0, "total": len(cases), "failures": [f"module_load_error: {type(exc).__name__}: {exc}"]}` and returns.
   - Exception map: `{"ValueError": ValueError, "TypeError": TypeError, "KeyError": KeyError, "RuntimeError": RuntimeError}`.
   - For each case `c` in `cases`: looks up `fn = ns.get(c["function"])`, verifies `callable(fn)`, invokes `fn(*c.get("args", []), **c.get("kwargs", {}))` under `redirect_stdout(io.StringIO())`, checks `raises` vs `expected`, and records pass/failure strings (`f"{c['id']}: missing function {c['function']}"`, `f"{c['id']}: mismatch"`, `f"{c['id']}: unexpected {type(exc).__name__}"`).
   - Prints a single JSON object to real stdout: `json.dumps({"passed": passed, "total": len(cases), "failures": failures})`.

2. **`_validate_unit_name(unit: Any) -> str | None`** (~8 lines):
   - Validates `unit` is a non-empty `str` with `clean = unit.strip()`, containing no `"/"`, `"\\"`, or `".."`, and `clean not in (".", "..")`.
   - Returns `None` if valid, else `"invalid unit name"`.

3. **`_validate_rel_subpath(root: str, raw_rel: str, label: str) -> tuple[str, str, str | None]`** (~15 lines):
   - Rejects non-string/empty `raw_rel`, `clean == "."`, or absolute paths (`os.path.isabs(clean)`).
   - Resolves symlinks via `real_root = os.path.realpath(root)` and `real_target = os.path.realpath(os.path.join(real_root, clean))`.
   - Rejects `real_target == real_root` or any symlink/`..` escape where `os.path.commonpath([real_root, real_target]) != real_root`.
   - Returns `(os.path.relpath(real_target, real_root), real_target, None)` on success or `("", "", f"invalid {label}: ...")` on failure.

4. **`resolve_unit_module_path(repo_root: str, unit: str) -> tuple[str, str, str | None]`** (~26 lines):
   - Validate `unit` first via `_validate_unit_name(unit)`; if invalid, fail closed immediately (`return ("", "", err)`).
   - `root = os.path.realpath(repo_root)`
   - **Priority 1 (`units/<unit>/module_path.txt` override)**:
     If `<root>/units/<unit>/module_path.txt` exists, read UTF-8 text and `.strip()`; validate via `_validate_rel_subpath(root, text, "module_path.txt")` and return.
   - **Priority 2 (`zhiyi.toml` `[harness].target_src_root`)**:
     Call `cfg, _, cfg_err = load_toml_config(root)`. If `cfg_err is not None`: return `("", "", cfg_err)`.
     Extract `harness = cfg.get("harness", {})` (if not `isinstance(harness, dict)`, fail closed).
     `raw_root = harness.get("target_src_root", "src")`; validate non-empty string, default `"src"` when omitted.
     Validate `rel_mod = os.path.join(raw_root.strip(), f"{unit}.py")` via `_validate_rel_subpath(root, rel_mod, "target_src_root")`.
     Return `(rel_mod, mod_path, err)`.

5. **`_parse_exam_output(step: dict[str, Any]) -> tuple[int, int, list[str]]`** (~18 lines):
   - If `step.get("timed_out")`: return `(0, 0, ["exam_timed_out"])`.
   - If not `step.get("ok")`:
     `detail = (step.get("stderr") or step.get("stdout") or "sandbox_exit_nonzero").strip()`
     return `(0, 0, [f"exam_runner_failed: {detail}"])`.
   - Parse `step.get("stdout", "").strip()` with `json.loads(...)`.
   - Validate `isinstance(parsed, dict)` and `isinstance(parsed.get("passed"), int)`, `isinstance(parsed.get("total"), int)`, `isinstance(parsed.get("failures"), list)`.
   - Return `(parsed["passed"], parsed["total"], [str(f) for f in parsed["failures"]])`; on parse/schema error return `(0, 0, ["invalid_exam_output"])`.

6. **`run_sandboxed_exam(repo_root: str, mod_path: str, cases_path: str, timeout_s: float = 30.0) -> tuple[int, int, list[str]]`** (~15 lines):
   - Calls `exec_step(argv=["python3", "-c", _SANDBOX_EXAM_SCRIPT, mod_path, cases_path], cwd=os.path.realpath(repo_root), timeout_s=timeout_s)`.
   - Catches `(SandboxError, ValueError, OSError)` -> returns `(0, 0, [f"sandbox_error: {exc}"])`.
   - Delegates result parsing to `_parse_exam_output(step)`.

---

### 3.3 `zhiyi/runner/_pipeline_ext.py` (SPEC-L2-01 & SPEC-L2-02)
1. **Removals**:
   - Remove `import importlib.util`, `_EXC_MAP`, and `_run_unit_cases`.
   - Remove all direct `decisions.json` reads/writes AND any literal `"decisions.json"` strings (including in `run_decide`'s docstring — reword to `"Record or update a human decision in the repo decision ledger via _config_io (fail-closed on corruption)."` — and `run_audit` error messages) so the static guardrail `"decisions.json"` only in `_config_io.py` passes with zero false positives.
   - Remove hardcoded `os.path.join("zhiyi", "core", f"{unit}.py")` from `run_build`.
2. **Imports**:
   - `from zhiyi.runner._config_io import load_unit_decisions, make_result, safe_log_event, save_repo_decision`
   - `from zhiyi.runner._exam_runner import resolve_unit_module_path, run_sandboxed_exam`
3. **`run_decide(repo_root: str, decision_id: str, action: str, reason: str | None = None) -> dict[str, Any]`**:
   - Compute `status`, `fp`, and `entry` via `decision_ledger_core` (unchanged schema).
   - Call `path, err = save_repo_decision(root, entry)`.
   - If `err is not None`: return `make_result("decide", cli_registry_core.EXIT_SYSTEM_ERROR, err, {"ledger_path": path})`.
   - Log event and return `EXIT_OK` with `{"decision": entry, "ledger_path": path}`.
4. **`run_audit(repo_root: str, unit: str | None = None, mode: str = "unit") -> dict[str, Any]`**:
   - Replace direct ledger read + manual `reconcile_ledger` with:
     `reconciled, ledger_err = load_unit_decisions(root, target)`
   - If `ledger_err is not None`: return `make_result("audit", cli_registry_core.EXIT_SYSTEM_ERROR, ledger_err, {})`.
   - Pass `reconciled` to `verify_and_record_auditor_report(...)`.
5. **`run_build(repo_root: str, unit: str, dry_run: bool = False) -> dict[str, Any]`**:
   - Resolve target module via `rel_mod, mod_path, path_err = resolve_unit_module_path(root, unit)`.
   - If `path_err is not None`: return `make_result("build", cli_registry_core.EXIT_USAGE_ERROR, path_err, {"unit": unit})`.
   - If `dry_run`: return `EXIT_OK` with `{"unit": unit, "dry_run": True, "module_path": rel_mod, "module_exists": os.path.isfile(mod_path)}`.
   - Read `src = _read_text(mod_path)` and validate `cases_path = os.path.join(unit_dir, "cases.json")` via `_read_json_strict(cases_path)` (fail closed with `EXIT_USAGE_ERROR` if missing/corrupt).
   - Run `cx = complexity_core.analyze_code("python", src)`.
   - Run `passed, total, failures = run_sandboxed_exam(root, mod_path, cases_path)`.
   - If `not cx["passed"] or failures or total == 0`: return `EXIT_GATE_BLOCK` with complexity + exam details.
   - Write canonical `.build_manifest.json` via `_build_manifest_dict(unit, rel_mod, mod_path, unit_dir, cx, passed, total)` and log event.

---

### 3.4 `zhiyi/plugins/local_zone/_http.py` (NEW) & `client.py` (SPEC-L2-03)

#### Split Rationale
`client.py` is currently 254 lines and `complete_guarded` is 39 non-empty lines. Extracting `_join_url` and `_request_json` into `zhiyi/plugins/local_zone/_http.py` (~50 lines) AND extracting `_run_preflight` inside `client.py` keeps `client.py` at `<= 260` total lines (well below 300) and `complete_guarded` at `<= 32` non-empty lines (well below 40).
**Backward compatibility**: `client.py` MUST import `from zhiyi.plugins.local_zone._http import _join_url, _request_json` and call `_request_json(...)` by its module-level name so existing tests using `mock.patch.object(lz_client, "_request_json", ...)` continue working without change.

#### Exact `/apply-template` Contract (`llama-server`)
- **HTTP Request**: `POST {base_url}/apply-template` with JSON body `{"messages": messages}`.
  - `messages` must be a non-empty `list[dict[str, str]]` where every item is a `dict` with non-empty string `"role"` and string `"content"`.
- **HTTP Response (200 OK)**: JSON object containing non-empty string `"prompt"`: `{"prompt": "<rendered GGUF Jinja chat prompt>"}`.
- **Function Signature**:
  ```python
  def apply_template(
      base_url: str,
      messages: list[dict[str, str]],
      timeout_s: float = 10.0,
  ) -> dict[str, Any]:
  ```
- **Return Schema** (always 4 keys):
  - Success: `{"ok": True, "prompt": data["prompt"], "timed_out": False, "error": ""}`
  - Invalid `messages` (pre-call fail-closed): `{"ok": False, "prompt": "", "timed_out": False, "error": "invalid_messages"}`
  - HTTP/network/timeout/schema error (fail-closed): `{"ok": False, "prompt": "", "timed_out": timed_out, "error": err or "invalid_apply_template_response"}`
- Export `apply_template` in `zhiyi/plugins/local_zone/__init__.py` (`__all__`).

#### Helpers & `complete_guarded` Updates (`zhiyi/plugins/local_zone/client.py`)
1. **`_resolve_prompt(base_url, prompt, messages, ctrl_timeout, max_tokens) -> tuple[str | None, dict[str, Any] | None]`** (~18 lines):
   - When `messages is None`: validate `isinstance(prompt, str) and bool(prompt.strip())`; if invalid/empty, return `(None, _fail_closed_result(None, {"timed_out": False, "network_error": False, "error": "invalid_prompt"}, max_tokens))`. Otherwise return `(prompt, None)`.
   - When `messages is not None`: call `tpl = apply_template(base_url, messages, timeout_s=ctrl_timeout)`.
   - If not `tpl["ok"]`:
     - Set `is_net = tpl["error"].startswith(("network_error", "HTTP "))`.
     - Return `(None, _fail_closed_result(None, {"timed_out": tpl["timed_out"], "network_error": is_net, "error": tpl["error"]}, max_tokens))`.
     - *(For client-side `invalid_messages` or `invalid_apply_template_response`, `network_error` is `False` so `gate_core._collect_post_failures` preserves `tpl["error"]` verbatim in `failure_reasons`.)*
   - Return `(tpl["prompt"], None)`.
2. **`_run_preflight(base_url, cfg, effective_prompt, actual_prefix_sha256, actual_model, slot_id, reset_before_call, ctrl_timeout) -> tuple[dict[str, Any] | None, int, dict[str, Any] | None]`** (~22 lines):
   - Runs `tok = tokenize(base_url, effective_prompt, timeout_s=ctrl_timeout)` (Invariant 1: exact token count of the **rendered** prompt); if `not tok["ok"]`, returns `(None, 0, _fail_closed_result(None, {"timed_out": tok["timed_out"], "network_error": not tok["timed_out"], "error": tok["error"]}, cfg["max_tokens"]))`.
   - Runs `reset_slot(base_url, slot_id=slot_id, timeout_s=ctrl_timeout)` if `reset_before_call` (Invariant 2: slot reset).
   - Evaluates `pre = gate_core.evaluate_pre_flight(cfg, tok["count"], actual_prefix_sha256, actual_model, reset_res["slot_reset_confirmed"])`; if `not pre["allowed"]`, returns `(None, tok["count"], _preflight_block_result(pre, reset_res, tok["count"], cfg["max_tokens"]))`.
   - Returns `(pre, tok["count"], None)`.
3. **`complete_guarded(...)`** (`<= 32` non-empty lines, well below 40):
   - Add optional keyword parameter `messages: list[dict[str, str]] | None = None` (default `None` preserves full backward compatibility for direct raw-prompt callers).
   - Execution order:
     1. `cfg = gate_core.validate_station_config(station_cfg)`
     2. `effective_prompt, tpl_err = _resolve_prompt(base_url, prompt, messages, ctrl_timeout, cfg["max_tokens"])` -> if `tpl_err is not None`: return `tpl_err` immediately (fail-closed BEFORE `/tokenize`, `reset_slot`, or `/completion`).
     3. `pre, tok_count, pre_err = _run_preflight(base_url, cfg, effective_prompt, actual_prefix_sha256, actual_model, slot_id, reset_before_call, ctrl_timeout)` -> if `pre_err is not None`: return `pre_err`.
     4. Return `_dispatch_completion(base_url, effective_prompt, slot_id, grammar, timeout_s, pre, tok_count, cfg["max_tokens"], max_output_tokens=max_output_tokens, stop=stop)` (Invariant 3: post-flight truncation/timeout/budget verification).

---

### 3.5 `zhiyi/runner/model_client.py` (SPEC-L2-03)
Update `_run_local_zone(backend: dict[str, Any], prompt: str) -> tuple[bool, str]`:
- Read `use_tpl = bool(backend.get("use_apply_template", True))` (default `True`; callers can set `False` for raw prompt mode).
- Compute `messages`:
  ```python
  if use_tpl:
      messages = backend["messages"] if "messages" in backend else [{"role": "user", "content": prompt}]
  else:
      messages = None
  ```
  (Using `"messages" in backend` instead of `backend.get("messages") or ...` ensures an explicit invalid/empty `backend["messages"] = []` fails closed in `apply_template` rather than silently falling back.)
- Pass `messages=messages` to `lz_client.complete_guarded(...)`.
- Keep `model_client.py` `<= 260` lines (strictly `<= 300`) and `_run_local_zone` `<= 30` non-empty lines.

---

### 3.6 `tests/test_vnext_glue.py` (SPEC-L2-04)

1. **Static Layer-2 Guardrails** (new `test_layer2_static_guardrails` + existing `test_glue_discipline_stdlib_and_line_limits`):
   - **No in-process module execution**: Across all `*.py` under `zhiyi/runner/` and `zhiyi/cli/`, assert neither `"exec_module"` nor `"spec_from_file_location"` appears in source text or AST `Attribute`/`Name` nodes.
   - **Single `decisions.json` I/O authority**: Across all `*.py` under `zhiyi/{sandbox,lang,bridges,runner,cli,plugins}/`, assert `"decisions.json"` appears ONLY in `zhiyi/runner/_config_io.py`.
   - **No hardcoded `"zhiyi/core"`**: Across all `*.py` under `zhiyi/runner/` and `zhiyi/cli/`, assert `"zhiyi/core"` does not appear in source text AND no AST `os.path.join` / `Path` call passes consecutive string literals `"zhiyi"` and `"core"`.
   - **Size & stdlib invariants**: Existing `test_glue_discipline_stdlib_and_line_limits` automatically enforces `<= 300` lines/file, `<= 40` non-empty lines/function, pure Python 3 stdlib, no `shell=True`, and no `send.sh` across all Glue files including new `_exam_runner.py` and `_http.py`.

2. **Existing Fixture Updates in `tests/test_vnext_glue.py`**:
   - **`test_cli_pipeline_mcp_and_board_e2e` (L214)**: Update `self.assertEqual(len(st["data"]["units"]), 14)` to assert `self.assertGreaterEqual(len(st["data"]["units"]), 14)` (and/or that all 14 sealed core units are a subset of `st["data"]["units"]`), because `units/layer2_seam_fixes/` adds a 15th unit folder.
   - **`test_v020_audit_fixes_live_bwrap_http_and_full_cli`**:
     - Add `/apply-template` handler (`POST /apply-template` -> `200 {"prompt": "<bos>" + content}`) to `_Handler` so the default `use_apply_template=True` call reaches `/slots/` and still verifies the HTTP 501 `--slot-save-path` hint.
     - Place `tiny_core.py` under `src/tiny_core.py` (matching the new default `target_src_root = "src"` in `zhiyi.toml`).

3. **Full Continuous KP1 -> KP4 CLI Chain E2E Test (`test_layer2_full_cli_chain_e2e`)**:
   In a fresh `tempfile.TemporaryDirectory(dir="/tmp")` with default `target_src_root = "src"`:
   1. `init` -> verify `zhiyi.toml` contains `target_src_root = "src"`.
   2. `setup` -> exit 0.
   3. `doctor` -> exit 0.
   4. Create `units/calc_core/{spec.md, acceptance.json}` and seed a pending decision `DEC-CHAIN-1` in `.zhiyi/decisions.json`.
   5. `check-prep --unit calc_core` -> exit 1 (blocked by pending decision in `.zhiyi/decisions.json`).
   6. `decide DEC-CHAIN-1 confirm --reason "approved"` -> exit 0 (updates `.zhiyi/decisions.json` via `_config_io.save_repo_decision`).
   7. `check-prep --unit calc_core` -> exit 0 (same `.zhiyi/decisions.json` now unblocks KP1).
   8. Add `design.md`, `function_lock.json`, `cases.json` -> `design --unit calc_core` -> exit 0.
   9. Add `audit_report.json` with verified citation -> `audit --unit calc_core` -> exit 0 (reads reconciled ledger via `_config_io.load_unit_decisions`).
   10. Write `src/calc_core.py` -> `build --unit calc_core` -> exit 0 (runs `cases.json` inside `bwrap` via `_exam_runner.run_sandboxed_exam`, checks `complexity_core`, writes `.build_manifest.json` with `shipped_path == "src/calc_core.py"` and `tests_passed == tests_total`). Also verify `units/<unit>/module_path.txt` override resolves an alternate relative module path.
   11. `verify` -> exit 0.
   12. `status` -> exit 0 (confirms `calc_core` sealed).
   13. `board` -> exit 0 (generates `.zhiyi/board.html`).

4. **Local `HTTPServer` `/apply-template` E2E Test (`test_local_zone_apply_template_http_e2e`)**:
   Spin up a real `http.server.HTTPServer` recording `call_order` and received payloads:
   - **Happy path (`use_apply_template=True`, default)**: `dispatch_role_call` hits exact sequence `["/apply-template", "/tokenize", "/slots/0?action=erase", "/completion"]`; `/tokenize` and `/completion` both receive the rendered prompt from `/apply-template`; returns `ok=True` with completion content.
   - **Fail-closed on `/apply-template` failure**: When `/apply-template` returns HTTP 500 (or malformed JSON missing `"prompt"`), returns `ok=False` with exact error preserved (`"invalid_apply_template_response"` on malformed JSON, not masked by `"network_error"`) and `call_order == ["/apply-template"]` (never calls `/tokenize`, `/slots/...`, or `/completion`).
   - **Raw prompt override (`use_apply_template=False`)**: Skips `/apply-template`; `call_order == ["/tokenize", "/slots/0?action=erase", "/completion"]` with raw prompt; also verifies empty raw `prompt` fails closed with `"invalid_prompt"`.
   - **Invariant preservation**: When `/tokenize` of the rendered prompt exceeds `station_cfg["max_tokens"]`, fails closed with `"token_budget_exceeded"` and never calls `/completion`.
