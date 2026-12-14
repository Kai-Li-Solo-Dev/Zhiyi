"""Single-source OS and sandbox backend probe delegating policy to Core."""

import os
import platform
import shutil
import sys
from typing import Any

from zhiyi.core import config_sandbox_core


def _is_wsl2() -> bool:
    if "microsoft" in platform.release().lower():
        return True
    try:
        with open("/proc/version", encoding="utf-8", errors="ignore") as fh:
            return "microsoft" in fh.read(256).lower()
    except OSError:
        return False


def _detect_platform(platform_override: str | None) -> str:
    if platform_override is not None:
        return platform_override.strip().lower()
    raw = sys.platform.lower()
    if raw.startswith("linux"):
        return "wsl2" if _is_wsl2() else "linux"
    if raw == "darwin":
        return "darwin"
    if raw in ("win32", "cygwin", "msys") or os.name == "nt":
        return "windows"
    return raw


def _detect_backend(platform_name: str) -> str:
    if platform_name in ("linux", "wsl2"):
        return "bwrap" if shutil.which("bwrap") else "none"
    if platform_name == "darwin":
        return "seatbelt" if shutil.which("sandbox-exec") else "none"
    return "none"


def _build_capabilities(platform_name: str, backend: str) -> dict[str, bool]:
    isolated = backend in ("bwrap", "seatbelt")
    can_reap_pg = platform_name != "windows" and hasattr(os, "killpg")
    return {
        "network_deny": isolated,
        "write_lock": isolated,
        "home_secret_isolation": isolated,
        "argv_exec": True,
        "process_group_reap": can_reap_pg,
        "fail_closed_probe": True,
    }


def probe_sandbox_backend(
    platform_override: str | None = None,
) -> dict[str, Any]:
    platform_name = _detect_platform(platform_override)
    backend = _detect_backend(platform_name)
    capabilities = _build_capabilities(platform_name, backend)
    policy = config_sandbox_core.evaluate_sandbox_policy(
        platform_name, capabilities
    )
    return {
        "platform": policy["platform"],
        "backend": backend,
        "capabilities": capabilities,
        "policy": policy,
        "allowed": bool(policy["allowed"]),
    }
