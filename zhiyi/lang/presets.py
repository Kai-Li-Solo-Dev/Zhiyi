"""Built-in 6-field language presets, TOML override merge, and tool probing (Layer 2)."""

import copy
import shutil
from typing import Any

PRESET_FIELDS: tuple[str, ...] = ("extensions", "probe", "check_cmd", "test_cmd", "sandbox_env", "test_globs")

BUILTIN_LANG_PRESETS: dict[str, dict[str, Any]] = {
    "python": {
        "extensions": [".py"],
        "probe": ["python3"],
        "check_cmd": ["python3", "-m", "py_compile", "{target}"],
        "test_cmd": ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
        "sandbox_env": {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"},
        "test_globs": ["tests/test_*.py", "tests/*_test.py"],
    },
    "rust": {
        "extensions": [".rs"],
        "probe": ["rustc", "cargo"],
        "check_cmd": ["cargo", "check"],
        "test_cmd": ["cargo", "test"],
        "sandbox_env": {"CARGO_NET_OFFLINE": "true", "CARGO_TERM_COLOR": "never"},
        "test_globs": ["tests/*.rs", "src/**/*.rs"],
    },
    "typescript": {
        "extensions": [".ts", ".tsx"],
        "probe": ["node", "npx", "npm"],
        "check_cmd": ["npx", "--no-install", "tsc", "--noEmit"],
        "test_cmd": ["npm", "test", "--", "--run"],
        "sandbox_env": {"CI": "true", "NO_COLOR": "1"},
        "test_globs": ["**/*.test.ts", "**/*.spec.ts"],
    },
    "go": {
        "extensions": [".go"],
        "probe": ["go"],
        "check_cmd": ["go", "vet", "./..."],
        "test_cmd": ["go", "test", "./..."],
        "sandbox_env": {"CGO_ENABLED": "0", "GOPROXY": "off"},
        "test_globs": ["**/*_test.go"],
    },
    "c": {
        "extensions": [".c", ".h"],
        "probe": ["cc", "ctest"],
        "check_cmd": ["cc", "-fsyntax-only", "{target}"],
        "test_cmd": ["ctest", "--output-on-failure"],
        "sandbox_env": {"LC_ALL": "C"},
        "test_globs": ["tests/test_*.c", "tests/*_test.c"],
    },
}


def _validate_str_list(val: Any, field: str, allow_empty: bool = False) -> list[str]:
    if not isinstance(val, list):
        raise ValueError(f"preset field {field!r} must be a list of strings")
    if not allow_empty and not val:
        raise ValueError(f"preset field {field!r} must be non-empty")
    if any(type(item) is not str or not item.strip() for item in val):
        raise ValueError(f"preset field {field!r} items must be non-empty strings")
    return list(val)


def _validate_env_dict(val: Any) -> dict[str, str]:
    if not isinstance(val, dict):
        raise ValueError("preset field 'sandbox_env' must be a dict of strings")
    for key, item in val.items():
        if type(key) is not str or not key.strip() or type(item) is not str:
            raise ValueError("preset 'sandbox_env' keys must be non-empty strings and values must be strings")
    return dict(val)


def validate_lang_preset(name: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a 6-field language preset (fail-closed)."""
    if type(name) is not str or not name.strip():
        raise ValueError("preset name must be a non-empty string")
    if not isinstance(raw, dict):
        raise ValueError("preset definition must be a dict")
    missing = [f for f in PRESET_FIELDS if f not in raw]
    if missing:
        raise ValueError(f"preset {name!r} missing required fields: {', '.join(missing)}")
    exts = _validate_str_list(raw["extensions"], "extensions", allow_empty=False)
    if any(not ext.startswith(".") for ext in exts):
        raise ValueError("preset field 'extensions' entries must start with '.'")
    return {
        "lang": name.strip().lower(),
        "extensions": exts,
        "probe": _validate_str_list(raw["probe"], "probe", allow_empty=True),
        "check_cmd": _validate_str_list(raw["check_cmd"], "check_cmd", allow_empty=False),
        "test_cmd": _validate_str_list(raw["test_cmd"], "test_cmd", allow_empty=False),
        "sandbox_env": _validate_env_dict(raw["sandbox_env"]),
        "test_globs": _validate_str_list(raw["test_globs"], "test_globs", allow_empty=True),
    }


def resolve_lang_preset(lang: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Resolve a built-in or custom [lang.<name>] preset with fail-closed validation."""
    if type(lang) is not str or not lang.strip():
        raise ValueError("lang must be a non-empty string")
    key = lang.strip().lower()
    override: dict[str, Any] | None = None
    if config is not None:
        if not isinstance(config, dict):
            raise ValueError("config must be a dict")
        lang_cfg = config.get("lang")
        if lang_cfg is not None:
            if not isinstance(lang_cfg, dict):
                raise ValueError("config['lang'] must be a dict")
            raw_ov = lang_cfg.get(key)
            if raw_ov is not None:
                if not isinstance(raw_ov, dict):
                    raise ValueError(f"config['lang'][{key!r}] must be a dict")
                override = raw_ov
    if key in BUILTIN_LANG_PRESETS:
        merged = copy.deepcopy(BUILTIN_LANG_PRESETS[key])
        if override is not None:
            for field, val in override.items():
                if field == "sandbox_env":
                    merged["sandbox_env"] = {**merged["sandbox_env"], **_validate_env_dict(val)}
                else:
                    merged[field] = copy.deepcopy(val)
        return validate_lang_preset(key, merged)
    if override is not None:
        return validate_lang_preset(key, copy.deepcopy(override))
    raise ValueError(f"unknown language preset: {key!r}")


def list_lang_presets(config: dict[str, Any] | None = None) -> list[str]:
    """Return sorted union of built-in and custom configured language preset names."""
    names = set(BUILTIN_LANG_PRESETS.keys())
    if isinstance(config, dict) and isinstance(config.get("lang"), dict):
        for key in config["lang"]:
            if isinstance(key, str) and key.strip():
                names.add(key.strip().lower())
    return sorted(names)


def probe_preset_tools(preset: dict[str, Any]) -> dict[str, Any]:
    """Probe PATH for all binaries declared in preset['probe']."""
    tools_map = {bin_name: shutil.which(bin_name) for bin_name in preset["probe"]}
    missing = [bin_name for bin_name, found in tools_map.items() if found is None]
    return {"lang": preset["lang"], "available": len(missing) == 0, "tools": tools_map, "missing": missing}
