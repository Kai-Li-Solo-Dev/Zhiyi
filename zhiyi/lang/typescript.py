"""Thin TypeScript toolchain adapter."""

from dataclasses import dataclass
import shutil
from typing import Any

from zhiyi.lang.base import LangAdapter, require_target_path


@dataclass(frozen=True)
class TypeScriptAdapter(LangAdapter):
    lang: str = "typescript"
    extensions: tuple[str, ...] = (".ts", ".tsx")

    def probe_toolchain(self) -> dict[str, Any]:
        tsc_bin = shutil.which("tsc")
        node_bin = shutil.which("node")
        return {
            "lang": self.lang,
            "available": tsc_bin is not None and node_bin is not None,
            "tools": {"tsc": tsc_bin, "node": node_bin},
        }

    def build_check_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        if target.endswith("tsconfig.json"):
            return ["tsc", "--noEmit", "-p", target]
        return ["tsc", "--noEmit", target]

    def build_test_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        return ["node", "--test", target]
