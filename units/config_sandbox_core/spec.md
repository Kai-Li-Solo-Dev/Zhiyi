# Unit Spec: `config_sandbox_core`

- **Unit**: `config_sandbox_core` (Layer 1 — System Core, #5 in DAG)
- **Language**: Python 3.11+ (stdlib only, zero I/O, zero network, zero subprocess)
- **Dependencies**: None
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal
Unify configuration & environment variable resolution (`#155`: single canonical env var name, zero personal `$HOME` defaults, consistent empty-string-as-unset handling) and cross-platform sandbox capability & memory-limit policy (`#152`: never apply `prlimit --as` to Node/TypeScript Wasm, enforce 6-point Layer B isolation and Code Builder CLI physical isolation fail-closed).

## Numbered Requirements

- **SPEC-1 (Canonical Setting Resolution)**: `resolve_setting(key, env_map, toml_map, deprecated_aliases=None, required=True)` resolves a setting in strict order: canonical env var `ZHIYI_<UPPER_KEY>` -> `toml_map[key]`.
  - Empty or whitespace-only string values in `env_map` or `toml_map` MUST be treated as unset (fixing `#155` `SAMPLE_DIR=""`).
  - If any key in `deprecated_aliases` is present and non-empty in `env_map`, record a structured warning message in `"warnings"` (e.g. `"Deprecated env var ZHIYI_LLAMA_BIN ignored; use ZHIYI_LLAMA_SERVER"`) and do NOT silently use it unless canonical is absent? Wait — be fail-closed and unambiguous: **NEVER silently read deprecated aliases; ignore them and emit a deprecation warning** so only one canonical env var ever takes effect.
  - If unset and `required=True`, return `{"ok": False, "value": None, "source": "missing", "warnings": [...], "error": ...}`. If unset and `required=False`, return `{"ok": True, "value": None, "source": "unset", "warnings": [...], "error": ""}`.
  - Non-string/empty `key`, non-dict `env_map`/`toml_map`, or non-bool `required` MUST raise `ValueError`.
- **SPEC-2 (Personal Path Leak Detector)**: `detect_personal_paths(config_map)` recursively inspects string values in a nested `dict`/`list` config and returns a sorted list of `{"path": dotted_key, "value": str, "reason": str}` for any string containing hardcoded personal/machine paths: `/Users/`, `/home/`, `C:\Users\`, `~/llama-build`, or `SCHEDULE-`. Non-dict `config_map` raises `ValueError`.
- **SPEC-3 (6-Point Sandbox Tier & Fail-Closed Evaluation)**: `evaluate_sandbox_policy(platform_name, capabilities)`:
  - `platform_name` in `{"linux", "darwin", "wsl2", "windows"}` (trimmed, lowercase; else `ValueError`).
  - `tier` = `"tier1"` for `linux`/`darwin`/`wsl2`, `"tier2"` for `"windows"`.
  - Mandatory 6 capabilities: `("network_deny", "write_lock", "home_secret_isolation", "argv_exec", "process_group_reap", "fail_closed_probe")`.
  - `capabilities` must be a `dict`; any capability missing or not strictly `True` (rejecting truthy non-bools like `1` or `"yes"`) is listed in sorted `missing_capabilities`.
  - `allowed = (tier == "tier1") and (len(missing_capabilities) == 0)`. When `allowed` is `False`, `fail_closed` MUST be `True` with a non-empty `reason`.
- **SPEC-4 (Memory Limit Strategy — Fixing `#152`)**: `select_memory_limit_strategy(platform_name, step_lang, cgroup_available)`:
  - `platform_name` in `{"linux", "darwin", "wsl2", "windows"}`, `step_lang` in `{"python", "rust", "typescript", "go", "c"}`, `cgroup_available` strict `bool` (else `ValueError`).
  - On `"windows"` -> `{"strategy": "unsupported", "warning": "Tier-2 native Windows has no Layer-B memory cap"}`.
  - On `"darwin"` -> `{"strategy": "rss_watchdog", "warning": ""}`.
  - On `"linux"` or `"wsl2"`:
    - If `cgroup_available` is `True` -> `{"strategy": "cgroup_memory_max", "warning": ""}`.
    - Else if `step_lang == "typescript"` -> `{"strategy": "rss_watchdog", "warning": "Skipped prlimit --as for Node/V8 Wasm virtual address space"}` (NEVER `prlimit_as`!).
    - Else -> `{"strategy": "prlimit_as", "warning": ""}`.
- **SPEC-5 (Code Builder CLI Physical Isolation Gate)**: `check_builder_cli_isolation(backend_caps)`:
  - Mandatory 4 strict-bool capabilities: `("tools_disabled", "empty_workdir", "single_turn_stdio", "no_auto_retry")`.
  - Non-dict `backend_caps` raises `ValueError`.
  - Any flag missing or not strictly `True` is placed in sorted `missing`; returns `{"allowed": len(missing) == 0, "fail_closed": len(missing) > 0, "missing": missing}`.

## Boundaries & Non-Goals
- Pure stdlib only (`copy`, `typing.Any`), zero OS/env/file I/O (caller passes `env_map`, `toml_map`, `platform_name`, `capabilities`).
