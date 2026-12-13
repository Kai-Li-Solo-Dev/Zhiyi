"""Tests for single-task change-boundary guard (Brownfield / Scope-Locked Mode)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from zhiyi import init_product as zhiyi_init
from zhiyi import status_io
from zhiyi.guard import scope


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Tester",
        "GIT_AUTHOR_EMAIL": "tester@example.com",
        "GIT_COMMITTER_NAME": "Tester",
        "GIT_COMMITTER_EMAIL": "tester@example.com",
    }
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)


def _init_brownfield_repo(repo: Path) -> Path:
    repo.mkdir(parents=True, exist_ok=True)
    assert _git(repo, "init").returncode == 0
    (repo / "src" / "legacy").mkdir(parents=True)
    (repo / "src" / "sub").mkdir(parents=True)
    (repo / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "src" / "legacy" / "auth.py").write_text("secret = 1\n", encoding="utf-8")
    (repo / "src" / "sub" / "helper.py").write_text("h = 1\n", encoding="utf-8")
    assert _git(repo, "add", ".").returncode == 0
    assert _git(repo, "commit", "-m", "initial legacy repo").returncode == 0
    return repo


def test_glob_single_star_does_not_cross_slash_and_forbid_wins():
    assert scope.match_scope_pattern("src/app.py", "src/*.py")
    assert not scope.match_scope_pattern("src/legacy/auth.py", "src/*.py")
    assert not scope.match_scope_pattern("src/sub/helper.py", "src/*.py")

    assert scope.match_scope_pattern("units/sync_core/merge.py", "units/sync_core/**")
    assert scope.match_scope_pattern("units/sync_core/a/b/c.py", "units/sync_core/**")
    assert scope.match_scope_pattern("src/legacy/auth.py", "src/legacy/")

    res = scope.check_paths(
        ["units/sync_core/a.py", "src/app.py", "src/sub/helper.py", "src/legacy/auth.py"],
        allow=["units/sync_core/**", "src/*.py", "src/legacy/**"],
        forbid=["src/legacy/**"],
    )
    assert not res["ok"]
    assert res["forbidden"] == ["src/legacy/auth.py"]
    assert res["out_of_scope"] == ["src/sub/helper.py"]


def test_brownfield_repo_working_check_rename_and_clear_flag(tmp_path: Path):
    repo = _init_brownfield_repo(tmp_path / "legacy_app")
    scope.set_scope(allow=["units/new_feat/**", "src/*.py"], forbid=["src/legacy/**"], repo=repo)

    # In-scope edit passes without requiring product-guard.sqlite
    (repo / "units" / "new_feat").mkdir(parents=True)
    (repo / "units" / "new_feat" / "core.py").write_text("ok = True\n", encoding="utf-8")
    r_ok = scope.check_working_scope(repo)
    assert r_ok["ok"] is True

    # Out-of-scope nested edit fails (* does not cross /) and records FLAG
    (repo / "src" / "sub" / "helper.py").write_text("h = 2\n", encoding="utf-8")
    r_bad = scope.check_working_scope(repo)
    assert r_bad["ok"] is False
    assert "src/sub/helper.py" in r_bad["out_of_scope"]

    # Revert helper, then try rename smuggling from forbidden dir into allow dir
    assert _git(repo, "checkout", "--", "src/sub/helper.py").returncode == 0
    assert _git(repo, "mv", "src/legacy/auth.py", "units/new_feat/auth.py").returncode == 0
    r_ren = scope.check_working_scope(repo)
    assert r_ren["ok"] is False
    assert "src/legacy/auth.py" in r_ren["forbidden"]

    # Clearing the lock always leaves a visible [FLAG] event in alerts & status_io
    cleared = scope.clear_scope(reason="manual unlock test", repo=repo)
    assert cleared["cleared"] is True
    assert cleared["flagged"] is True
    alerts = scope.recent_alerts(repo)
    assert any(ev["action"] == "scope_clear" and ev["level"] == "FLAG" for ev in alerts)
    g_status, g_count, _ = status_io._guard_info(repo)
    assert g_status == "FLAG"
    assert g_count >= 1


def test_commit_hook_blocks_out_of_scope_and_notifies(tmp_path: Path, monkeypatch):
    prod = tmp_path / "guarded_app"
    zhiyi_init.init_product(str(prod))
    (prod / "src").mkdir(exist_ok=True)
    (prod / "src" / "allowed.py").write_text("a = 1\n", encoding="utf-8")
    (prod / "src" / "neighbor.py").write_text("b = 1\n", encoding="utf-8")
    assert _git(prod, "add", ".").returncode == 0
    assert _git(prod, "commit", "-m", "baseline").returncode == 0

    scope.set_scope(allow=["src/allowed.py"], forbid=["src/neighbor.py"], repo=prod)

    # In-scope commit succeeds
    (prod / "src" / "allowed.py").write_text("a = 2\n", encoding="utf-8")
    assert _git(prod, "add", "src/allowed.py").returncode == 0
    assert _git(prod, "commit", "-m", "in-scope edit").returncode == 0

    # Out-of-scope commit is blocked by reference-transaction hook
    (prod / "src" / "neighbor.py").write_text("b = 2\n", encoding="utf-8")
    assert _git(prod, "add", "src/neighbor.py").returncode == 0
    res = _git(prod, "commit", "-m", "sneaky neighbor edit")
    assert res.returncode != 0
    assert "[BLOCK]" in res.stderr
    assert "src/neighbor.py" in res.stderr

    # Verify BLOCK alert recorded and surfaced by status_io
    alerts = scope.recent_alerts(prod)
    assert any(ev["level"] == "BLOCK" and "src/neighbor.py" in ev["paths"] for ev in alerts)
    g_status, _, _ = status_io._guard_info(prod)
    assert g_status == "BLOCK"

    # Verify enforce_commit_scope triggers notify_user
    notified: list[tuple[str, str]] = []
    monkeypatch.setattr(scope, "notify_user", lambda title, msg: notified.append((title, msg)) or True)
    with pytest.raises(ValueError, match=r"\[BLOCK\]"):
        scope.enforce_commit_scope(["src/neighbor.py"], repo=prod)
    assert len(notified) == 1
    assert "BLOCK" in notified[0][0]


def test_worktree_scope_locks_are_isolated(tmp_path: Path):
    main_repo = _init_brownfield_repo(tmp_path / "wt_main")
    wt_dir = tmp_path / "wt_feature"
    assert _git(main_repo, "worktree", "add", "-b", "feat-x", str(wt_dir)).returncode == 0

    scope.set_scope(allow=["src/app.py"], repo=main_repo)
    scope.set_scope(allow=["units/feat_x/**"], repo=wt_dir)

    assert scope.scope_path(main_repo) != scope.scope_path(wt_dir)
    assert scope.load_scope(main_repo)["allow"] == ["src/app.py"]
    assert scope.load_scope(wt_dir)["allow"] == ["units/feat_x/**"]


def test_cli_scope_commands_end_to_end(tmp_path: Path):
    repo = _init_brownfield_repo(tmp_path / "cli_scope_repo")
    env = {**os.environ, "ZHIYI_NO_NOTIFY": "1", "ZHIYI_LANG": "en"}

    def _run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "zhiyi", "scope", *args],
            capture_output=True, text=True, env=env,
        )

    r_set = _run("set", "--allow", "src/app.py", "--forbid", "src/legacy/**", "--repo", str(repo), "--json")
    assert r_set.returncode == 0, r_set.stderr
    assert json.loads(r_set.stdout)["allow"] == ["src/app.py"]

    r_show = _run("show", "--repo", str(repo), "--json")
    assert r_show.returncode == 0
    assert json.loads(r_show.stdout)["active"] is True

    (repo / "src" / "legacy" / "auth.py").write_text("secret = 2\n", encoding="utf-8")
    r_chk = _run("check", "--repo", str(repo))
    assert r_chk.returncode != 0
    assert "src/legacy/auth.py" in r_chk.stderr

    r_clr = _run("clear", "--reason", "done", "--repo", str(repo), "--json")
    assert r_clr.returncode == 0
    assert json.loads(r_clr.stdout)["flagged"] is True
