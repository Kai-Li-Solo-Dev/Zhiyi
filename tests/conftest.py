"""Test-session setup shared by every test in tests/.

Zhiyi writes run records (stages, usage logs, function lists) to a data directory taken from
ZHIYI_DATA_DIR, zhiyi.toml or a local 外面.json. A fresh clone has none of these, so a plain
`pytest` used to fail in tests that need a data directory (CI only passed because it set
ZHIYI_DATA_DIR by hand).

So every test session gets its own throwaway data directory, set before collection (some modules
read the data directory at import time), and removed afterwards. Tests that need a specific directory still set their own
with monkeypatch or a subprocess env, which takes precedence inside that test.
"""
from __future__ import annotations

import os
import shutil
import tempfile

_SESSION_DATA_DIR: str | None = None


def pytest_configure(config) -> None:
    global _SESSION_DATA_DIR
    _SESSION_DATA_DIR = tempfile.mkdtemp(prefix="zhiyi_test_data_")
    os.environ["ZHIYI_DATA_DIR"] = _SESSION_DATA_DIR


def pytest_unconfigure(config) -> None:
    if _SESSION_DATA_DIR:
        shutil.rmtree(_SESSION_DATA_DIR, ignore_errors=True)
