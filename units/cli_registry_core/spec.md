# Unit Spec: `cli_registry_core`

- **Unit**: `cli_registry_core` (Layer 1 — System Core, #9 in DAG)
- **Language**: Python 3.11+ (stdlib only, zero file/network/subprocess/`sys.argv` I/O)
- **Direct Dependency**:
  - `zhiyi.core.fact_envelope_core` (`require_non_empty_str`)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal
Provide Zhiyi vNext's single canonical command registry shared by both CLI and MCP (eliminating legacy `cli/server.py` duplication from `#124`), a pure deterministic `argv` parser without `sys.argv` or `argparse` side-effects, standard exit code resolution (`0 / 1 / 2 / 3`), and normalized command output formatting for `text`, `json`, and `mcp` modes.

## Numbered Requirements

- **SPEC-CLI-01 (Single Canonical Command Registry & Built-in Commands)**:
  - The unit defines a single canonical registry schema and 10 built-in Zhiyi vNext commands:
    `audit`, `build`, `check-prep`, `decide`, `design`, `doctor`, `init`, `setup`, `status`, `verify`.
  - Each command spec defines:
    - `name`: lowercase kebab-case identifier (`^[a-z][a-z0-9-]*$`).
    - `description`: non-empty string.
    - `flags`: list of option specs (`name`, `type` in `{"bool", "str", "list"}`, `default`, `choices`, `required`, `description`).
    - `positional`: ordered list of positional argument specs (`name`, `required`, `choices`, `description`).
    - `mcp_exposed`: strict `bool` (`setup` and `init` are `False`; the remaining 8 built-in commands are `True`).
    - Factory preset defaults: `init --preset` defaults to `"guided"`; `verify --preset` defaults to `None` (inheriting `zhiyi.toml` unless explicitly overridden).
  - `get_builtin_registry()` returns a fresh, deep-copied, validated registry dict keyed by sorted command name.

- **SPEC-CLI-02 (Deterministic Registry Validation)**:
  - `validate_registry(commands)` validates a non-empty `list` of command spec dicts and returns a normalized, deep-copied dict keyed by sorted command name.
  - Rejects with `ValueError`:
    - non-list or empty `commands`, or non-dict command/flag/positional entries;
    - duplicate command names;
    - invalid or non-kebab-case command, flag, or positional names;
    - reserved flag name `"json"` (global flag);
    - invalid flag `type` (not in `{"bool", "str", "list"}`);
    - `bool` flags with `required=True`, non-`None` `choices`, or non-`bool` `default`;
    - `str` flags with non-`str`/non-`None` `default` or `default` outside `choices`;
    - `list` flags with non-`list` `default`, non-`str` elements, or elements outside `choices`;
    - invalid `choices` (non-list, empty list, empty/non-string items, or duplicate entries);
    - duplicate flag or positional names within the same command;
    - required positional argument appearing after an optional positional argument;
    - non-`bool` `mcp_exposed` or `required` fields, or empty descriptions.

- **SPEC-CLI-03 (Deterministic MCP Tool Schema Export)**:
  - `export_mcp_tools(registry)` validates `registry` (non-empty dict whose keys match each spec's `name`), filters to commands with `mcp_exposed is True`, and returns a sorted list of MCP tool definitions.
  - Each exported tool has:
    - `name`: `"zhiyi_" + command_name.replace("-", "_")`
    - `command`: canonical command name
    - `description`: command description
    - `inputSchema`: JSON Schema object with `type="object"`, sorted `properties` (all positionals and flags), sorted `required` (all required positionals and flags), and `additionalProperties=False`.
  - Property types map deterministically: positional -> `string` (+ `enum`), `bool` -> `boolean` (+ `default`), `str` -> `string` (+ `default` if non-`None`, + `enum`), `list` -> `array` of `string` (+ `enum` on `items`, + `default`).

- **SPEC-CLI-04 (Pure Deterministic `argv` Parser)**:
  - `parse_argv(argv, registry=None)` parses `argv: list[str]` against `registry` (defaulting to `get_builtin_registry()`) with zero `sys.argv`, `argparse`, or `SystemExit` side-effects.
  - Invalid API inputs (`argv` not a `list` of `str`, or invalid `registry`) raise `ValueError`.
  - Global `--json` flag is recognized anywhere in `argv`, sets `json_mode=True`, and is excluded from `args`. Passing `--json=<value>` returns a usage error (`exit_code=2`).
  - Supports `--flag value`, `--flag=value`, boolean `--flag`, repeated `list` flags (`--only a --only b`), last-wins `str` flags, and ordered positional arguments.
  - CLI usage/contract errors (missing command, unknown command, unknown `--flag` or `-x`, value passed to `bool` flag, missing value for `str`/`list` flag, empty `--flag=`, unexpected positional, missing required positional or flag, choice mismatch) NEVER raise exceptions; they return:
    `{"ok": False, "command": <str | None>, "args": {}, "json_mode": <bool>, "exit_code": 2, "error": <str>}`.
  - Successful parses return:
    `{"ok": True, "command": <str>, "args": <dict>, "json_mode": <bool>, "exit_code": 0, "error": None}` with all positional and flag keys populated (using defaults for omitted optional flags and `None` for omitted optional positionals).

- **SPEC-CLI-05 (Standard Exit Code Resolution `0 / 1 / 2 / 3`)**:
  - `resolve_exit_code(status, preset="strict")` maps canonical statuses to standard exit codes:
    - `0` (`EXIT_OK`): `"pass"`, `"ok"`, `"warn"` (including `"warn"` under `"guided"` and `"strict"` presets).
    - `1` (`EXIT_GATE_BLOCK`): `"block"`, `"fail"`, `"gate_block"`.
    - `2` (`EXIT_USAGE_ERROR`): `"usage_error"`, `"contract_error"`, `"invalid_args"`.
    - `3` (`EXIT_SYSTEM_ERROR`): `"system_error"`, `"env_error"`, `"sandbox_error"`, `"invariant_violation"`.
  - `status` and `preset` are trimmed and lowercased; invalid `preset` (not in `{"strict", "guided"}`) or unknown/non-string `status` raises `ValueError`.

- **SPEC-CLI-06 (Normalized Command Output Formatting)**:
  - `format_command_output(command, payload, mode="text", exit_code=0)` validates `command` (via `require_non_empty_str`), `payload` (dict with string keys), `mode` (`"text" | "json" | "mcp"`, trimmed/lowercased), and `exit_code` (strict `int` in `{0, 1, 2, 3}`, rejecting `bool`).
  - Produces a normalized dict containing `mode`, `command`, `ok` (`exit_code == 0`), `status` (`"ok" | "gate_block" | "usage_error" | "system_error"`), `exit_code`, and mode-specific content:
    - `text`: deterministic header `[STATUS] <command> (exit=<code>)` plus sorted `key: value` lines.
    - `json`: compact sorted-key UTF-8 JSON string of the canonical envelope.
    - `mcp`: MCP tool result with `isError`, `content: [{"type": "text", "text": <compact_json>}]`, and `structuredContent`.

- **SPEC-CLI-07 (Strict Validation & Purity)**:
  - All API contract violations (bad types, non-bool flags, non-int exit codes, unhashable values, invalid enums) raise `ValueError` (never leaking `TypeError`).
  - All functions are pure and MUST NOT mutate caller-supplied `dict` or `list` inputs.

## Boundaries & Non-Goals
- Pure Python 3.11+ stdlib (`copy`, `json`, `re`, `typing`) + `zhiyi.core.fact_envelope_core` only.
- Zero filesystem, `sys.argv`, `argparse`, environment, subprocess, or network I/O.
