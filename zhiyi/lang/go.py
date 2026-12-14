"""Thin Go toolchain adapter."""

from dataclasses import dataclass
import shutil
from typing import Any

from zhiyi.lang.base import LangAdapter, require_target_path


@dataclass(frozen=True)
class GoAdapter(LangAdapter):
    lang: str = "go"
    extensions: tuple[str, ...] = (".go",)

    def probe_toolchain(self) -> dict[str, Any]:
        go_bin = shutil.which("go")
        return {
            "lang": self.lang,
            "available": go_bin is not None,
            "tools": {"go": go_bin},
        }

    def build_check_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        return ["go", "vet", target]

    def build_test_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        return ["go", "test", target]
