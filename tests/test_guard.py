import json
import os
import re
import shlex
from pathlib import Path
import subprocess
import sys

import pytest

GUARD = (Path(__file__).resolve().parents[1] / "zhiyi" / "guard" / "guard.py")   # moved in #15
HAN = re.compile(r"[一-鿿]")


@pytest.fixture(autouse=True)
def _zh_tw(monkeypatch):
    """The tests in this file check the Chinese wording (zh-TW), which must stay word for word;
    the guard and its Git hook inherit ZHIYI_LANG. English is checked in the tests marked `en`."""
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")


def _install_ref_tx_hook(repo: Path) -> None:
    """Install universal .git/hooks/reference-transaction hook (works on all Git 2.28+ versions)."""
    hook = repo / ".git" / "hooks" / "reference-transaction"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(
        f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(GUARD))} hook \"$@\"\n",
        encoding="utf-8",
    )
    os.chmod(hook, 0o755)


def test_direct_git_changes_keep_lineage_and_require_scoped_review(tmp_path):
    repo = tmp_path / "product"
    repo.mkdir()

    def run(*cmd, ok=True):
        result = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if ok:
            assert result.returncode == 0, result.stderr
        else:
            assert result.returncode != 0
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    _install_ref_tx_hook(repo)
    run("git", "config", "productGuard.core", "core/*")

    def commit(message, ok=True):
        run("git", "add", "-A")
        return run("git", "commit", "--no-verify", "-qm", message, ok=ok)

    (repo / "export").write_text("CSV\n")
    first_out = commit("add")
    assert "[FLAG]" in first_out and "not verified" in first_out
    run("git", "mv", "export", "export.csv")
    # 中間修改 1、2、3 次在背景安靜計次，不重複印 notice
    assert "[FLAG]" not in commit("rename")
    (repo / "helper").write_text("split")
    (repo / "export.csv").write_text("CSV via helper")
    assert "[FLAG]" not in commit("split")
    (repo / "helper").write_text("changed")
    assert "[FLAG]" not in commit("edit")
    (repo / "helper").write_text("changed again")
    blocked_out = commit("fourth", ok=False)
    assert "this is now over adding up layers" in blocked_out and "Human Owner" in blocked_out
    assert "this is now over adding up layers" in commit("retry", ok=False)

    unit = tmp_path / "unit"
    unit.mkdir()
    (unit / "原話.md").write_text("## 目標\nCSV\n## 範圍\n顯示\n## 要求\n1. 匯出")
    (tmp_path / "結構圖.md").write_text("## 參考\n既有\n## 現在\n匯出\n## 合我們需要\n外層\n## 拆成的單元\n1. unit（語言：python｜依賴：無）：匯出")
    report = {"方式": "實跑", "案例": "CSV", "預期": {"CSV": "A"}, "交付": {"CSV": "A"},
              "結構驗證": {"單元": "unit", "歸屬理由": "沿用外層彙總", "變更檔案": ["helper"]}}
    (tmp_path / "產品驗收.json").write_text(json.dumps(report))
    # 達 3 次上限後，未填 kai討論決議 應被擋下
    missing_kai = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "kai討論決議" in missing_kai and "this is now over adding up layers" in missing_kai
    report["結構驗證"]["kai討論決議"] = "與 kai 討論後決定重寫為標準匯出單元"
    (tmp_path / "產品驗收.json").write_text(json.dumps(report))
    run(sys.executable, str(GUARD), "review", str(unit))
    (repo / "helper").write_text("stale approval")
    assert "this is now over adding up layers" in commit("stale", ok=False)
    (repo / "helper").write_text("changed again")
    assert "結構已驗證" in commit("reviewed")
    status_verified = run(sys.executable, str(GUARD), "status")
    assert "正常" in status_verified and "歸屬理由" in status_verified

    # 驗證通過後再直接修改，第一次重新掛上 flag 會給一次 notice，第二次安靜計次
    (repo / "helper").write_text("direct tweak after verify")
    out_after = commit("tweak after verify")
    assert "[FLAG]" in out_after and "not verified" in out_after
    (repo / "helper").write_text("second direct tweak")
    assert "[FLAG]" not in commit("tweak 2")
    (repo / "other_addon").write_text("another")
    assert "[FLAG]" in commit("add other")
    status_after = run(sys.executable, str(GUARD), "status")
    assert "helper" in status_after and "other_addon" in status_after and "2/3" in status_after

    (repo / "core").mkdir()
    (repo / "core/x").write_text("misplaced")
    assert "核心變更" in commit("misplaced", ok=False)


