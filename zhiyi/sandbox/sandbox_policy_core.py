"""Zhiyi-built pure sandbox policy core (units/sandbox_policy_core).

Zero I/O, zero subprocesses, stdlib `re` only. Every function satisfies
C901 <= 6, nesting <= 3, and <= 25 lines.
"""
from __future__ import annotations

import re

_SECRET_RE = re.compile(
    r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|AUTH|CREDENTIAL|SSH_|GPG_|DBUS|XDG_RUNTIME|COOKIE|PRIVATE|BEARER|NETRC",
    re.I,
)
_BWRAP_MISSING_EN = (
    "bwrap (bubblewrap) not found: KP2a precheck and KP3/KP4 run every case inside a bwrap sandbox, "
    "and Zhiyi will not run them unsandboxed. Install bubblewrap (`sudo apt install bubblewrap` or "
    "`sudo pacman -S bubblewrap`); on macOS or Windows use Linux or WSL2. Check with `zhiyi doctor`."
)
_USERNS_FIX_EN = (
    "Allow unprivileged user namespaces (Ubuntu 24.04+: add a bwrap AppArmor profile or set "
    "`kernel.apparmor_restrict_unprivileged_userns=0`; Docker/Podman: `--cap-add=SYS_ADMIN` or `--privileged`), "
    "or run Zhiyi on host Linux/WSL2"
)
_USERNS_FIX_ZH = (
    "允許一般使用者建立 user namespace（Ubuntu 24.04+：加 bwrap 的 AppArmor profile，或設 "
    "`kernel.apparmor_restrict_unprivileged_userns=0`；Docker/Podman：加 `--cap-add=SYS_ADMIN` 或 `--privileged`），"
    "或改在主機 Linux/WSL2 上跑 Zhiyi"
)
_SEATBELT_IPC_DENY = (
    "(deny appleevent-send)",
    "(deny job-creation)",
    '(deny mach-lookup (global-name "com.apple.coreservices.launchservicesd") (global-name "com.apple.lsd.mapdb") (global-name "com.apple.lsd.modifydb") (global-name "com.apple.coreservices.appleevents"))',
    '(deny process-exec (literal "/usr/bin/open") (literal "/usr/bin/osascript") (literal "/bin/launchctl"))',
)


def select_backend_id(platform: str) -> str:
    if not isinstance(platform, str):
        return "none"
    norm = platform.strip().lower()
    if norm.startswith("linux"):
        return "bwrap"
    if norm == "darwin":
        return "seatbelt"
    return "none"


def filter_clean_env(environ: dict, extra: dict | None = None) -> dict:
    out: dict[str, str] = {}
    if isinstance(environ, dict):
        for k, v in environ.items():
            ks = str(k)
            if not _SECRET_RE.search(ks):
                out[ks] = str(v)
    if isinstance(extra, dict):
        for k, v in extra.items():
            out[str(k)] = str(v)
    return out


def sbpl_quote(path: str) -> str:
    if not isinstance(path, str) or path == "":
        raise ValueError("Sandbox path must be a non-empty string")
    if any(ch in path for ch in ("\x00", "\r", "\n")):
        raise ValueError(f"Unsafe control character in sandbox path: {path!r}")
    escaped = path.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _norm_posix(path: str) -> str:
    if not isinstance(path, str):
        return ""
    s = path.rstrip("/")
    return "/" if (path.startswith("/") and s == "") else s


def ancestor_dirs_under(root: str, target: str) -> list[str]:
    r = _norm_posix(root)
    t = _norm_posix(target)
    if r == "" or t == "" or t == r:
        return []
    prefix = "/" if r == "/" else r + "/"
    if not t.startswith(prefix):
        return []
    parts = t[len(prefix):].split("/")
    out = [r]
    cur = "" if r == "/" else r
    for part in parts[:-1]:
        cur = f"{cur}/{part}"
        out.append(cur)
    return out


def filter_tool_ro_roots(home: str, candidates: list[str]) -> list[str]:
    h = _norm_posix(home)
    h_prefix = "" if h in ("", "/") else h + "/"
    out: list[str] = []
    seen: set[str] = set()
    for item in candidates:
        c = _norm_posix(item)
        if c == "" or c == h or c in seen:
            continue
        if c.startswith("/opt/") or (h_prefix != "" and c.startswith(h_prefix)):
            seen.add(c)
            out.append(c)
    return out


