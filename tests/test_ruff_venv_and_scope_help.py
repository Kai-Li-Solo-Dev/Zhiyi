"""Regression tests for venv symlink ruff resolution and `zhiyi help scope` subcommand usage."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from zhiyi import config as zhiyi_config


def test_find_ruff_uses_unresoved_venv_bin_before_symlink_target(tmp_path: Path, monkeypatch):
    fake_bin = tmp_path / "venv" / "bin"
    fake_bin.mkdir(parents=True)
    fake_ruff = fake_bin / "ruff"
    fake_ruff.write_text("#!/bin/sh\n", encoding="utf-8")
    fake_py = fake_bin / "python3"
    fake_py.symlink_to(Path(sys.executable).resolve())

    empty_cfg = tmp_path / "zhiyi.toml"
    empty_cfg.write_text("[zhiyi]\nlang = \"en\"\n", encoding="utf-8")
    monkeypatch.delenv("ZHIYI_RUFF", raising=False)
    monkeypatch.setenv("ZHIYI_CONFIG", str(empty_cfg))
    monkeypatch.setattr(zhiyi_config.shutil, "which", lambda name: None)
    monkeypatch.setattr(zhiyi_config.sys, "executable", str(fake_py))

    assert zhiyi_config.find_ruff(tmp_path) == str(fake_ruff)


def test_help_scope_lists_subcommands():
    env = {**os.environ, "ZHIYI_LANG": "en"}
    res = subprocess.run([sys.executable, "-m", "zhiyi", "help", "scope"], capture_output=True, text=True, env=env)
    assert res.returncode == 0
    for sub in ("set", "check", "show", "clear", "--allow", "--forbid"):
        assert sub in res.stdout