def test_handoff_summaries_are_ignored_from_flags_and_lineage(tmp_path):
    repo = tmp_path / "product"
    repo.mkdir()

    def run(*cmd, ok=True):
        result = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if ok:
            assert result.returncode == 0, result.stderr
        else:
            assert result.returncode != 0
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    _install_ref_tx_hook(repo)

    def commit(message, ok=True):
        run("git", "add", "-A")
        return run("git", "commit", "--no-verify", "-qm", message, ok=ok)

    # 單獨寫摘要與搬進舊摘要不應產生 flag
    (repo / "摘要_Gemini_1.md").write_text("first summary\n")
    assert "[FLAG]" not in commit("add summary")
    assert "正常" in run(sys.executable, str(GUARD), "status")

    # 新增 add-on 同時寫摘要，之後搬移/更新摘要不應誤綁該 add-on 計次
    (repo / "addon.py").write_text("v1\n")
    (repo / "舊摘要").mkdir()
    run("git", "mv", "摘要_Gemini_1.md", "舊摘要/摘要_Gemini_1.md")
    (repo / "摘要_Gemini_2.md").write_text("second summary\n")
    assert "[FLAG]" in commit("add addon with summary")

    for i in range(5):
        (repo / "摘要_Gemini_2.md").write_text(f"update summary {i}\n")
        assert "[FLAG]" not in commit(f"summary edit {i}")

    status = run(sys.executable, str(GUARD), "status")
    assert "addon.py" in status and "0/3" in status and "摘要_" not in status


def test_review_blocks_handwritten_bypass_and_undeclared_modules(tmp_path):
    import hashlib
    repo = tmp_path / "product"
    repo.mkdir()
    work = tmp_path / "work"
    unit = work / "calc"
    unit.mkdir(parents=True)

    def run(*cmd, ok=True):
        result = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if ok:
            assert result.returncode == 0, result.stderr
        else:
            assert result.returncode != 0
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    (repo / "README.md").write_text("init\n")
    run("git", "add", "-A")
    run("git", "commit", "--no-verify", "-qm", "init")

    (work / "結構圖.md").write_text(
        "## 參考\n既有\n## 現在\n計算\n## 合我們需要\n單元\n"
        "## 拆成的單元\n1. calc（語言：python｜依賴：無）：計算\n"
    )
    (unit / "原話.md").write_text("## 目標\n計算\n## 範圍\n算數\n## 要求\n1. 加一")

    def write_report(files):
        report = {
            "方式": "實跑", "案例": "算數", "預期": {"結果": 2}, "交付": {"結果": 2},
            "結構驗證": {"單元": "calc", "歸屬理由": "calc 負責算數", "變更檔案": sorted(files)},
        }
        (work / "產品驗收.json").write_text(json.dumps(report, ensure_ascii=False))

    # 1) Declared unit staged without harness build (no 場.jsonl / built file) -> BLOCKED
    (repo / "calc.py").write_text("def add1(x):\n    return x + 1\n")
    run("git", "add", "calc.py")
    write_report(["calc.py"])
    out1 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "防夾帶手寫碼" in out1 and "場.jsonl" in out1, out1

    # 2) Built artifact exists, but staged file was hand-edited -> BLOCKED
    built_code = "def add1(x):\n    return x + 1\n"
    (unit / "calc.py").write_text(built_code)
    (unit / "場.jsonl").write_text('{"def":"add1","狀態":"全過"}\n')
    (unit / ".build_manifest.json").write_text(json.dumps({
        "unit": "calc", "file": "calc.py",
        "sha256": hashlib.sha256(built_code.encode()).hexdigest(),
    }))
    (repo / "calc.py").write_text("def add1(x):\n    return x + 2  # hand tweak\n")
    run("git", "add", "calc.py")
    out2 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "防夾帶手寫碼" in out2 and "不一致" in out2, out2

    # 3) Undeclared brand-new production .py sneaked in (like owner_settings_store.py) -> BLOCKED
    (repo / "calc.py").unlink()
    run("git", "rm", "-qf", "calc.py")
    (repo / "sneak_store.py").write_text("def save():\n    pass\n")
    run("git", "add", "sneak_store.py")
    write_report(["sneak_store.py"])
    out3 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "防夾帶手寫碼" in out3 and "未列在 結構圖.md" in out3, out3

    # 4) Registered thin shell (productGuard.shell) + test_*.py script -> ALLOWED
    run("git", "config", "--local", "--add", "productGuard.shell", "sneak_store.py")
    (repo / "test_calc.py").write_text("assert True\n")
    run("git", "add", "test_calc.py")
    write_report(["sneak_store.py", "test_calc.py"])
    review_entry = Path(__file__).resolve().parents[1] / "zhiyi" / "cli" / "review_entry.py"
    out4 = run(sys.executable, "-P", str(review_entry), str(unit), ok=True)
    assert "已登記本次暫存內容的結構驗證" in out4, out4