def _setenv_args(clean_env_map: dict) -> list[str]:
    out: list[str] = []
    if isinstance(clean_env_map, dict):
        for k in sorted(clean_env_map.keys()):
            out.extend(["--setenv", str(k), str(clean_env_map[k])])
    return out


def _bwrap_mount_args(home: str, hide_paths: list[str], ro_roots: list[str], tmp_size: int) -> list[str]:
    args = [
        "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
        "--size", str(tmp_size), "--tmpfs", "/tmp", "--tmpfs", "/run", "--tmpfs", home,
    ]
    for p in hide_paths:
        args.extend(["--tmpfs", p])
    for r in ro_roots:
        args.extend(["--ro-bind", r, r])
    return args


def build_bwrap_args(
    folder: str,
    argv: list[str],
    home: str,
    clean_env_map: dict,
    hide_paths: list[str],
    ro_roots: list[str],
    limits: dict,
) -> list[str]:
    if not isinstance(folder, str) or not folder.strip():
        raise ValueError("folder must be a non-empty string")
    if not isinstance(home, str) or _norm_posix(home) in ("", "/"):
        raise ValueError("home must be a non-empty non-root path")
    if not isinstance(argv, list) or not argv or not isinstance(argv[0], str) or argv[0] == "" or not all(isinstance(x, str) for x in argv):
        raise ValueError("argv must be a non-empty list of strings")
    lim = limits if isinstance(limits, dict) else {}
    tmp_size = int(lim.get("tmp_size", 268435456))
    memory = int(lim.get("memory", 2147483648))
    file_size = int(lim.get("file_size", 52428800))
    return [
        "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
        *_setenv_args(clean_env_map),
        *_bwrap_mount_args(home, hide_paths, ro_roots, tmp_size),
        "--bind", folder, folder, "--chdir", folder,
        "prlimit", f"--as={memory}", f"--fsize={file_size}", "--", *argv,
    ]


def build_seatbelt_profile(
    folder: str,
    private_tmp: str,
    home: str,
    ro_roots: list[str],
    hide_read_paths: list[str],
) -> str:
    q_folder, q_tmp, q_home = sbpl_quote(folder), sbpl_quote(private_tmp), sbpl_quote(home)
    if _norm_posix(home) == "/":
        raise ValueError("home must not be root '/'")
    lines = [
        "(version 1)", "(allow default)", "(deny network*)", *_SEATBELT_IPC_DENY, "(deny file-write*)",
        f'(allow file-write* (subpath {q_folder}) (subpath {q_tmp}) (literal "/dev/null") (literal "/dev/zero") (literal "/dev/tty"))',
        f"(deny file-read* (subpath {q_home}))",
    ]
    ancestors: set[str] = set()
    for target in (folder, private_tmp, *ro_roots):
        lines.append(f"(allow file-read* (subpath {sbpl_quote(target)}))")
        ancestors.update(ancestor_dirs_under(home, target))
    for anc in sorted(ancestors):
        lines.append(f"(allow file-read-metadata (literal {sbpl_quote(anc)}))")
    for p in hide_read_paths:
        lines.append(f"(deny file-read-data (subpath {sbpl_quote(p)}))")
    return "\n".join(lines) + "\n"


def _backend_capabilities(backend_id: str) -> dict:
    if backend_id == "bwrap":
        return {"network_deny": True, "write_lock": True, "home_hide": True, "pid_isolation": True, "memory_limit": True}
    if backend_id == "seatbelt":
        return {"network_deny": True, "write_lock": True, "home_hide": True, "pid_isolation": False, "memory_limit": False}
    return {"network_deny": False, "write_lock": False, "home_hide": False, "pid_isolation": False, "memory_limit": False}


