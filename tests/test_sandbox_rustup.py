"""The exam sandbox hides the home folder. A rustup-installed rustc (~/.cargo/bin/rustc) is only a proxy; the real
compiler lives in RUSTUP_HOME (default ~/.rustup), which must be bound back read-only. Found in #30: every Rust
exam failed inside the sandbox on GitHub CI with "run 'rustup default stable'"."""
from __future__ import annotations

import shutil
import sys
import time

import pytest

from zhiyi.sandbox import agent_entry


def test_rustup_home_is_bound_read_only(tmp_path, monkeypatch):
    rustup_home = tmp_path / "rustup"
    rustup_home.mkdir()
    monkeypatch.setenv("RUSTUP_HOME", str(rustup_home))
    real_which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: "/fake/bin/rustc" if name == "rustc" else real_which(name, *a, **k))
    assert agent_entry.rustup_home_args() == ["--ro-bind", str(rustup_home), str(rustup_home)]
    args = agent_entry.box_args(tmp_path / "work", "true")
    path = str(rustup_home)
    binds = [i for i in range(len(args) - 2) if args[i:i + 3] == ["--ro-bind", path, path]]
    assert binds, args
    hide_home = max(i for i in range(len(args) - 1) if args[i:i + 2] == ["--tmpfs", str(agent_entry.HOME)])
    assert binds[0] > hide_home   # bound after the home folder is hidden, so it is visible


def test_no_bind_without_rustup_home(tmp_path, monkeypatch):
    monkeypatch.setenv("RUSTUP_HOME", str(tmp_path / "missing"))
    assert agent_entry.rustup_home_args() == []


from zhiyi.sandbox import backend as _sandbox_backend


@pytest.mark.skipif(not _sandbox_backend.is_available() or shutil.which("rustc") is None,
                    reason="needs sandbox backend and rustc")
def test_rustc_runs_inside_the_sandbox():
    folder = agent_entry.workspace(f"test-rustc-{int(time.time() * 1000) % 100000000}")
    try:
        printed, _ = agent_entry.execute_bash("rustc --version", folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    assert printed.strip().startswith("rustc "), printed
