"""Cross-platform sandbox I/O shell delegating all policy logic to sandbox_policy_core.

Tier 1 (active): Linux (`bwrap`) and macOS (`seatbelt` via `/usr/bin/sandbox-exec`).
Tier 2 (fail-closed): Windows and other platforms (`doctor` reports INFO + WSL2 guidance;
any attempt to execute sandboxed code raises `SandboxUnavailableError`).
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from zhiyi.sandbox import sandbox_policy_core as core

SECRET = core._SECRET_RE
BWRAP_MISSING = core._BWRAP_MISSING_EN
HIDE_LINUX_CANDIDATES = ("/var", "/opt", "/srv", "/mnt", "/media", "/root", "/boot", "/swap")
HIDE_MACOS_READ_CANDIDATES = ("/var/log", "/private/var/log")
MEMORY = 2 * 1024 ** 3
TMP_SIZE = 256 * 1024 ** 2
FILE_SIZE = 50 * 1024 ** 2
SECONDS = 30

_PROBE_CACHE: SandboxStatus | None = None


class SandboxUnavailableError(ValueError):
    """Raised whenever sandboxed execution is requested on an unavailable or unsupported backend."""


@dataclass(frozen=True)
class SandboxStatus:
    backend: str
    supported_platform: bool
    available: bool
    doctor_status: str
    capabilities: dict[str, bool]
    binary: str | None
    reason: str | None
    detail_en: str
    detail_zh: str
    fix_en: str
    fix_zh: str

    def detail(self, lang: str = "en") -> str:
        return self.detail_zh if lang.startswith("zh") else self.detail_en

    def fix(self, lang: str = "en") -> str:
        return self.fix_zh if lang.startswith("zh") else self.fix_en


def hide_linux_paths() -> list[str]:
    return [p for p in HIDE_LINUX_CANDIDATES if Path(p).exists()]


def hide_macos_read_paths() -> list[str]:
    return [p for p in HIDE_MACOS_READ_CANDIDATES if Path(p).exists()]


def _rustup_home_dir(home: Path) -> str | None:
    if shutil.which("rustc") is None:
        return None
    raw = os.environ.get("RUSTUP_HOME") or str(home / ".rustup")
    cand = Path(raw)
    return str(cand) if cand.is_dir() else None


def tool_ro_roots(home: Path | None = None) -> list[str]:
    h = home or Path.home()
    candidates: list[str] = []
    local_lib = h / ".local" / "lib"
    if local_lib.is_dir():
        candidates.append(str(local_lib))
    for base in (sys.prefix, sys.base_prefix, str(Path(sys.executable).resolve().parent.parent)):
        if base and Path(base).is_dir():
            candidates.append(base)
    for tool_name in ("python3", "node", "go", "rustc"):
        tbin = shutil.which(tool_name)
        if tbin:
            for cand in (Path(tbin).parent.parent, Path(tbin).resolve().parent.parent):
                if cand.is_dir():
                    candidates.append(str(cand))
    roots = core.filter_tool_ro_roots(str(h), candidates)
    rustup = _rustup_home_dir(h)
    if rustup and rustup != str(h) and rustup not in roots:
        roots.append(rustup)
    return roots


def _kill_process_group(proc: subprocess.Popen[str]) -> None:
    try:
        if hasattr(os, "killpg"):
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except (ProcessLookupError, PermissionError, OSError):
        pass


def _run_with_killpg(
    cmd: list[str],
    *,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
    timeout: int = SECONDS,
) -> tuple[str, int | None, bool]:
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        env=env,
        start_new_session=True,
    )
    try:
        out, _ = proc.communicate(timeout=timeout)
        return out or "", proc.returncode, False
    except subprocess.TimeoutExpired:
        _kill_process_group(proc)
        try:
            out, _ = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            out = ""
        return out or "", None, True
    finally:
        _kill_process_group(proc)


def _probe_binary(cmd: list[str]) -> str | None:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
    except Exception as exc:
        return str(exc)
    if res.returncode == 0:
        return None
    msg = (res.stderr or res.stdout or f"exit {res.returncode}").strip()
    return msg.splitlines()[-1] if msg else f"exit {res.returncode}"


def _locate_and_probe(backend_id: str) -> tuple[str | None, str | None]:
    if backend_id == "bwrap":
        binary = shutil.which("bwrap")
        if not binary:
            return None, None
        return binary, _probe_binary([binary, "--unshare-all", "--ro-bind", "/", "/", "true"])
    if backend_id == "seatbelt":
        binary = shutil.which("sandbox-exec") or ("/usr/bin/sandbox-exec" if Path("/usr/bin/sandbox-exec").is_file() else None)
        if not binary:
            return None, None
        return binary, _probe_binary([binary, "-p", "(version 1)(allow default)(deny network*)", "/usr/bin/true"])
    return None, None


def probe(*, platform: str | None = None, use_cache: bool = True) -> SandboxStatus:
    global _PROBE_CACHE
    if platform is None and use_cache and _PROBE_CACHE is not None:
        return _PROBE_CACHE
    plat = sys.platform if platform is None else platform
    backend_id = core.select_backend_id(plat)
    binary, err = _locate_and_probe(backend_id)
    info = core.classify_sandbox_status(backend_id, binary, err, plat)
    status = SandboxStatus(**info)
    if platform is None and use_cache:
        _PROBE_CACHE = status
    return status


def is_available(*, platform: str | None = None) -> bool:
    return probe(platform=platform).available


def reset_probe_cache() -> None:
    global _PROBE_CACHE
    _PROBE_CACHE = None


def _exec_bwrap(
    argv: list[str],
    folder_p: Path,
    env_extra: dict[str, str] | None,
    timeout: int,
) -> tuple[str, int | None, bool]:
    home = Path.home()
    clean_env = core.filter_clean_env(dict(os.environ), env_extra)
    args = core.build_bwrap_args(
        str(folder_p.resolve()),
        argv,
        str(home),
        clean_env,
        hide_linux_paths(),
        tool_ro_roots(home),
        {"tmp_size": TMP_SIZE, "memory": MEMORY, "file_size": FILE_SIZE},
    )
    return _run_with_killpg(args, timeout=timeout)


def _exec_seatbelt(
    binary: str,
    argv: list[str],
    folder_p: Path,
    env_extra: dict[str, str] | None,
    timeout: int,
) -> tuple[str, int | None, bool]:
    home = Path.home().resolve()
    real_folder = folder_p.resolve()
    sb_root = Path(tempfile.mkdtemp(prefix=".zhiyi_sb_", dir=str(real_folder.parent))).resolve()
    try:
        sb_tmp = sb_root / "tmp"
        sb_home = sb_tmp / "home"
        sb_tmp.mkdir()
        sb_home.mkdir()
        profile = core.build_seatbelt_profile(
            str(real_folder),
            str(sb_tmp),
            str(home),
            tool_ro_roots(home),
            hide_macos_read_paths(),
        )
        policy_file = sb_root / "policy.sb"
        policy_file.write_text(profile, encoding="utf-8")
        extra = {"HOME": str(sb_home), "TMPDIR": str(sb_tmp), **(env_extra or {})}
        clean_env = core.filter_clean_env(dict(os.environ), extra)
        return _run_with_killpg([binary, "-f", str(policy_file), *argv], cwd=str(real_folder), env=clean_env, timeout=timeout)
    finally:
        shutil.rmtree(sb_root, ignore_errors=True)


def exec_step(
    argv: list[str],
    folder: Path | str,
    *,
    env_extra: dict[str, str] | None = None,
    timeout: int = SECONDS,
    platform: str | None = None,
) -> tuple[str, int | None, bool]:
    status = probe(platform=platform, use_cache=(platform is None))
    if not status.available:
        raise SandboxUnavailableError(status.detail_en)
    folder_p = Path(folder)
    if status.backend == "bwrap":
        return _exec_bwrap(argv, folder_p, env_extra, timeout)
    if status.backend == "seatbelt" and status.binary:
        return _exec_seatbelt(status.binary, argv, folder_p, env_extra, timeout)
    raise SandboxUnavailableError(status.detail_en)


def exec_sandboxed(
    folder: Path | str,
    command: str,
    *,
    timeout: int = SECONDS,
    platform: str | None = None,
) -> tuple[str, int | None, bool]:
    status = probe(platform=platform, use_cache=(platform is None))
    if not status.available:
        raise SandboxUnavailableError(status.detail_en)
    if status.backend == "seatbelt":
        blocks = max(1, FILE_SIZE // 1024)   # bash `ulimit -f` counts 1024-byte blocks (512 only in POSIX mode)
        return exec_step(["/bin/bash", "-c", f"ulimit -f {blocks}; {command}"], folder, timeout=timeout, platform=platform)
    return exec_step(["bash", "-c", command], folder, timeout=timeout, platform=platform)