def _bwrap_status_messages(binary: str | None, probe_error: str | None) -> dict:
    if not binary:
        return {
            "detail_en": _BWRAP_MISSING_EN,
            "detail_zh": "找不到 bwrap（bubblewrap）— Linux 執行 KP2a/KP3/KP4 沙盒測試需要此工具",
            "fix_en": "Install bubblewrap (e.g. `sudo apt install bubblewrap` or `sudo pacman -S bubblewrap`)",
            "fix_zh": "請安裝 bubblewrap（如 `sudo apt install bubblewrap` 或 `sudo pacman -S bubblewrap`）",
        }
    if probe_error:
        return {
            "detail_en": f"{binary} found, but it cannot start a sandbox ({probe_error}); KP2a/KP3/KP4 will stop",
            "detail_zh": f"找到 {binary}，但開不了沙盒（{probe_error}）；KP2a/KP3/KP4 會停下",
            "fix_en": _USERNS_FIX_EN,
            "fix_zh": _USERNS_FIX_ZH,
        }
    return {"detail_en": f"bwrap ({binary})", "detail_zh": f"bwrap ({binary})", "fix_en": "", "fix_zh": ""}


def _seatbelt_status_messages(binary: str | None, probe_error: str | None) -> dict:
    if not binary:
        return {
            "detail_en": "sandbox-exec not found on macOS — required for sandboxed KP2a/KP3/KP4 execution",
            "detail_zh": "macOS 找不到 sandbox-exec — 執行 KP2a/KP3/KP4 沙盒測試需要此工具",
            "fix_en": "Ensure macOS `/usr/bin/sandbox-exec` is available, or run Zhiyi inside a Linux container",
            "fix_zh": "請確認 macOS `/usr/bin/sandbox-exec` 可用，或改在 Linux 容器內執行 Zhiyi",
        }
    if probe_error:
        return {
            "detail_en": f"{binary} found, but Seatbelt sandbox probe failed ({probe_error}); KP2a/KP3/KP4 will stop",
            "detail_zh": f"找到 {binary}，但 Seatbelt 沙盒探測失敗（{probe_error}）；KP2a/KP3/KP4 會停下",
            "fix_en": "Run outside nested macOS sandboxes or use a Linux container with bwrap",
            "fix_zh": "請避免在巢狀 macOS 沙盒內執行，或改用含 bwrap 的 Linux 容器",
        }
    return {"detail_en": f"seatbelt ({binary})", "detail_zh": f"seatbelt ({binary})", "fix_en": "", "fix_zh": ""}


def _status_messages(backend_id: str, binary: str | None, probe_error: str | None, platform: str) -> dict:
    if backend_id == "bwrap":
        return _bwrap_status_messages(binary, probe_error)
    if backend_id == "seatbelt":
        return _seatbelt_status_messages(binary, probe_error)
    return {
        "detail_en": f"Platform {platform}: no native sandbox backend yet (KP1/KP2/Board work cross-platform; KP2a/KP3/KP4 sandbox requires Linux/WSL2 or macOS)",
        "detail_zh": f"平台 {platform}：尚無原生沙盒後端（KP1/KP2/Board 跨平台可用，KP2a/KP3/KP4 沙盒需 Linux/WSL2 或 macOS）",
        "fix_en": "On Windows, run Zhiyi inside WSL2 (Linux with bubblewrap)",
        "fix_zh": "在 Windows 上請改於 WSL2（安裝 bubblewrap 的 Linux 環境）執行 Zhiyi",
    }


def classify_sandbox_status(backend_id: str, binary: str | None, probe_error: str | None, platform: str) -> dict:
    bin_clean = binary.strip() if (isinstance(binary, str) and binary.strip()) else None
    err = probe_error.strip() if (isinstance(probe_error, str) and probe_error.strip()) else None
    supported = backend_id in ("bwrap", "seatbelt")
    available = bool(supported and bin_clean and err is None)
    doctor_status = "INFO" if not supported else ("OK" if available else "FAIL")
    reason = None if available else (f"unsupported platform {platform}" if not supported else ("not found" if not bin_clean else err))
    msgs = _status_messages(backend_id, bin_clean, err, platform)
    return {
        "backend": backend_id,
        "supported_platform": supported,
        "available": available,
        "doctor_status": doctor_status,
        "capabilities": _backend_capabilities(backend_id),
        "binary": bin_clean,
        "reason": reason,
        **msgs,
    }
