"""Thin Python toolchain adapter."""

from dataclasses import dataclass
import shutil
from typing import Any

from zhiyi.lang.base import LangAdapter, require_target_path


@dataclass(frozen=True)
class PythonAdapter(LangAdapter):
    lang: str = "python"
    extensions: tuple[str, ...] = (".py",)

    def probe_toolchain(self) -> dict[str, Any]:
        py_bin = shutil.which("python3")
        return {
            "lang": self.lang,
            "available": py_bin is not None,
            "tools": {"python3": py_bin},
        }

    def build_check_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        return ["python3", "-m", "py_compile", target]

    def build_test_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        if target.endswith(".py"):
            return ["python3", "-m", "unittest", target]
        return ["python3", "-m", "unittest", "discover", "-s", target]
