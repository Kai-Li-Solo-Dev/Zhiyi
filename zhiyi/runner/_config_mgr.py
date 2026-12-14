"""3-layer config resolver, schema/hygiene validator, and pure-stdlib TOML writer (Layer 2)."""

import copy
import json
import os
import re
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11 fallback
    tomllib = None  # type: ignore[assignment]

from zhiyi.core import cli_registry_core, config_sandbox_core
from zhiyi.lang.presets import PRESET_FIELDS
from zhiyi.runner._config_io import load_toml_config, make_result, safe_log_event

DEFAULT_CONFIG: dict[str, Any] = {
    "harness": {"preset": "guided", "schema_version": "1.0.0", "default_lang": "python", "target_src_root": "src"},
    "gates": {"complexity": "warn", "guard": "warn", "drift": "warn", "external_tools": "warn"},
    "limits": {"max_tokens": 8000, "timeout_s": 30},
    "budget": {"max_glue_files": 40, "max_glue_lines": 6000, "max_changed_files_warn": 12},
    "plugins": {
        "local_zone": {
            "enabled": False, "base_url": "http://127.0.0.1:8080", "max_tokens": 8000,
            "slots": 1, "lifecycle": "on_demand", "use_apply_template": True,
            "reasoning_budget": None, "strip_thinking": True,
        },
        "custom_gates": {"entries": []},
    },
    "models": {},
    "lang": {},
}

_ENV_BINDINGS: dict[str, tuple[str, str]] = {
    "harness.preset": ("ZHIYI_PRESET", "str"),
    "harness.default_lang": ("ZHIYI_DEFAULT_LANG", "str"),
    "harness.target_src_root": ("ZHIYI_TARGET_SRC_ROOT", "str"),
    "limits.max_tokens": ("ZHIYI_MAX_TOKENS", "pos_int"),
    "limits.timeout_s": ("ZHIYI_TIMEOUT_S", "pos_int"),
    "budget.max_glue_files": ("ZHIYI_BUDGET_MAX_GLUE_FILES", "pos_int"),
    "budget.max_glue_lines": ("ZHIYI_BUDGET_MAX_GLUE_LINES", "pos_int"),
    "budget.max_changed_files_warn": ("ZHIYI_BUDGET_MAX_CHANGED_FILES_WARN", "pos_int"),
    "plugins.local_zone.enabled": ("ZHIYI_LOCAL_ENABLED", "bool"),
    "plugins.local_zone.base_url": ("ZHIYI_LOCAL_BASE_URL", "str"),
    "plugins.local_zone.max_tokens": ("ZHIYI_LOCAL_MAX_TOKENS", "pos_int"),
    "plugins.local_zone.slots": ("ZHIYI_LOCAL_SLOTS", "pos_int"),
    "plugins.local_zone.lifecycle": ("ZHIYI_LOCAL_LIFECYCLE", "str"),
    "plugins.local_zone.use_apply_template": ("ZHIYI_LOCAL_USE_APPLY_TEMPLATE", "bool"),
    "plugins.local_zone.reasoning_budget": ("ZHIYI_LOCAL_REASONING_BUDGET", "opt_nonneg_int"),
    "plugins.local_zone.strip_thinking": ("ZHIYI_LOCAL_STRIP_THINKING", "bool"),
}

_STATIC_KEY_TYPES: dict[str, str] = {
    **{k: t for k, (_, t) in _ENV_BINDINGS.items()},
    "harness.schema_version": "str",
    "gates.complexity": "str",
    "gates.guard": "str",
    "gates.drift": "str",
    "gates.external_tools": "str",
}

_FORBIDDEN_SECRET_LEAVES: frozenset[str] = frozenset({"api_key", "secret", "password", "token"})
_ENV_NAME_RE: re.Pattern[str] = re.compile(r"^[A-Z][A-Z0-9_]*$")
_DOTTED_KEY_RE: re.Pattern[str] = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_]+)+$")
_BARE_TOML_KEY_RE: re.Pattern[str] = re.compile(r"^[A-Za-z0-9_-]+$")
_ALLOWED_CHOICES: dict[str, frozenset[str]] = {
    "harness.preset": frozenset({"strict", "guided"}),
    "gates.*": frozenset({"warn", "block", "off"}),
    "plugins.local_zone.lifecycle": frozenset({"on_demand", "persistent"}),
}


