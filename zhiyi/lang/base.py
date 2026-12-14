"""Base LangAdapter contract and adapter registry for Zhiyi vNext."""

from dataclasses import dataclass
from typing import Any


def require_target_path(target_path: str) -> str:
    if type(target_path) is not str or not target_path.strip():
        raise ValueError("target_path must be a non-empty string")
    return target_path.strip()


@dataclass(frozen=True)
class LangAdapter:
    """Thin toolchain I/O interface for a supported step language."""

    lang: str
    extensions: tuple[str, ...]

    def probe_toolchain(self) -> dict[str, Any]:
        raise NotImplementedError

    def build_check_argv(self, target_path: str) -> list[str]:
        raise NotImplementedError

    def build_test_argv(self, target_path: str) -> list[str]:
        raise NotImplementedError


_ADAPTERS: dict[str, LangAdapter] = {}


def _ensure_registered() -> None:
    if _ADAPTERS:
        return
    from zhiyi.lang.c import CAdapter
    from zhiyi.lang.go import GoAdapter
    from zhiyi.lang.python import PythonAdapter
    from zhiyi.lang.rust import RustAdapter
    from zhiyi.lang.typescript import TypeScriptAdapter

    for adapter in (
        PythonAdapter(),
        RustAdapter(),
        TypeScriptAdapter(),
        GoAdapter(),
        CAdapter(),
    ):
        _ADAPTERS[adapter.lang] = adapter


def get_adapter(lang: str) -> LangAdapter:
    if type(lang) is not str or not lang.strip():
        raise ValueError("lang must be a non-empty string")
    _ensure_registered()
    key = lang.strip().lower()
    if key not in _ADAPTERS:
        raise ValueError(f"Unsupported language adapter: {key!r}")
    return _ADAPTERS[key]


def list_adapters() -> list[str]:
    _ensure_registered()
    return sorted(_ADAPTERS.keys())