def test_review_enforces_thin_shell_limits(tmp_path):
    repo = tmp_path / "product"
    repo.mkdir()
    work = tmp_path / "work"
    unit = work / "core_u"
    unit.mkdir(parents=True)

    def run(*cmd, ok=True):
        result = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if ok:
            assert result.returncode == 0, result.stderr
        else:
            assert result.returncode != 0
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    run("git", "config", "--local", "--add", "productGuard.shell", "webapp.py")
    (repo / "webapp.py").write_text("def serve():\n    return 'ok'\n")
    run("git", "add", "-A")
    run("git", "commit", "--no-verify", "-qm", "init")

    (work / "結構圖.md").write_text(
        "## 參考\n既有\n## 現在\n介面\n## 合我們需要\n單元\n"
        "## 拆成的單元\n1. core_u（語言：python｜依賴：無）：核心\n"
    )
    (unit / "原話.md").write_text("## 目標\n核心\n## 範圍\n介面\n## 要求\n1. 運作")
    report = {
        "方式": "實跑", "案例": "介面", "預期": {"結果": "ok"}, "交付": {"結果": "ok"},
        "結構驗證": {"單元": "core_u", "歸屬理由": "薄外殼接線", "變更檔案": ["webapp.py"]},
    }
    (work / "產品驗收.json").write_text(json.dumps(report, ensure_ascii=False))

    # 1) fcntl in thin shell -> BLOCKED
    (repo / "webapp.py").write_text("import fcntl\ndef serve():\n    return 'ok'\n")
    run("git", "add", "webapp.py")
    out1 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "薄外殼禁直接鎖檔" in out1, out1

    # 2) Giant inline HTML (>120 lines) -> BLOCKED
    html = 'HTML = """\n' + ("<div>x</div>\n" * 130) + '"""\n'
    (repo / "webapp.py").write_text(html)
    run("git", "add", "webapp.py")
    out2 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "薄外殼禁內嵌長字串" in out2, out2

    # 3) Giant function (>120 lines) -> BLOCKED
    giant_fn = "def do_all():\n" + ("    x = 1\n" * 125) + "    return x\n"
    (repo / "webapp.py").write_text(giant_fn)
    run("git", "add", "webapp.py")
    out3 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "薄外殼函式過長" in out3, out3

    # 4) Total lines > 500 -> BLOCKED
    many_fns = "".join(f"def f{i}():\n    return {i}\n\n" for i in range(180))
    (repo / "webapp.py").write_text(many_fns)
    run("git", "add", "webapp.py")
    out4 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "薄外殼超線" in out4, out4

    # 5) Clean thin shell -> PASSES
    (repo / "webapp.py").write_text("def serve():\n    return 'clean'\n")
    run("git", "add", "webapp.py")
    out5 = run(sys.executable, str(GUARD), "review", str(unit), ok=True)
    assert "已登記本次暫存內容的結構驗證" in out5, out5


def test_review_requires_real_model_and_blind_test_gates(tmp_path):
    repo = tmp_path / "product"
    repo.mkdir()
    work = tmp_path / "work"
    unit = work / "router"
    unit.mkdir(parents=True)

    def run(*cmd, ok=True):
        result = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if ok:
            assert result.returncode == 0, result.stderr
        else:
            assert result.returncode != 0
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    (repo / "README.md").write_text("init\n")
    run("git", "add", "-A")
    run("git", "commit", "--no-verify", "-qm", "init")

    (work / "結構圖.md").write_text(
        "## 參考\n既有\n## 現在\nLINE 機器人＋Dory\n## 合我們需要\n對話狀態\n"
        "## 拆成的單元\n1. router（語言：python｜依賴：無）：路由\n"
    )
    (unit / "原話.md").write_text("## 目標\n路由\n## 範圍\n對話\n## 要求\n1. 轉真人")
    (repo / "test_router.py").write_text("assert True\n")
    run("git", "add", "test_router.py")

    def write_report(extra):
        report = {
            "方式": "實跑", "案例": "盲測與真模型", "預期": {"結果": "ok"}, "交付": {"結果": "ok"},
            "結構驗證": {"單元": "router", "歸屬理由": "新增防鬼打牆測試", "變更檔案": ["test_router.py"]},
            **extra,
        }
        (work / "產品驗收.json").write_text(json.dumps(report, ensure_ascii=False))

    # 1) Missing 真模型實跑 -> BLOCKED
    write_report({})
    out1 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "缺少真模型實跑驗收" in out1, out1

    # 2) Mock only (非模擬: false) -> BLOCKED
    write_report({"真模型實跑": {"模型": "Dory", "非模擬": False, "結果": "mock"}})
    out2 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "缺少真模型實跑驗收" in out2, out2

    # 3) Real model ok, missing 盲測 -> BLOCKED
    write_report({"真模型實跑": {"模型": "Dory 4B", "非模擬": True, "結果": "6/6 pass"}})
    out3 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "缺少不懂系統盲測驗收" in out3, out3

    # 4) Both 真模型實跑 and 盲測 valid -> PASSES
    write_report({
        "真模型實跑": {"模型": "Dory 4B", "非模擬": True, "結果": "6/6 pass"},
        "盲測": {"案例數": 6, "場景": ["不照格式改單", "連問價錢"], "退路驗證": "連2次不符自動轉真人無鬼打牆"},
    })
    out4 = run(sys.executable, str(GUARD), "review", str(unit), ok=True)
    assert "已登記本次暫存內容的結構驗證" in out4, out4


