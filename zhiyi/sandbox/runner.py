"""Fail-closed pure-Python sandbox subprocess runner with process-group reaping."""

import os
import signal
import subprocess
from typing import Any

from zhiyi.sandbox.backend import probe_sandbox_backend

_SAFE_ENV_KEYS: tuple[str, ...] = ("PATH", "LANG", "LC_ALL", "TERM")
_DEFAULT_PATH: str = "/usr/local/bin:/usr/bin:/bin"


class SandboxError(RuntimeError):
    """Raised when sandbox execution is denied or cannot be started safely."""


def _validate_argv(argv: Any) -> list[str]:
    if not isinstance(argv, list) or not argv:
        raise ValueError("argv must be a non-empty list of strings")
    if any(type(item) is not str for item in argv):
        raise ValueError("argv items must all be strings")
    if not argv[0].strip():
        raise ValueError("argv[0] must be a non-empty executable name")
    return list(argv)


def _build_clean_env(extra_env: dict[str, str] | None) -> dict[str, str]:
    env = {k: os.environ[k] for k in _SAFE_ENV_KEYS if k in os.environ}
    env.setdefault("PATH", _DEFAULT_PATH)
    env["TMPDIR"] = "/tmp"
    if extra_env is not None:
        if not isinstance(extra_env, dict):
            raise ValueError("extra_env must be a dict of strings")
        for key, val in extra_env.items():
            if type(key) is not str or type(val) is not str:
                raise ValueError("extra_env keys and values must be strings")
            env[key] = val
    return env


def _seatbelt_profile(resolved_cwd: str) -> str:
    escaped = resolved_cwd.replace("\\", "\\\\").replace('"', '\\"')
    return (
        "(version 1)"
        "(allow default)"
        "(deny network*)"
        "(deny file-write*)"
        f'(allow file-write* (subpath "{escaped}") '
        '(subpath "/tmp") (subpath "/private/tmp"))'
    )


def _is_subpath(child: str, parent: str) -> bool:
    if parent == "/":
        return child.startswith("/")
    return child == parent or child.startswith(parent + os.sep)


def _wrap_bwrap(
    argv: list[str], resolved_cwd: str, env: dict[str, str]
) -> list[str]:
    cmd = ["bwrap", "--unshare-net", "--ro-bind", "/", "/"]
    home = os.environ.get("HOME", "")
    resolved_home = os.path.realpath(home) if home and os.path.isdir(home) else ""
    tmp_after = _is_subpath("/tmp", resolved_cwd) and resolved_cwd != "/tmp"
    home_after = bool(resolved_home and resolved_home != "/" and _is_subpath(resolved_home, resolved_cwd) and resolved_cwd != resolved_home)
    if not tmp_after:
        cmd.extend(["--tmpfs", "/tmp"])
    if resolved_home and resolved_home != "/" and not home_after:
        cmd.extend(["--tmpfs", resolved_home])
    cmd.extend(["--bind", resolved_cwd, resolved_cwd])
    if tmp_after:
        cmd.extend(["--tmpfs", "/tmp"])
    if home_after:
        cmd.extend(["--tmpfs", resolved_home])
    cmd.extend(["--chdir", resolved_cwd, "--die-with-parent", "--clearenv"])
    for key, val in sorted(env.items()):
        cmd.extend(["--setenv", key, val])
    cmd.append("--")
    cmd.extend(argv)
    return cmd


def _wrap_command(
    argv: list[str],
    resolved_cwd: str,
    backend: str,
    env: dict[str, str],
) -> list[str]:
    if backend == "bwrap":
        return _wrap_bwrap(argv, resolved_cwd, env)
    if backend == "seatbelt":
        return ["sandbox-exec", "-p", _seatbelt_profile(resolved_cwd), *argv]
    return argv


def _signal_group(pid: int, sig: int) -> None:
    try:
        if hasattr(os, "killpg"):
            os.killpg(pid, sig)
        else:
            os.kill(pid, sig)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def _reap_process_group(proc: subprocess.Popen[bytes]) -> tuple[bytes, bytes]:
    _signal_group(proc.pid, signal.SIGTERM)
    try:
        out, err = proc.communicate(timeout=1.0)
        return (out or b"", err or b"")
    except subprocess.TimeoutExpired:
        _signal_group(proc.pid, signal.SIGKILL)
        out, err = proc.communicate()
        return (out or b"", err or b"")


def _truncate_decode(raw: bytes, max_bytes: int) -> tuple[str, bool]:
    if len(raw) > max_bytes:
        return (raw[:max_bytes].decode("utf-8", errors="replace"), True)
    return (raw.decode("utf-8", errors="replace"), False)


def _resolve_execution_backend(
    probe: dict[str, Any], allow_host: bool
) -> str:
    if probe.get("allowed"):
        backend = str(probe.get("backend", "none"))
        if backend in ("bwrap", "seatbelt"):
            return backend
    if allow_host:
        return "host"
    reason = str(probe.get("policy", {}).get("reason", "")).strip()
    msg = reason or "Sandbox probe denied execution (fail-closed)"
    raise SandboxError(msg)


def _run_process(
    cmd: list[str],
    resolved_cwd: str,
    env: dict[str, str],
    timeout_s: float,
) -> tuple[int, bytes, bytes, bool]:
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=resolved_cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except OSError as exc:
        raise SandboxError(f"Failed to start sandboxed step: {exc}") from exc
    timed_out = False
    try:
        raw_out, raw_err = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        raw_out, raw_err = _reap_process_group(proc)
    rc = proc.returncode if proc.returncode is not None else -1
    return (rc, raw_out or b"", raw_err or b"", timed_out)


def exec_step(
    argv: list[str],
    cwd: str,
    timeout_s: float = 30.0,
    max_output_bytes: int = 262144,
    extra_env: dict[str, str] | None = None,
    allow_host_for_trusted_probe: bool = False,
    probe: dict[str, Any] | None = None,
) -> dict[str, Any]:
    clean_argv = _validate_argv(argv)
    if type(cwd) is not str or not cwd.strip():
        raise ValueError("cwd must be a non-empty string")
    if timeout_s <= 0 or max_output_bytes < 0:
        raise ValueError("timeout_s must be > 0 and max_output_bytes >= 0")
    active_probe = probe if probe is not None else probe_sandbox_backend()
    backend = _resolve_execution_backend(
        active_probe, allow_host_for_trusted_probe
    )
    resolved_cwd = os.path.abspath(cwd)
    env = _build_clean_env(extra_env)
    cmd = _wrap_command(clean_argv, resolved_cwd, backend, env)
    rc, raw_out, raw_err, timed_out = _run_process(
        cmd, resolved_cwd, env, timeout_s
    )
    stdout_text, out_trunc = _truncate_decode(raw_out, max_output_bytes)
    stderr_text, err_trunc = _truncate_decode(raw_err, max_output_bytes)
    return {
        "ok": (not timed_out) and rc == 0,
        "returncode": rc,
        "stdout": stdout_text,
        "stderr": stderr_text,
        "timed_out": timed_out,
        "truncated": out_trunc or err_trunc,
        "backend": backend,
    }
