"""Core configuration, personal-path detection, and sandbox policy logic."""

from typing import Any

SUPPORTED_PLATFORMS: frozenset[str] = frozenset(
    {"linux", "darwin", "wsl2", "windows"}
)
SUPPORTED_STEP_LANGS: frozenset[str] = frozenset(
    {"python", "rust", "typescript", "go", "c"}
)
SANDBOX_CAPABILITIES: tuple[str, ...] = (
    "network_deny",
    "write_lock",
    "home_secret_isolation",
    "argv_exec",
    "process_group_reap",
    "fail_closed_probe",
)
BUILDER_CLI_CAPABILITIES: tuple[str, ...] = (
    "tools_disabled",
    "empty_workdir",
    "single_turn_stdio",
    "no_auto_retry",
)
PERSONAL_PATH_RULES: tuple[tuple[str, str], ...] = (
    ("/Users/", "macOS personal home path"),
    ("/home/", "Linux personal home path"),
    ("~/llama-build", "Hardcoded llama-build home path"),
    ("SCHEDULE-", "Hardcoded schedule identifier"),
)


def _validate_non_empty_str(value: Any, field_name: str) -> str:
    if type(value) is not str or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _validate_dict(value: Any, field_name: str) -> dict[Any, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be a dict")
    return value


def _validate_choice(
    value: Any, allowed: frozenset[str], field_name: str
) -> str:
    cleaned = _validate_non_empty_str(value, field_name).lower()
    if cleaned not in allowed:
        raise ValueError(f"Unsupported {field_name}: {cleaned!r}")
    return cleaned


def _extract_value(mapping: dict[Any, Any], key: str) -> tuple[bool, Any]:
    raw = mapping.get(key)
    if raw is None:
        return (False, None)
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            return (False, None)
        return (True, stripped)
    return (True, raw)


def _make_setting_result(
    ok: bool,
    value: Any,
    source: str,
    warnings: list[str],
    error: str = "",
) -> dict[str, Any]:
    return {
        "ok": ok,
        "value": value,
        "source": source,
        "warnings": warnings,
        "error": error,
    }


def _collect_deprecation_warnings(
    env_map: dict[Any, Any],
    canonical_env: str,
    deprecated_aliases: Any,
) -> list[str]:
    if deprecated_aliases is None:
        return []
    if not isinstance(deprecated_aliases, (list, tuple, set, frozenset)):
        raise ValueError("deprecated_aliases must be a list, tuple, or set")
    warnings: list[str] = []
    for alias in deprecated_aliases:
        cleaned = _validate_non_empty_str(alias, "deprecated_aliases")
        has_val, _ = _extract_value(env_map, cleaned)
        if has_val:
            warnings.append(
                f"Deprecated env var {cleaned} ignored; use {canonical_env}"
            )
    return sorted(set(warnings))


def _match_personal_path(value: str) -> str | None:
    if "c:/users/" in value.replace("\\", "/").lower():
        return "Windows personal home path"
    for pattern, reason in PERSONAL_PATH_RULES:
        if pattern in value:
            return reason
    return None


def _scan_dict(
    mapping: dict[Any, Any], prefix: str, findings: list[dict[str, str]]
) -> None:
    for key, val in mapping.items():
        next_prefix = f"{prefix}.{key}" if prefix else str(key)
        _scan_node(val, next_prefix, findings)


def _scan_list(
    items: list[Any], prefix: str, findings: list[dict[str, str]]
) -> None:
    for idx, item in enumerate(items):
        _scan_node(item, f"{prefix}[{idx}]", findings)


def _scan_node(
    node: Any, prefix: str, findings: list[dict[str, str]]
) -> None:
    if type(node) is str:
        reason = _match_personal_path(node)
        if reason is not None:
            findings.append({"path": prefix, "value": node, "reason": reason})
        return
    if isinstance(node, dict):
        _scan_dict(node, prefix, findings)
    elif isinstance(node, list):
        _scan_list(node, prefix, findings)


def _find_missing_bool_caps(
    caps: dict[Any, Any], required_caps: tuple[str, ...]
) -> list[str]:
    return sorted(cap for cap in required_caps if caps.get(cap) is not True)


def _build_sandbox_denial_reason(tier: str, missing: list[str]) -> str:
    parts: list[str] = []
    if tier == "tier2":
        parts.append("Tier-2 platform is not allowed for fail-closed sandbox")
    if missing:
        parts.append(f"Missing required capabilities: {', '.join(missing)}")
    return "; ".join(parts)


def _select_linux_memory_strategy(
    lang: str, cgroup_available: bool
) -> dict[str, str]:
    if cgroup_available:
        return {"strategy": "cgroup_memory_max", "warning": ""}
    if lang == "typescript":
        return {
            "strategy": "rss_watchdog",
            "warning": "Skipped prlimit --as for Node/V8 Wasm virtual address space",
        }
    return {"strategy": "prlimit_as", "warning": ""}


def resolve_setting(
    key: str,
    env_map: dict[Any, Any],
    toml_map: dict[Any, Any],
    deprecated_aliases: Any = None,
    required: bool = True,
) -> dict[str, Any]:
    cleaned_key = _validate_non_empty_str(key, "key")
    _validate_dict(env_map, "env_map")
    _validate_dict(toml_map, "toml_map")
    if type(required) is not bool:
        raise ValueError("required must be a bool")
    canonical = f"ZHIYI_{cleaned_key.upper()}"
    warnings = _collect_deprecation_warnings(env_map, canonical, deprecated_aliases)
    has_env, env_val = _extract_value(env_map, canonical)
    if has_env:
        return _make_setting_result(True, env_val, "env", warnings)
    has_toml, toml_val = _extract_value(toml_map, cleaned_key)
    if has_toml:
        return _make_setting_result(True, toml_val, "toml", warnings)
    if required:
        err = f"Missing required setting {cleaned_key!r} ({canonical})"
        return _make_setting_result(False, None, "missing", warnings, err)
    return _make_setting_result(True, None, "unset", warnings)


def detect_personal_paths(config_map: dict[Any, Any]) -> list[dict[str, str]]:
    validated = _validate_dict(config_map, "config_map")
    findings: list[dict[str, str]] = []
    _scan_dict(validated, "", findings)
    return sorted(findings, key=lambda x: (x["path"], x["reason"], x["value"]))


def evaluate_sandbox_policy(
    platform_name: str, capabilities: dict[Any, Any]
) -> dict[str, Any]:
    platform = _validate_choice(platform_name, SUPPORTED_PLATFORMS, "platform_name")
    caps = _validate_dict(capabilities, "capabilities")
    tier = "tier2" if platform == "windows" else "tier1"
    missing = _find_missing_bool_caps(caps, SANDBOX_CAPABILITIES)
    allowed = tier == "tier1" and len(missing) == 0
    reason = "" if allowed else _build_sandbox_denial_reason(tier, missing)
    return {
        "platform": platform,
        "tier": tier,
        "allowed": allowed,
        "fail_closed": not allowed,
        "missing_capabilities": missing,
        "reason": reason,
    }


def select_memory_limit_strategy(
    platform_name: str, step_lang: str, cgroup_available: bool
) -> dict[str, str]:
    platform = _validate_choice(platform_name, SUPPORTED_PLATFORMS, "platform_name")
    lang = _validate_choice(step_lang, SUPPORTED_STEP_LANGS, "step_lang")
    if type(cgroup_available) is not bool:
        raise ValueError("cgroup_available must be a bool")
    if platform == "windows":
        return {
            "strategy": "unsupported",
            "warning": "Tier-2 native Windows has no Layer-B memory cap",
        }
    if platform == "darwin":
        return {"strategy": "rss_watchdog", "warning": ""}
    return _select_linux_memory_strategy(lang, cgroup_available)


def check_builder_cli_isolation(backend_caps: dict[Any, Any]) -> dict[str, Any]:
    caps = _validate_dict(backend_caps, "backend_caps")
    missing = _find_missing_bool_caps(caps, BUILDER_CLI_CAPABILITIES)
    return {
        "allowed": len(missing) == 0,
        "fail_closed": len(missing) > 0,
        "missing": missing,
    }
