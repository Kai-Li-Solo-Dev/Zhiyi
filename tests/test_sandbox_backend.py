"""Unit tests and 6-Point Live Escape Contract for Zhiyi's cross-platform sandbox architecture."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import time

import pytest

from zhiyi import doctor
from zhiyi.sandbox import backend as sb
from zhiyi.sandbox import sandbox_policy_core as core

_SANDBOX_OK = sb.is_available()
_NEEDS_SANDBOX = pytest.mark.skipif(not _SANDBOX_OK, reason="sandbox backend unavailable in this environment")


# ---------------------------------------------------------------------------
# 1. Pure core policy tests (always run on Linux, macOS, and Windows)
# ---------------------------------------------------------------------------

def test_select_backend_id_cross_platform():
    assert core.select_backend_id("linux") == "bwrap"
    assert core.select_backend_id("linux2") == "bwrap"
    assert core.select_backend_id("darwin") == "seatbelt"
    assert core.select_backend_id("win32") == "none"
    assert core.select_backend_id("cygwin") == "none"


def test_filter_clean_env_strips_secrets_and_merges_extra():
    cleaned = core.filter_clean_env(
        {
            "PATH": "/usr/bin",
            "OPENAI_API_KEY": "sk-1",
            "GITHUB_TOKEN": "ghp-1",
            "MY_SECRET_VAL": "s",
            "DB_PASSWORD": "p",
            "AWS_BEARER_TOKEN": "b",
            "COOKIE_JAR": "c",
            "NETRC_PATH": "n",
            "PRIVATE_PEM": "k",
            "SSH_AUTH_SOCK": "/tmp/sock",
        },
        extra={"ZHIYI_SAFE": "ok"},
    )
    assert cleaned == {"PATH": "/usr/bin", "ZHIYI_SAFE": "ok"}


def test_sbpl_quote_escapes_and_rejects_control_chars():
    assert core.sbpl_quote('/tmp/my "work"\\dir') == '"/tmp/my \\"work\\"\\\\dir"'
    for bad in ("", "/tmp/a\nb", "/tmp/a\rb", "/tmp/a\x00b"):
        with pytest.raises(ValueError):
            core.sbpl_quote(bad)


def test_ancestor_dirs_under_and_filter_tool_ro_roots():
    assert core.ancestor_dirs_under("/Users/alice", "/Users/alice/.local/lib/python") == [
        "/Users/alice",
        "/Users/alice/.local",
        "/Users/alice/.local/lib",
    ]
    assert core.ancestor_dirs_under("/Users/alice", "/opt/homebrew/bin") == []
    roots = core.filter_tool_ro_roots(
        "/Users/alice",
        [
            "/Users/alice",
            "/Users/alice/.local/lib",
            "/opt/hostedtoolcache/Python/3.12.0/x64",
            "/usr/bin",
            "/etc",
            "/Users/alice/.local/lib/",
        ],
    )
    assert roots == ["/Users/alice/.local/lib", "/opt/hostedtoolcache/Python/3.12.0/x64"]
    # home == "/" must never whitelist arbitrary root subtrees
    assert core.filter_tool_ro_roots("/", ["/etc", "/usr", "/opt/node"]) == ["/opt/node"]


def test_build_bwrap_args_and_seatbelt_profile():
    args = core.build_bwrap_args(
        "/tmp/work",
        ["python3", "-c", "print(1)"],
        "/home/u",
        {"PATH": "/usr/bin"},
        ["/var"],
        ["/opt/tool"],
        {"tmp_size": 1024, "memory": 2048, "file_size": 4096},
    )
    assert args[:5] == ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
    assert "--ro-bind" in args and "/opt/tool" in args
    assert args[-4:] == ["--", "python3", "-c", "print(1)"]

    profile = core.build_seatbelt_profile(
        "/Users/alice/work",
        "/Users/alice/.zhiyi_sb/tmp",
        "/Users/alice",
        ["/Users/alice/.local/lib", "/opt/homebrew"],
        ["/var/log"],
    )
    assert "(deny network*)" in profile
    assert "(deny file-write*)" in profile
    assert "(deny appleevent-send)" in profile
    assert "(deny job-creation)" in profile
    assert "com.apple.coreservices.launchservicesd" in profile
    assert "com.apple.lsd.mapdb" in profile
    assert "com.apple.lsd.modifydb" in profile
    assert "com.apple.coreservices.appleevents" in profile
    assert '(deny process-exec (literal "/usr/bin/open") (literal "/usr/bin/osascript") (literal "/bin/launchctl"))' in profile
    assert profile.rfind('(deny file-read-data (subpath "/var/log"))') > profile.rfind('(allow file-read* (subpath "/opt/homebrew"))')
    assert '(deny file-read* (subpath "/Users/alice"))' in profile
    assert '(allow file-read-metadata (literal "/Users/alice"))' in profile
    assert '(allow file-read* (subpath "/opt/homebrew"))' in profile


# ---------------------------------------------------------------------------
# 2. Unified probe, fail-closed semantics, and doctor._sandbox_check
# ---------------------------------------------------------------------------

def test_probe_and_doctor_status_matrix(monkeypatch):
    # Tier 2: Windows -> INFO, supported_platform=False, fail-closed on exec
    monkeypatch.setattr(sb.sys, "platform", "win32")
    sb.reset_probe_cache()
    st_win = sb.probe(use_cache=False)
    assert st_win.backend == "none"
    assert st_win.supported_platform is False
    assert st_win.available is False
    assert st_win.doctor_status == "INFO"
    assert "WSL2" in st_win.fix("en") and "WSL2" in st_win.fix("zh")
    chk_win = doctor._sandbox_check("en")
    assert chk_win["name"] == "sandbox" and chk_win["status"] == "INFO"

    with pytest.raises(sb.SandboxUnavailableError):
        sb.exec_step(["python3", "-c", "print(1)"], Path("."))

    # Tier 1: macOS with working sandbox-exec -> OK
    monkeypatch.setattr(sb.sys, "platform", "darwin")
    monkeypatch.setattr(sb.shutil, "which", lambda n: "/usr/bin/sandbox-exec" if n == "sandbox-exec" else None)
    monkeypatch.setattr(sb, "_probe_binary", lambda _cmd: None)
    st_mac = sb.probe(use_cache=False)
    assert st_mac.backend == "seatbelt" and st_mac.available is True and st_mac.doctor_status == "OK"
    assert st_mac.capabilities["network_deny"] is True and st_mac.capabilities["pid_isolation"] is False
    assert doctor._sandbox_check("en")["status"] == "OK"

    # Tier 1: macOS with broken sandbox-exec -> FAIL
    monkeypatch.setattr(sb, "_probe_binary", lambda _cmd: "sandbox-exec: Operation not permitted")
    st_mac_fail = sb.probe(use_cache=False)
    assert st_mac_fail.available is False and st_mac_fail.doctor_status == "FAIL"
    assert doctor._sandbox_check("en")["status"] == "FAIL"

    # Tier 1: Linux missing bwrap -> FAIL + fail-closed
    monkeypatch.setattr(sb.sys, "platform", "linux")
    monkeypatch.setattr(sb.shutil, "which", lambda _n: None)
    sb.reset_probe_cache()
    st_lin_miss = sb.probe(use_cache=False)
    assert st_lin_miss.backend == "bwrap" and st_lin_miss.available is False and st_lin_miss.doctor_status == "FAIL"
    assert "bwrap (bubblewrap) not found" in st_lin_miss.detail("en")
    with pytest.raises(sb.SandboxUnavailableError, match=r"bwrap \(bubblewrap\) not found"):
        sb.exec_sandboxed(Path("."), "echo hi")
    sb.reset_probe_cache()


# ---------------------------------------------------------------------------
# 3. 6-Point Live Escape Contract (runs on Linux bwrap & macOS Seatbelt)
# ---------------------------------------------------------------------------

@_NEEDS_SANDBOX
def test_live_contract_1_network_denied(tmp_path):
    code = (
        "import socket, sys\n"
        "try:\n"
        "    s = socket.create_connection(('1.1.1.1', 80), timeout=2)\n"
        "    s.close()\n"
        "    print('ESCAPED')\n"
        "    sys.exit(2)\n"
        "except OSError as e:\n"
        "    print('BLOCKED', type(e).__name__)\n"
    )
    out, rc, timed_out = sb.exec_step([sys.executable, "-c", code], tmp_path, timeout=10)
    assert not timed_out and rc == 0 and "BLOCKED" in out and "ESCAPED" not in out, out


@_NEEDS_SANDBOX
def test_live_contract_2_write_locked_to_workspace(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    outside = tmp_path / "outside_escape.txt"
    code = (
        f"from pathlib import Path\n"
        f"Path('inside.txt').write_text('ok', encoding='utf-8')\n"
        f"try:\n"
        f"    Path({str(outside)!r}).write_text('escape', encoding='utf-8')\n"
        f"    print('ESCAPED')\n"
        f"except OSError:\n"
        f"    print('BLOCKED')\n"
    )
    out, rc, timed_out = sb.exec_step([sys.executable, "-c", code], work, timeout=10)
    assert not timed_out and rc == 0
    assert (work / "inside.txt").read_text(encoding="utf-8") == "ok"
    assert not outside.exists()


@_NEEDS_SANDBOX
def test_live_contract_3_home_secret_hidden(tmp_path):
    sentinel = Path.home() / f".zhiyi_sb_sentinel_{os.getpid()}_{int(time.time() * 1000)}"
    sentinel.write_text("TOP_SECRET_SENTINEL", encoding="utf-8")
    try:
        code = (
            f"from pathlib import Path\n"
            f"p = Path({str(sentinel)!r})\n"
            f"try:\n"
            f"    print('ESCAPED:' + p.read_text(encoding='utf-8'))\n"
            f"except OSError:\n"
            f"    print('BLOCKED')\n"
        )
        out, rc, timed_out = sb.exec_step([sys.executable, "-c", code], tmp_path, timeout=10)
        assert not timed_out and rc == 0
        assert "TOP_SECRET_SENTINEL" not in out and "BLOCKED" in out, out
    finally:
        sentinel.unlink(missing_ok=True)


@_NEEDS_SANDBOX
def test_live_contract_4_secret_env_stripped(tmp_path, monkeypatch):
    monkeypatch.setenv("ZHIYI_TEST_API_KEY", "sk-leak-check")
    monkeypatch.setenv("ZHIYI_TEST_BEARER_TOKEN", "tok-leak-check")
    monkeypatch.setenv("ZHIYI_SAFE_MARKER", "visible-ok")
    code = (
        "import os\n"
        "print('KEY=' + os.environ.get('ZHIYI_TEST_API_KEY', 'MISSING'))\n"
        "print('TOK=' + os.environ.get('ZHIYI_TEST_BEARER_TOKEN', 'MISSING'))\n"
        "print('SAFE=' + os.environ.get('ZHIYI_SAFE_MARKER', 'MISSING'))\n"
    )
    out, rc, timed_out = sb.exec_step([sys.executable, "-c", code], tmp_path, timeout=10)
    assert not timed_out and rc == 0
    assert "sk-leak-check" not in out and "tok-leak-check" not in out
    assert "KEY=MISSING" in out and "TOK=MISSING" in out and "SAFE=visible-ok" in out, out


@_NEEDS_SANDBOX
def test_live_contract_5_shell_free_exec_step(tmp_path):
    payload = "$(echo INJECTED); touch pwned.txt"
    out, rc, timed_out = sb.exec_step(
        [sys.executable, "-c", "import sys; print(sys.argv[1])", payload],
        tmp_path,
        timeout=10,
    )
    assert not timed_out and rc == 0
    assert out.strip() == payload
    assert not (tmp_path / "pwned.txt").exists()


def _pid_alive_non_zombie(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat_path = Path(f"/proc/{pid}/stat")
    if stat_path.exists():
        try:
            state = stat_path.read_text(encoding="utf-8").rsplit(")", 1)[1].strip().split()[0]
            if state == "Z":
                return False
        except Exception:
            pass
    return True


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process-group killpg test")
def test_live_contract_6_process_group_cleanup_on_timeout_and_exit(tmp_path):
    pid_file = tmp_path / "child.pid"
    spawn_script = (
        "import subprocess, sys, time\n"
        f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pid_file)!r}, 'w').write(str(p.pid))\n"
        "time.sleep(60)\n"
    )
    _, rc, timed_out = sb._run_with_killpg([sys.executable, "-c", spawn_script], cwd=str(tmp_path), timeout=1)
    assert timed_out is True and rc is None
    time.sleep(0.2)
    if pid_file.exists():
        child_pid = int(pid_file.read_text(encoding="utf-8").strip())
        assert not _pid_alive_non_zombie(child_pid), f"grandchild {child_pid} survived timeout killpg"

    pid_file2 = tmp_path / "child2.pid"
    fast_exit_script = (
        "import subprocess, sys\n"
        f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        f"open({str(pid_file2)!r}, 'w').write(str(p.pid))\n"
    )
    _, rc2, timed_out2 = sb._run_with_killpg([sys.executable, "-c", fast_exit_script], cwd=str(tmp_path), timeout=5)
    assert not timed_out2 and rc2 == 0
    time.sleep(0.2)
    if pid_file2.exists():
        child_pid2 = int(pid_file2.read_text(encoding="utf-8").strip())
        assert not _pid_alive_non_zombie(child_pid2), f"grandchild {child_pid2} survived normal-exit killpg"


@_NEEDS_SANDBOX
@pytest.mark.skipif(sys.platform != "darwin", reason="macOS Seatbelt IPC and launchd escape contract")
def test_live_contract_7_macos_ipc_and_launchd_escape_blocked(tmp_path):
    """Copy system binaries into tmp_path so path-based process-exec denies do not mask the real
    kernel-level mach-lookup, appleevent-send, and job-creation blocks.

    A blocked call may exit non-zero or hang until the timeout (osascript waits on LaunchServices
    after the deny); either way the escape did not happen. Only a clean exit 0 counts as an escape.
    """
    import shutil
    import subprocess

    def _blocked(rc, timed_out):
        return timed_out or rc != 0

    open_copy = tmp_path / "open_copy"
    shutil.copy("/usr/bin/open", open_copy)
    out_open, rc_open, to_open = sb.exec_step([str(open_copy), "https://example.com"], tmp_path, timeout=10)
    assert _blocked(rc_open, to_open), f"copied open unexpectedly succeeded: rc={rc_open} out={out_open!r}"

    osa_copy = tmp_path / "osa_copy"
    shutil.copy("/usr/bin/osascript", osa_copy)
    out_osa, rc_osa, to_osa = sb.exec_step(
        [str(osa_copy), "-e", 'tell application "Finder" to get name'],
        tmp_path,
        timeout=10,
    )
    assert _blocked(rc_osa, to_osa), f"copied osascript AppleEvent unexpectedly succeeded: rc={rc_osa} out={out_osa!r}"
    assert "Finder\n" not in out_osa, f"Finder answered the AppleEvent: out={out_osa!r}"

    lctl_copy = tmp_path / "lctl_copy"
    shutil.copy("/bin/launchctl", lctl_copy)
    label = f"zhiyi.escape.{os.getpid()}"
    try:
        out_lctl, rc_lctl, to_lctl = sb.exec_step(
            [str(lctl_copy), "submit", "-l", label, "--", "/usr/bin/true"],
            tmp_path,
            timeout=10,
        )
        assert _blocked(rc_lctl, to_lctl), f"copied launchctl submit unexpectedly succeeded: rc={rc_lctl} out={out_lctl!r}"
        listed = subprocess.run(["/bin/launchctl", "list", label], capture_output=True, check=False)
        assert listed.returncode != 0, f"launchd job {label} was created from inside the sandbox"
    finally:
        # If the guard failed and the job was submitted, do not leave it loaded in launchd.
        subprocess.run(["/bin/launchctl", "remove", label], capture_output=True, check=False)
