"""Thin C toolchain adapter."""

from dataclasses import dataclass
import shutil
from typing import Any

from zhiyi.lang.base import LangAdapter, require_target_path


def _pick_compiler() -> str:
    return (
        shutil.which("cc")
        or shutil.which("gcc")
        or shutil.which("clang")
        or "cc"
    )


@dataclass(frozen=True)
class CAdapter(LangAdapter):
    lang: str = "c"
    extensions: tuple[str, ...] = (".c", ".h")

    def probe_toolchain(self) -> dict[str, Any]:
        cc_bin = shutil.which("cc")
        gcc_bin = shutil.which("gcc")
        clang_bin = shutil.which("clang")
        compiler = cc_bin or gcc_bin or clang_bin
        return {
            "lang": self.lang,
            "available": compiler is not None,
            "tools": {"cc": cc_bin, "gcc": gcc_bin, "clang": clang_bin},
        }

    def build_check_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        return [_pick_compiler(), "-fsyntax-only", "-Wall", "-Wextra", target]

    def build_test_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        return [_pick_compiler(), "-Wall", "-Wextra", "-o", "/tmp/zhiyi_c_test", target]
