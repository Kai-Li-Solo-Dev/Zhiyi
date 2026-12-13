# cli_v2_format_core Specification

## Goal
Pure, zero-I/O `CommandResult` builders, gear output signal extraction (`Next:` and `[HUMAN_DECISION]`), and `[PLAN]` dry-run formatting for `zhiyi/cli/commands_v2.py` so the CLI v2 shell stays strictly thin I/O (`paths <= 6`, `lines <= 25`).

## Requirements

1. **Extract gear signal from streamed output (`extract_gear_signal`)**:
   - Signature: `extract_gear_signal(output: str) -> dict`.
   - If `not isinstance(output, str)`: return `{"next_line": "", "human_decision": False}`.
   - `human_decision`: `"[HUMAN_DECISION]" in output`.
   - `next_line`: scan `output.splitlines()` in reverse; find the first line whose stripped text starts with `"Next:"`, strip `"Next:"` and surrounding whitespace, and use it (or `""` if none).
   - Return `{"next_line": next_line, "human_decision": human_decision}`.

2. **Build fail-closed gear BLOCK result (`build_gear_block_result`)**:
   - Signature: `build_gear_block_result(unit_rel: str, cmd_name: str, llm: str, brief: str, human_decision: bool, gear_next: str, lines: list[str]) -> dict`.
   - `owner`: `"MAINTAINER"` if `cmd_name == "check-prep"` or `bool(human_decision)` else `"ARCHITECT"`.
   - `headline`: `f"Stopped fail-closed at `{cmd_name}` ([HUMAN_DECISION])"` if `bool(human_decision)` else `f"Stopped fail-closed at `{cmd_name}`"`.
   - `code`: `"GEAR_" + cmd_name.upper().replace("-", "_")`.
   - `out_lines`: `list(lines) + [f"  ✗ {cmd_name:<14} [{llm:<13}] -> BLOCKED"]`.
   - `next_cmd`: `gear_next` if `isinstance(gear_next, str) and gear_next` else `f"zhiyi status {unit_rel}"`.
   - Return `{"command": "run", "target": unit_rel, "passed": False, "exit_code": 1, "owner": owner, "llm": llm, "headline": headline, "lines": out_lines, "errors": [{"code": code, "message": brief}], "next": next_cmd}`.

3. **Build verify `CommandResult` (`build_verify_result`)**:
   - Signature: `build_verify_result(repo_name: str, target_arg: str, step_results: list[dict], no_llm: bool) -> dict`.
   - Each item in `step_results` is a dict `{"label": str, "ok": bool, "brief": str}`.
   - Format each step line: `f"  {'✓' if ok else '✗'} [zero-LLM] {label:<14} -> {brief}"`.
   - For each step with `not ok`, append `{"code": "STEP_" + label.upper().replace(" ", "_").replace("-", "_"), "message": brief}` to `errors`.
   - `all_ok = len(errors) == 0`.
   - `blind_spots = ["semantic cross-file diff review skipped (--no-llm)"]` if `no_llm` else `[]`.
   - `next_cmd = f"zhiyi gate diff {target_arg}"` if `all_ok` else `f"zhiyi check-repo {target_arg}"`.
   - `headline = "All zero-LLM checks passed"` if `all_ok` else `"Blocked by deterministic pre-PR check(s)"`.
   - Return `{"command": "verify", "target": repo_name, "passed": all_ok, "exit_code": 0 if all_ok else 1, "owner": "" if all_ok else "MAINTAINER", "llm": "zero-LLM" if no_llm else "mixed", "headline": headline, "lines": lines, "errors": errors, "blind_spots": blind_spots, "next": next_cmd}`.
   - Decompose a small helper `_format_verify_steps` so every function stays at `C901 <= 5`.

4. **Build setup `CommandResult` (`build_setup_result`)**:
   - Signature: `build_setup_result(preset: str, cfg_path: str, roles: list[str], gate_on: bool, doctor_ok: bool) -> dict`.
   - `doc_summary = "PASS"` if `doctor_ok` else `"WARN/FAIL (run `zhiyi doctor`)"`.
   - `gate_line = f"enabled ({preset})"` if `gate_on` else `"skipped"`.
   - `lines = [f"  Config file : {cfg_path}", f"  Core roles  : architect, auditor, builder -> {preset}", f"  Overall gate: {gate_line}", f"  Doctor check: {doc_summary}"]`.
   - `next_cmd = "zhiyi status ."` if `doctor_ok` else `"zhiyi doctor"`.
   - Return `{"command": "setup", "target": preset, "passed": True, "exit_code": 0, "llm": "zero-LLM", "headline": f"Wrote {len(roles)} role slot(s) into zhiyi.toml", "lines": lines, "next": next_cmd}`.

5. **Format dry-run `[PLAN]` output (`format_dry_run_plan`)**:
   - Signature: `format_dry_run_plan(command: str, target: str, lines: list[str], next_cmd: str, as_json: bool) -> str`.
   - If `as_json` is `True`: return `json.dumps({"command": command, "target": target, "passed": True, "exit_code": 0, "owner": None, "llm": "zero-LLM", "headline": "DRY-RUN plan (no actions executed)", "errors": [], "blind_spots": ["dry-run: no actions executed"], "report_path": None, "next": next_cmd or None}, indent=2, ensure_ascii=False)`.
   - If `as_json` is `False`: return `"\n".join([f"[PLAN] {command} {target} [dry-run]", *lines, f"Next: {next_cmd}"])`.

## Scope & Boundaries
- Pure Python 3.11+ standard library only (`json`); zero disk I/O, zero subprocesses, zero external dependencies.
- Complexity limits: every function MUST stay at `C901 <= 6`, `nesting <= 3`, `<= 25 lines` (total ~6–9 functions).
- Every public function accepts and returns only JSON-serializable values.
