"""Thin Rust toolchain adapter."""

from dataclasses import dataclass
import shutil
from typing import Any

from zhiyi.lang.base import LangAdapter, require_target_path


def _cargo_manifest(target: str) -> str:
    if target.endswith("Cargo.toml"):
        return target
    return f"{target.rstrip('/')}/Cargo.toml"


@dataclass(frozen=True)
class RustAdapter(LangAdapter):
    lang: str = "rust"
    extensions: tuple[str, ...] = (".rs",)

    def probe_toolchain(self) -> dict[str, Any]:
        rustc_bin = shutil.which("rustc")
        cargo_bin = shutil.which("cargo")
        return {
            "lang": self.lang,
            "available": rustc_bin is not None and cargo_bin is not None,
            "tools": {"rustc": rustc_bin, "cargo": cargo_bin},
        }

    def build_check_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        if target.endswith(".rs"):
            return ["rustc", "--emit=metadata", "--crate-type=lib", target]
        return ["cargo", "check", "--manifest-path", _cargo_manifest(target)]

    def build_test_argv(self, target_path: str) -> list[str]:
        target = require_target_path(target_path)
        if target.endswith(".rs"):
            return ["rustc", "--test", target]
        return ["cargo", "test", "--manifest-path", _cargo_manifest(target)]