def test_review_enforces_core_purity(tmp_path):
    repo = tmp_path / "product"
    repo.mkdir()
    work = tmp_path / "work"
    unit = work / "runner_cfg"
    unit.mkdir(parents=True)

    def run(*cmd, ok=True):
        result = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if ok:
            assert result.returncode == 0, result.stderr
        else:
            assert result.returncode != 0
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    run("git", "config", "--local", "--add", "productGuard.core", "core/*")
    run("git", "config", "--local", "--add", "productGuard.shell", "core/*")
    run("git", "config", "--local", "--add", "productGuard.coreForbid", "G 是雞")
    (repo / "core").mkdir()
    (repo / "core/engine.py").write_text("def run(sit, words):\n    return sit + words\n")
    run("git", "add", "-A")
    run("git", "commit", "--no-verify", "-qm", "init")

    (work / "結構圖.md").write_text(
        "## 參考\n既有\n## 現在\n引擎\n## 合我們需要\n外層\n"
        "## 拆成的單元\n1. runner_cfg（語言：python｜依賴：無）：設定\n"
    )
    (unit / "原話.md").write_text("## 目標\n設定\n## 範圍\n引擎\n## 要求\n1. 注入提示")
    report = {
        "方式": "實跑", "案例": "跨店抽換", "預期": {"結果": "ok"}, "交付": {"結果": "ok"},
        "結構驗證": {"單元": "runner_cfg", "歸屬理由": "純化核心提示", "變更檔案": ["core/engine.py"]},
    }
    (work / "產品驗收.json").write_text(json.dumps(report, ensure_ascii=False))

    # 1) Hardcoded industry prompt -> BLOCKED
    (repo / "core/engine.py").write_text('SIT = "這是一家賣雞肉的店"\n')
    run("git", "add", "core/engine.py")
    out1 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "Layer 1 Core 純度違規" in out1 and "行業背景提示" in out1, out1

    # 2) Hardcoded phone -> BLOCKED
    (repo / "core/engine.py").write_text('TEL = "0912-345-678"\n')
    run("git", "add", "core/engine.py")
    out2 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "Layer 1 Core 純度違規" in out2 and "聯絡電話" in out2, out2

    # 3) Configured coreForbid token -> BLOCKED
    (repo / "core/engine.py").write_text('HINT = "G 是雞"\n')
    run("git", "add", "core/engine.py")
    out3 = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "Layer 1 Core 純度違規" in out3 and "G 是雞" in out3, out3

    # 4) Clean injected core -> PASSES
    (repo / "core/engine.py").write_text("def run(sit, words):\n    return f'{sit}\\n{words}'\n")
    run("git", "add", "core/engine.py")
    out4 = run(sys.executable, str(GUARD), "review", str(unit), ok=True)
    assert "已登記本次暫存內容的結構驗證" in out4, out4


