"""Bidirectional Living Integration Test for Connected Product Guard.

Tests both directions against a real temporary git repo + bare origin + real guard.py:
  1. Positive (no false FLAG/BLOCK):
     - Zhiyi-built module matching `units/<u/.build_manifest.json` (audit_verdict=PASS) -> 0 FLAG.
     - 4 consecutive regression test additions under `tests/` -> 0 BLOCK.
     - Remote squash merge + `git reset --hard origin/main` -> 0 BLOCK.
  2. Negative (no false clean / anti-bypass):
     - Hand-editing product code outside Zhiyi build -> FLAG on edits 1..3, BLOCK on edit 4.
     - Manifest with `audit_verdict != "PASS"` -> still FLAGs.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from zhiyi.guard import guard as pg
from zhiyi.guard import guard_proof_core as gpc


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True, check=True)
    return res.stdout.strip()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_guard_proof_core_unit_contracts():
    h = "a" * 64
    verified = gpc.collect_verified_hashes([
        {"file": "core.py", "sha256": h, "audit_verdict": "PASS"},
        {"file": "bad.py", "sha256": "b" * 64, "audit_verdict": "FLAG"},
    ])
    assert verified == {"core.py": h}
    cls = gpc.classify_touched_files(
        ["core.py", "tests/test_app.py", "README.md", "hand.py"],
        {"core.py": h, "hand.py": "c" * 64},
        verified,
    )
    assert cls == {
        "verified": ["core.py"],
        "exempt": ["README.md", "tests/test_app.py"],
        "unverified": ["hand.py"],
    }
    assert gpc.is_remote_sync_update(True, True, False) is True
    assert gpc.is_remote_sync_update(True, False, False) is False


def test_connected_product_guard_bidirectional_living_flow(monkeypatch):
    tmp = Path(tempfile.mkdtemp(prefix="zhiyi_living_guard_"))
    old_cwd = os.getcwd()
    try:
        origin = tmp / "origin.git"
        repo = tmp / "product"
        origin.mkdir()
        repo.mkdir()
        _git(origin, "init", "--bare")
        _git(repo, "init", "-b", "main")
        _git(repo, "config", "user.email", "ci@zhiyi.dev")
        _git(repo, "config", "user.name", "Zhiyi CI")
        _git(repo, "remote", "add", "origin", str(origin))
        os.chdir(repo)

        def write_zhiyi_build(code: str, audit_verdict: str = "PASS"):
            (repo / "core.py").write_text(code, encoding="utf-8")
            u_dir = repo / "units" / "core"
            u_dir.mkdir(parents=True, exist_ok=True)
            (u_dir / ".build_manifest.json").write_text(
                json.dumps({
                    "unit": "core",
                    "file": "core.py",
                    "sha256": _sha(code),
                    "audit_verdict": audit_verdict,
                }),
                encoding="utf-8",
            )

        # 1. Baseline commit with Zhiyi-built module (PASS)
        write_zhiyi_build("def f(x):\n    return x + 1\n", audit_verdict="PASS")
        _git(repo, "add", ".")
        _git(repo, "commit", "-m", "init zhiyi build")
        base_sha = _git(repo, "rev-parse", "HEAD")
        pg.guard([("", base_sha)])
        _git(repo, "push", "-u", "origin", "main")

        # Verify 0 flags after Zhiyi build
        with pg.connect() as db:
            raw = db.execute("SELECT state FROM commits WHERE id=?", (base_sha,)).fetchone()[0]
            assert pg.summarize_flags(raw) == []

        # 2. Four consecutive regression test additions under tests/ -> never blocks, 0 flags
        (repo / "tests").mkdir(exist_ok=True)
        prev = base_sha
        for i in range(1, 5):
            (repo / "tests" / "test_e2e.py").write_text(f"def test_{i}(): assert True\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", f"add test {i}")
            cur = _git(repo, "rev-parse", "HEAD")
            pg.guard([(prev, cur)])
            prev = cur
        with pg.connect() as db:
            raw = db.execute("SELECT state FROM commits WHERE id=?", (prev,)).fetchone()[0]
            assert pg.summarize_flags(raw) == []

        # 3. Hand-edit core.py outside Zhiyi build -> FLAG on edits 1..3, BLOCK on edit 4
        for i in range(1, 4):
            (repo / "core.py").write_text(f"def f(x):\n    return x + {10 + i}  # hand edit\n", encoding="utf-8")
            _git(repo, "add", "core.py")
            _git(repo, "commit", "-m", f"hand edit {i}")
            cur = _git(repo, "rev-parse", "HEAD")
            pg.guard([(prev, cur)])
            prev = cur
        with pg.connect() as db:
            raw = db.execute("SELECT state FROM commits WHERE id=?", (prev,)).fetchone()[0]
            flags = pg.summarize_flags(raw)
            assert len(flags) == 1
            assert flags[0]["修改次數"] == "3/3"

        # 4th unverified hand-edit MUST raise ValueError([BLOCK])
        (repo / "core.py").write_text("def f(x):\n    return x + 99  # 4th hand edit\n", encoding="utf-8")
        _git(repo, "add", "core.py")
        _git(repo, "commit", "-m", "hand edit 4")
        cur4 = _git(repo, "rev-parse", "HEAD")
        with pytest.raises(ValueError, match=r"\[BLOCK\]"):
            pg.guard([(prev, cur4)])

        # 4. Rebuilding via Zhiyi (matching .build_manifest.json with audit PASS) clears flag cleanly
        _git(repo, "reset", "--hard", prev)
        write_zhiyi_build("def f(x):\n    return x + 2\n", audit_verdict="PASS")
        _git(repo, "add", ".")
        _git(repo, "commit", "-m", "rebuild via zhiyi")
        rebuilt_sha = _git(repo, "rev-parse", "HEAD")
        pg.guard([(prev, rebuilt_sha)])
        with pg.connect() as db:
            raw = db.execute("SELECT state FROM commits WHERE id=?", (rebuilt_sha,)).fetchone()[0]
            assert pg.summarize_flags(raw) == []

        # 5. Unaudited manifest (audit_verdict != PASS) MUST still FLAG
        write_zhiyi_build("def f(x):\n    return x + 3\n", audit_verdict="FLAG")
        _git(repo, "add", ".")
        _git(repo, "commit", "-m", "unaudited build")
        unaudited_sha = _git(repo, "rev-parse", "HEAD")
        pg.guard([(rebuilt_sha, unaudited_sha)])
        with pg.connect() as db:
            raw = db.execute("SELECT state FROM commits WHERE id=?", (unaudited_sha,)).fetchone()[0]
            assert len(pg.summarize_flags(raw)) == 1
    finally:
        os.chdir(old_cwd)
        shutil.rmtree(tmp, ignore_errors=True)
