"""Thin language toolchain adapters and declarative language presets (Layer 2)."""

from zhiyi.lang.base import LangAdapter, get_adapter, list_adapters
from zhiyi.lang.c import CAdapter
from zhiyi.lang.go import GoAdapter
from zhiyi.lang.presets import (
    BUILTIN_LANG_PRESETS,
    list_lang_presets,
    probe_preset_tools,
    resolve_lang_preset,
    validate_lang_preset,
)
from zhiyi.lang.python import PythonAdapter
from zhiyi.lang.rust import RustAdapter
from zhiyi.lang.typescript import TypeScriptAdapter

__all__ = [
    "BUILTIN_LANG_PRESETS",
    "CAdapter",
    "GoAdapter",
    "LangAdapter",
    "PythonAdapter",
    "RustAdapter",
    "TypeScriptAdapter",
    "get_adapter",
    "list_adapters",
    "list_lang_presets",
    "probe_preset_tools",
    "resolve_lang_preset",
    "validate_lang_preset",
]