def _set_nested(mapping: dict[str, Any], dotted: str, value: Any, pop_none: bool = False) -> None:
    parts = dotted.split(".")
    cur = mapping
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    if pop_none and value is None:
        cur.pop(parts[-1], None)
    else:
        cur[parts[-1]] = value


def _flatten_leaves(mapping: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in mapping.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(val, dict) and val:
            out.update(_flatten_leaves(val, path))
        elif not isinstance(val, dict):
            out[path] = val
        elif prefix:
            out[path] = {}
    return out


def _parse_json_scalar(text: str, type_tag: str) -> Any:
    parsed = json.loads(text)
    if type_tag == "json_list" and isinstance(parsed, list) and all(type(x) is str and x.strip() for x in parsed):
        return parsed
    if type_tag == "json_dict" and isinstance(parsed, dict) and all(type(k) is str and k.strip() and type(v) is str for k, v in parsed.items()):
        return parsed
    raise ValueError(f"invalid {type_tag} JSON value")


def _parse_scalar(raw: str, type_tag: str) -> Any:
    if type(raw) is not str:
        raise ValueError(f"expected string input for {type_tag}")
    text = raw.strip()
    if type_tag == "bool":
        low = text.lower()
        if low in {"true", "1", "yes", "false", "0", "no"}:
            return low in {"true", "1", "yes"}
        raise ValueError(f"invalid bool value: {raw!r}")
    if type_tag == "pos_int":
        val = int(text)
        if val > 0:
            return val
        raise ValueError(f"expected positive integer, got {raw!r}")
    if type_tag == "opt_nonneg_int":
        if text.lower() in {"", "none", "null"}:
            return None
        val = int(text)
        if val >= 0:
            return val
        raise ValueError(f"expected non-negative integer, got {raw!r}")
    if type_tag == "env_name":
        if _ENV_NAME_RE.fullmatch(text):
            return text
        raise ValueError(f"invalid env var name: {raw!r}")
    if type_tag == "str":
        if text:
            return text
        raise ValueError("value must be non-empty")
    if type_tag in {"json_list", "json_dict"}:
        return _parse_json_scalar(text, type_tag)
    raise ValueError(f"unsupported type tag: {type_tag!r}")


def _validate_dotted_key(key: str) -> tuple[list[str], str]:
    if type(key) is not str or not _DOTTED_KEY_RE.fullmatch(key):
        raise ValueError(f"invalid config key syntax: {key!r}")
    parts = key.split(".")
    if parts[-1] in _FORBIDDEN_SECRET_LEAVES:
        raise ValueError("plaintext secret key forbidden; use api_key_env")
    if key in _STATIC_KEY_TYPES:
        return (parts, _STATIC_KEY_TYPES[key])
    if parts[0] == "models" and len(parts) == 3:
        if parts[2] == "api_key_env":
            return (parts, "env_name")
        if parts[2] == "timeout":
            return (parts, "pos_int")
        if parts[2] in {"type", "name", "base_url", "model"}:
            return (parts, "str")
    if parts[0] == "lang" and len(parts) == 3 and parts[2] in PRESET_FIELDS:
        return (parts, "json_dict" if parts[2] == "sandbox_env" else "json_list")
    raise ValueError(f"unknown config key: {key!r}")


def _check_choice(dotted: str, value: Any) -> None:
    allowed = _ALLOWED_CHOICES.get(dotted)
    if allowed is None and dotted.startswith("gates."):
        allowed = _ALLOWED_CHOICES["gates.*"]
    if allowed is not None and value not in allowed:
        raise ValueError(f"invalid choice for {dotted}: {value!r} (allowed: {sorted(allowed)})")


def resolve_effective_config(
    repo_root: str,
    cli_overrides: dict[str, Any] | None = None,
    env_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Resolve effective config with precedence cli > env (ZHIYI_*) > toml > default."""
    toml_data, exists, toml_err = load_toml_config(repo_root)
    if toml_err is not None:
        return {"ok": False, "error": toml_err, "config": {}, "sources": {}, "toml_exists": exists}
    if cli_overrides is not None and not isinstance(cli_overrides, dict):
        return {"ok": False, "error": "cli_overrides must be a dict", "config": {}, "sources": {}, "toml_exists": exists}
    effective = copy.deepcopy(DEFAULT_CONFIG)
    sources = {k: "default" for k in _flatten_leaves(effective)}
    try:
        for dotted, val in _flatten_leaves(toml_data).items():
            _check_choice(dotted, val)
            _set_nested(effective, dotted, copy.deepcopy(val))
            sources[dotted] = "toml"
        active_env = os.environ if env_map is None else env_map
        for dotted, (env_var, type_tag) in _ENV_BINDINGS.items():
            if env_var in active_env:
                parsed = _parse_scalar(active_env[env_var], type_tag)
                _check_choice(dotted, parsed)
                _set_nested(effective, dotted, parsed)
                sources[dotted] = "env"
        for dotted, val in (cli_overrides or {}).items():
            _check_choice(dotted, val)
            _set_nested(effective, dotted, copy.deepcopy(val))
            sources[dotted] = "cli"
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc), "config": {}, "sources": {}, "toml_exists": exists}
    return {"ok": True, "error": None, "config": effective, "sources": sources, "toml_exists": exists}


def _format_toml_value(value: Any) -> str:
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) in (int, float):
        return str(value)
    if type(value) is str:
        return json.dumps(value)
    if isinstance(value, list):
        return "[" + ", ".join(_format_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        items = [
            f"{(k if _BARE_TOML_KEY_RE.fullmatch(k) else json.dumps(k))} = {_format_toml_value(v)}"
            for k, v in sorted(value.items())
            if v is not None
        ]
        return "{ " + ", ".join(items) + " }" if items else "{}"
    raise ValueError(f"unsupported TOML value type: {type(value).__name__}")


def _dump_toml(data: dict[str, Any], prefix: str = "") -> str:
    scalars = [(k, data[k]) for k in sorted(data) if data[k] is not None and not isinstance(data[k], dict)]
    tables = [(k, data[k]) for k in sorted(data) if isinstance(data[k], dict)]
    lines: list[str] = [f"[{prefix}]"] if (prefix and scalars) else []
    for key, val in scalars:
        k_str = key if _BARE_TOML_KEY_RE.fullmatch(key) else json.dumps(key)
        lines.append(f"{k_str} = {_format_toml_value(val)}")
    for key, sub in tables:
        sub_prefix = f"{prefix}.{key}" if prefix else key
        block = _dump_toml(sub, sub_prefix) if sub else (f"[{sub_prefix}]" if prefix else "")
        if block:
            if lines:
                lines.append("")
            lines.append(block)
    text = "\n".join(lines)
    return text + ("\n" if text and not prefix else "")


def run_config_show(repo_root: str, cli_overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Resolve and return effective configuration with per-key source layers."""
    res = resolve_effective_config(repo_root, cli_overrides=cli_overrides)
    if not res["ok"]:
        return make_result("config", cli_registry_core.EXIT_SYSTEM_ERROR, res["error"] or "failed to resolve configuration", {"error": res["error"]})
    return make_result(
        "config", cli_registry_core.EXIT_OK, "Resolved effective configuration",
        {"config": res["config"], "sources": res["sources"], "toml_exists": res["toml_exists"]},
    )


def run_config_set(repo_root: str, key: str | None, raw_value: str | None) -> dict[str, Any]:
    """Validate, hygiene-check, and persist a dotted key update to zhiyi.toml."""
    if not key or raw_value is None:
        return make_result("config", cli_registry_core.EXIT_USAGE_ERROR, "config set requires <key> and <value>", {"key": key})
    try:
        _, type_tag = _validate_dotted_key(key)
        parsed = _parse_scalar(raw_value, type_tag)
        _check_choice(key, parsed)
    except ValueError as exc:
        return make_result("config", cli_registry_core.EXIT_USAGE_ERROR, str(exc), {"key": key})
    existing, _, toml_err = load_toml_config(repo_root)
    if toml_err is not None:
        return make_result("config", cli_registry_core.EXIT_SYSTEM_ERROR, toml_err, {"key": key})
    updated = copy.deepcopy(existing)
    _set_nested(updated, key, parsed, pop_none=True)
    findings = config_sandbox_core.detect_personal_paths(updated)
    if findings:
        return make_result("config", cli_registry_core.EXIT_GATE_BLOCK, "blocked personal path in config", {"findings": findings})
    rendered = _dump_toml(updated)
    if tomllib is not None:
        tomllib.loads(rendered)
    cfg_path = os.path.join(os.path.abspath(repo_root), "zhiyi.toml")
    with open(cfg_path, "w", encoding="utf-8") as fh:
        fh.write(rendered)
    safe_log_event(repo_root, "_repo", "config_set", {"key": key})
    return make_result("config", cli_registry_core.EXIT_OK, f"Updated {key}", {"key": key, "value": parsed, "config_path": cfg_path})