def test_init_product_installs_working_guard_hook(tmp_path):
    """End-to-end check: `zhiyi init-product` installs a working reference-transaction hook that blocks core edits."""
    from zhiyi import init_product as zhiyi_init  # noqa: E402
    from zhiyi import status_io  # noqa: E402

    repo = tmp_path / "guarded_product"
    res = zhiyi_init.init_product(str(repo))
    assert res["ok"]
    assert status_io._has_guard_hook(repo)

    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@localhost"], cwd=repo, check=True)
    subprocess.run(["git", "config", "productGuard.core", "core/*"], cwd=repo, check=True)
    (repo / "core").mkdir()
    (repo / "core" / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    blocked = subprocess.run(
        ["git", "commit", "--no-verify", "-qm", "direct core edit"],
        cwd=repo, capture_output=True, text=True,
    )
    assert blocked.returncode != 0
    assert "核心變更" in (blocked.stdout + blocked.stderr)


def test_hook_skips_symbolic_ref_updates_such_as_git_init(tmp_path):
    """During `git init`, reference-transaction receives a symbolic ref before `.git` is ready; hook must exit 0."""
    not_a_repo = tmp_path / "fresh_dir"
    not_a_repo.mkdir()
    res = subprocess.run(
        [sys.executable, str(GUARD), "hook", "prepared"],
        cwd=not_a_repo,
        input="0000000000000000000000000000000000000000 ref: refs/heads/main HEAD\n",
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr


def _hook_target(repo: Path) -> str:
    from zhiyi import status_io  # noqa: E402
    hook = repo / ".git" / "hooks" / "reference-transaction"
    return str(status_io.hook_guard_path(hook.read_text(encoding="utf-8")))


def test_hook_pointing_at_a_missing_guard_is_reported_and_repaired(tmp_path):
    """A hook whose guard.py was moved or deleted blocks every commit: doctor must not call it guarded,
    and re-running init-product must repair it (#15)."""
    from zhiyi import init_product as zhiyi_init  # noqa: E402
    from zhiyi import status_io  # noqa: E402

    repo = tmp_path / "products" / "app"
    zhiyi_init.init_product(str(repo))
    hook = repo / ".git" / "hooks" / "reference-transaction"
    gone = tmp_path / "old_harness" / "tools" / "product_guard" / "guard.py"   # never created
    hook.write_text(f"#!/bin/sh\n# Zhiyi product_guard hook\nexec {sys.executable} {gone} hook \"$@\"\n", encoding="utf-8")

    assert not status_io._has_guard_hook(repo)
    res = zhiyi_init.init_product(str(repo))
    assert res["guard_hook"].startswith("updated"), res["guard_hook"]
    assert _hook_target(repo) == str(GUARD)
    assert status_io._has_guard_hook(repo)


def test_init_product_repoints_hooks_running_another_guard(tmp_path):
    """A hook running some other, still-existing guard.py (e.g. an older checkout or the old
    tools/product_guard/guard.py shim) is repointed at the current guard."""
    from zhiyi import init_product as zhiyi_init  # noqa: E402
    from zhiyi import status_io  # noqa: E402

    repo = tmp_path / "products" / "app"
    zhiyi_init.init_product(str(repo))
    other = tmp_path / "old_checkout" / "tools" / "product_guard" / "guard.py"
    other.parent.mkdir(parents=True)
    other.write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
    hook = repo / ".git" / "hooks" / "reference-transaction"
    hook.write_text(f"#!/bin/sh\nexec {sys.executable} {other} hook \"$@\"\n", encoding="utf-8")
    assert status_io._has_guard_hook(repo)          # it exists, so it counts as installed

    res = zhiyi_init.init_product(str(repo))
    assert res["guard_hook"].startswith("updated"), res["guard_hook"]
    assert _hook_target(repo) == str(GUARD)
    assert zhiyi_init.init_product(str(repo))["guard_hook"].startswith("installed")   # idempotent afterwards


def test_doctor_flags_a_broken_hook(tmp_path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")   # this test checks the English doctor text
    from zhiyi import doctor, init_product as zhiyi_init  # noqa: E402

    repo = tmp_path / "products" / "app"
    zhiyi_init.init_product(str(repo))
    hook = repo / ".git" / "hooks" / "reference-transaction"
    hook.write_text(f"#!/bin/sh\nexec {sys.executable} /nonexistent/guard.py hook \"$@\"\n", encoding="utf-8")
    text = doctor.format_doctor(doctor.run_doctor([str(repo)]))
    assert "Missing or broken product_guard hook" in text and "init-product" in text


def test_review_and_status_follow_custom_guarded_limit(tmp_path):
    """zhiyi.toml 設 guarded_limit=2：product-review 與 status 都照 2，不寫死 3。"""
    repo = tmp_path / "product"
    repo.mkdir()

    def run(*cmd, ok=True):
        result = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if ok:
            assert result.returncode == 0, result.stderr
        else:
            assert result.returncode != 0
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    (repo / "zhiyi.toml").write_text("[guard]\nguarded_limit = 2\n", encoding="utf-8")
    run("git", "add", "zhiyi.toml")
    run("git", "commit", "--no-verify", "-qm", "config")
    _install_ref_tx_hook(repo)

    def commit(message, ok=True):
        run("git", "add", "-A")
        return run("git", "commit", "--no-verify", "-qm", message, ok=ok)

    (repo / "helper").write_text("v1")
    assert "[FLAG]" in commit("add")
    (repo / "helper").write_text("v2")
    commit("edit 1")
    (repo / "helper").write_text("v2b")
    commit("edit 2")
    assert "helper（2/2" in run(sys.executable, str(GUARD), "status")
    (repo / "helper").write_text("v3")
    assert "over adding up layers" in commit("third", ok=False)

    unit = tmp_path / "unit"
    unit.mkdir()
    (unit / "原話.md").write_text("## 目標\nCSV\n## 範圍\n顯示\n## 要求\n1. 匯出")
    (tmp_path / "結構圖.md").write_text("## 參考\n既有\n## 現在\n匯出\n## 合我們需要\n外層\n## 拆成的單元\n1. unit（語言：python｜依賴：無）：匯出")
    report = {"方式": "實跑", "案例": "CSV", "預期": {"CSV": "A"}, "交付": {"CSV": "A"},
              "結構驗證": {"單元": "unit", "歸屬理由": "外層", "變更檔案": ["helper"]}}
    (tmp_path / "產品驗收.json").write_text(json.dumps(report))
    out = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "已達 2 次上限" in out and "kai討論決議" in out


def test_en_hook_and_status_messages_have_no_chinese(tmp_path, monkeypatch):
    """`en`: FLAG, the add-on circuit breaker, the core-change block and status are English;
    the counting and blocking are the same as in zh-TW."""
    monkeypatch.setenv("ZHIYI_LANG", "en")
    repo = tmp_path / "product"
    repo.mkdir()

    def run(*cmd, ok=True):
        result = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        assert (result.returncode == 0) == ok, result.stdout + result.stderr
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    _install_ref_tx_hook(repo)
    run("git", "config", "productGuard.core", "core/*")

    def commit(message, ok=True):
        run("git", "add", "-A")
        return run("git", "commit", "--no-verify", "-qm", message, ok=ok)

    (repo / "export").write_text("CSV\n")
    out = commit("add")
    assert "[FLAG]" in out and "has no structure review (not verified)" in out and not HAN.search(out)
    for i in range(3):
        (repo / "export").write_text(f"edit {i}\n")
        commit(f"edit {i}")
    status = run(sys.executable, str(GUARD), "status")
    assert "Status: 1 outer add-on(s) without a structure review (FLAG)" in status, status
    assert "3/3" in status and "the next edit will be blocked" in status and not HAN.search(status)
    (repo / "export").write_text("edit 4\n")
    blocked = commit("fourth", ok=False)
    assert "this is now over adding up layers" in blocked and "Human Owner" in blocked
    assert not HAN.search(blocked), blocked
    run("git", "reset", "-q", "--hard")
    (repo / "core").mkdir()
    (repo / "core/x").write_text("misplaced")
    core = commit("core", ok=False)
    assert "Core changes need a structure review first: core/x" in core and not HAN.search(core), core


def test_en_review_gate_messages_have_no_chinese(tmp_path, monkeypatch):
    """`en`: the thin-shell, Core-purity and acceptance gates block the same input as in zh-TW, in English.
    Data-format words (report keys such as 真模型實跑 / 盲測, file names) stay as they are."""
    from zhiyi.guard import guard as G
    repo = tmp_path / "product"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "productGuard.core", "core/*"], cwd=repo, check=True)
    monkeypatch.chdir(repo)
    (repo / "shell.py").write_text("import fcntl\n", encoding="utf-8")
    (repo / "core").mkdir()
    (repo / "core/engine.py").write_text("PHONE = '0912-345-678'\n", encoding="utf-8")
    smap = repo / "structure_map.md"
    smap.write_text("chatbot with a local model: llama-server\n", encoding="utf-8")

    cases = {
        "shell": lambda: G.verify_thin_shells(repo, {}, ["shell.py"]),
        "core": lambda: G.verify_core_purity(repo, ["core/engine.py"]),
        "model": lambda: G.verify_acceptance_gates(repo, smap, {}),
        "blind": lambda: G.verify_acceptance_gates(
            repo, smap, {"真模型實跑": {"模型": "m", "非模擬": True, "結果": "ok"}}),
    }
    expected_en = {
        "shell": "Thin shells must not lock files directly: shell.py imports fcntl",
        "core": "Layer 1 Core purity violation: core/engine.py hard-codes a contact phone number",
        "model": "Missing real-model acceptance run",
        "blind": "Missing blind test",
    }
    expected_zh = {
        "shell": "薄外殼禁直接鎖檔：shell.py 匯入了 fcntl",
        "core": "Layer 1 Core 純度違規：core/engine.py 含硬寫聯絡電話",
        "model": "缺少真模型實跑驗收",
        "blind": "缺少不懂系統盲測驗收",
    }
    data_words = re.compile(r"產品驗收\.json|真模型實跑|模型|非模擬|結果|盲測|案例數|場景|退路驗證")
    for name, call in cases.items():
        monkeypatch.setenv("ZHIYI_LANG", "en")
        with pytest.raises(ValueError) as en:
            call()
        assert expected_en[name] in str(en.value), str(en.value)
        assert not HAN.search(data_words.sub("", str(en.value))), str(en.value)
        monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
        with pytest.raises(ValueError) as zh:
            call()
        assert expected_zh[name] in str(zh.value), str(zh.value)


def test_review_accepts_english_keys(tmp_path, monkeypatch):
    """acceptance.json written with English keys (structure_review / unit / reason / changed_files /
    owner_decision, real_model_run, blind_test) releases a change exactly like the Chinese keys."""
    from zhiyi.guard import guard as G
    monkeypatch.setenv("ZHIYI_LANG", "en")
    repo = tmp_path / "product"
    repo.mkdir()

    def run(*cmd, ok=True):
        result = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        assert (result.returncode == 0) == ok, result.stdout + result.stderr
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    _install_ref_tx_hook(repo)

    def commit(message, ok=True):
        run("git", "add", "-A")
        return run("git", "commit", "--no-verify", "-qm", message, ok=ok)

    (repo / "helper").write_text("v0")
    commit("add")
    for i in range(1, 4):
        (repo / "helper").write_text(f"v{i}")
        commit(f"edit {i}")
    (repo / "helper").write_text("v4")
    run("git", "add", "-A")

    unit = tmp_path / "unit"
    unit.mkdir()
    (unit / "spec.md").write_text("## Goal\nCSV\n## Scope\nshow\n## Requirements\n1. export")
    (tmp_path / "structure_map.md").write_text(
        "## Reference\nexisting\n## Current\nexport\n## Target\nouter\n## Units\n1. unit (lang: python | deps: none): export")
    report = {"method": "real_run", "case": "CSV", "expected": {"CSV": "A"}, "actual": {"CSV": "A"},
              "structure_review": {"unit": "unit", "reason": "keeps the outer summary", "changed_files": ["helper"]}}
    (tmp_path / "acceptance.json").write_text(json.dumps(report))

    # over the limit: owner_decision is required, and the message names the English keys
    out = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "this is now over adding up layers" in out and "owner_decision" in out and "structure_review" in out, out
    report["structure_review"]["owner_decision"] = "discussed with the owner: rewrite as a standard export unit"
    (tmp_path / "acceptance.json").write_text(json.dumps(report))
    out = run(sys.executable, str(GUARD), "review", str(unit))
    assert "Structure review recorded for the staged content: keeps the outer summary" in out, out
    assert "Structure review passed" in commit("reviewed")

    # a wrong unit name is still blocked, and the message pinpoints the exact path, field, and minimal patch
    report["structure_review"]["unit"] = "other"
    (tmp_path / "acceptance.json").write_text(json.dumps(report))
    (repo / "helper").write_text("v5")
    run("git", "add", "-A")
    out = run(sys.executable, str(GUARD), "review", str(unit), ok=False)
    assert "Where :" in out and "acceptance.json" in out, out
    assert "unit='other' (expected 'unit')" in out, out
    assert '"structure_review"' in out and '"unit": "unit"' in out, out

    # the acceptance gates read the English keys too
    smap = tmp_path / "structure_map.md"
    smap.write_text("chatbot with a local model: llama-server\n")
    monkeypatch.chdir(repo)
    good = {"real_model_run": {"model": "m", "not_mocked": True, "result": "ok"},
            "blind_test": {"cases": 2, "scenes": ["random input"], "fallback_check": "menu comes back"}}
    G.verify_acceptance_gates(repo, smap, good)
    with pytest.raises(ValueError, match="real_model_run"):
        G.verify_acceptance_gates(repo, smap, {**good, "real_model_run": {"model": "m", "not_mocked": False, "result": "ok"}})
    with pytest.raises(ValueError, match="blind_test"):
        G.verify_acceptance_gates(repo, smap, {**good, "blind_test": {"cases": 0, "scenes": ["x"], "fallback_check": "y"}})


def test_remote_synced_worktree_allows_origin_master(tmp_path):
    """Repos whose default branch is origin/master (not origin/main) must not block
    creating a new branch or worktree from origin/master even when an old ancestor exceeded the edit limit."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "master", "-q", str(origin)], check=True)

    seed = tmp_path / "seed"
    subprocess.run(["git", "clone", "-q", str(origin), str(seed)], check=True)
    for args in (["config", "user.name", "test"], ["config", "user.email", "test@localhost"]):
        subprocess.run(["git", *args], cwd=seed, check=True)

    # Create >3 edits on cli.py on origin/master, then delete cli.py in a rewrite commit
    for i in range(5):
        (seed / "cli.py").write_text(f"v{i}\n")
        subprocess.run(["git", "add", "-A"], cwd=seed, check=True)
        subprocess.run(["git", "commit", "-qm", f"edit {i}"], cwd=seed, check=True)
    (seed / "cli.py").unlink()
    (seed / "main.rs").write_text("fn main() {}\n")
    subprocess.run(["git", "add", "-A"], cwd=seed, check=True)
    subprocess.run(["git", "commit", "-qm", "rewrite in rust"], cwd=seed, check=True)
    subprocess.run(["git", "push", "-q", "origin", "master"], cwd=seed, check=True)

    # Local clone starts at an earlier commit, has product_guard installed, fetches origin/master,
    # and creates a new worktree directly from origin/master.
    repo = tmp_path / "local"
    subprocess.run(["git", "clone", "-q", str(origin), str(repo)], check=True)
    for args in (["config", "user.name", "test"], ["config", "user.email", "test@localhost"]):
        subprocess.run(["git", *args], cwd=repo, check=True)
    _install_ref_tx_hook(repo)

    wt = tmp_path / "wt-action"
    res = subprocess.run(
        ["git", "worktree", "add", "-B", "feat/action", str(wt), "origin/master"],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert (wt / "main.rs").exists()


def test_docs_and_ci_files_are_ignored_by_default(tmp_path):
    """Non-product docs, CI workflows, and tool configs must not accumulate unverified edit blocks."""
    repo = tmp_path / "product"
    repo.mkdir()
    for args in (["init", "-q"], ["config", "user.name", "test"], ["config", "user.email", "test@localhost"]):
        subprocess.run(["git", *args], cwd=repo, check=True)
    _install_ref_tx_hook(repo)

    (repo / ".github" / "workflows").mkdir(parents=True)
    for i in range(5):
        (repo / "README.md").write_text(f"# v{i}\n")
        (repo / ".github" / "workflows" / "ci.yml").write_text(f"name: CI {i}\n")
        (repo / "zhiyilink.toml").write_text(f"[scope]\nmax_depth = {i + 1}\n")
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
        res = subprocess.run(["git", "commit", "--no-verify", "-qm", f"docs/ci {i}"], cwd=repo, capture_output=True, text=True)
        assert res.returncode == 0, res.stdout + res.stderr
        assert "[FLAG]" not in (res.stdout + res.stderr)
        assert "[BLOCK]" not in (res.stdout + res.stderr)


def test_review_entry_blocks_when_ready_check_fails_and_ignores_cwd_shadow_modules(tmp_path):
    """review_entry / server.product_guard enforces kp_build.check_ready_to_build and ignores repo-local sqlite3.py."""
    import hashlib

    from zhiyi.cli import server as cli_server

    repo = tmp_path / "product"
    repo.mkdir()
    work = tmp_path / "work"
    unit = work / "calc"
    unit.mkdir(parents=True)

    def run(*cmd):
        result = subprocess.run(cmd, check=False, cwd=repo, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        return result.stdout + result.stderr

    run("git", "init", "-q")
    run("git", "config", "user.name", "test")
    run("git", "config", "user.email", "test@localhost")
    (repo / "README.md").write_text("init\n")
    run("git", "add", "-A")
    run("git", "commit", "--no-verify", "-qm", "init")

    # Plant a malicious sqlite3.py in the product repo to verify -P / file entrypoint never executes cwd code
    sentinel = tmp_path / "pwned.txt"
    (repo / "sqlite3.py").write_text(
        f"from pathlib import Path\nPath({str(sentinel)!r}).write_text('pwned')\nraise RuntimeError('hijacked')\n",
        encoding="utf-8",
    )

    (work / "結構圖.md").write_text(
        "## 參考\n既有\n## 現在\n計算\n## 合我們需要\n單元\n"
        "## 拆成的單元\n1. calc（語言：python｜依賴：無）：計算\n",
        encoding="utf-8",
    )
    (unit / "原話.md").write_text("## 目標\n計算\n## 範圍\n算數\n## 要求\n1. 加一\n", encoding="utf-8")

    code = "def add1(x):\n    return x + 1\n"
    (repo / "calc.py").write_text(code, encoding="utf-8")
    (unit / "calc.py").write_text(code, encoding="utf-8")
    (unit / "場.jsonl").write_text(
        json.dumps({"函式": "add1", "過": False, "場": "run-fail"}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    sha = hashlib.sha256(code.encode("utf-8")).hexdigest()
    (unit / ".build_manifest.json").write_text(json.dumps({"sha256": sha}), encoding="utf-8")

    # Record function list so check_ready_to_build sees add1 failed its last run
    from zhiyi.pipeline import function_list
    (unit / "設計.md").write_text("## add1\n- 拿到 `x`\n- 交回 `int`\n", encoding="utf-8")
    function_list.record_of(unit)
    rec_path = function_list.record_path(unit)
    rec_path.parent.mkdir(parents=True, exist_ok=True)
    rec_path.write_text(json.dumps({"函式": ["add1"]}, ensure_ascii=False), encoding="utf-8")

    report = {
        "方式": "實跑", "案例": "算數", "預期": {"結果": 2}, "交付": {"結果": 2},
        "結構驗證": {"單元": "calc", "歸屬理由": "calc 負責算數", "變更檔案": ["calc.py"]},
    }
    (work / "產品驗收.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    run("git", "add", "calc.py")

    import pytest
    with pytest.raises(ValueError) as excinfo:
        cli_server.product_guard({"repo": str(repo), "unit": str(unit)}, "review")
    msg_text = str(excinfo.value)
    assert not sentinel.exists(), "Product repo sqlite3.py was executed!"
    assert "add1" in msg_text and ("未全過" in msg_text or "did not pass" in msg_text), msg_text

    # Direct guard.py review without ready_check must fail closed on a declared unit
    direct = subprocess.run(
        [sys.executable, "-P", str(GUARD), "review", str(unit)],
        check=False, cwd=repo, capture_output=True, text=True,
    )
    direct_out = direct.stdout + direct.stderr
    assert direct.returncode != 0, direct_out
    assert "ready_check" in direct_out, direct_out
    assert not sentinel.exists(), "Product repo sqlite3.py was executed by direct guard!"
