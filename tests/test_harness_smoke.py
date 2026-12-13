"""Harness smoke tests: a safety net for the package refactor (issue #15).

These tests change nothing and call no model. They fail when a file move or
rename breaks the harness in ways the functional tests may not reach:

1. Every harness source file still compiles.
2. Every import in the harness resolves to the standard library, an installed
   package, or a harness module that still exists (imports inside functions
   included, since server.py loads most modules lazily).
3. Every script the harness runs by file name (for example `send.sh`) still exists.
4. `zhiyi <command> --help` works for every registered command.
"""
from __future__ import annotations

import ast
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE = REPO_ROOT / "zhiyi"
TESTS = REPO_ROOT / "tests"
CLI = [sys.executable, "-m", "zhiyi"]   # the `zhiyi` command, without depending on PATH

from zhiyi.cli import server as mcp_server  # noqa: E402


def _python_sources() -> list[Path]:
    return sorted(p for p in (*PACKAGE.rglob("*.py"), *TESTS.rglob("*.py")) if "__pycache__" not in p.parts)


def _local_module_names() -> set[str]:
    return {p.stem for p in TESTS.rglob("*.py") if "__pycache__" not in p.parts} | {"conftest"}


def _optional_import_nodes(tree: ast.AST) -> set[int]:
    """Import nodes inside `try:` blocks whose handlers catch ImportError (optional deps)."""
    optional: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Try):
            continue
        names = set()
        for handler in node.handlers:
            t = handler.type
            if t is None:
                names.add("*")
            for n in ast.walk(t) if t is not None else []:
                if isinstance(n, ast.Name):
                    names.add(n.id)
        if names & {"ImportError", "ModuleNotFoundError", "Exception", "*"}:
            for stmt in node.body:
                for inner in ast.walk(stmt):
                    if isinstance(inner, (ast.Import, ast.ImportFrom)):
                        optional.add(id(inner))
    return optional


def _package_imports(path: Path) -> list[tuple[int, str]]:
    """`from zhiyi[.sub] import name` / `import zhiyi.sub` targets, as dotted module paths."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module and node.module.split(".")[0] == "zhiyi":
            found += [(node.lineno, f"{node.module}.{a.name}") for a in node.names]
        elif isinstance(node, ast.Import):
            found += [(node.lineno, a.name) for a in node.names if a.name.split(".")[0] == "zhiyi"]
    return found


def _module_exists(dotted: str) -> bool:
    base = REPO_ROOT.joinpath(*dotted.split("."))
    parent = base.parent
    return (
        base.with_suffix(".py").exists()
        or (base / "__init__.py").exists()
        or parent.with_suffix(".py").exists()  # `from zhiyi.x import some_name`
        or dotted == "zhiyi"
    )


def test_package_imports_point_at_real_modules() -> None:
    missing = []
    for path in _python_sources():
        for lineno, dotted in _package_imports(path):
            if not _module_exists(dotted):
                missing.append(f"{path.relative_to(REPO_ROOT)}:{lineno} imports '{dotted}'")
    assert not missing, "Imports of missing zhiyi modules:\n" + "\n".join(missing)


def _top_level_imports(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    optional = _optional_import_nodes(tree)
    found = []
    for node in ast.walk(tree):
        if id(node) in optional:
            continue
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((node.lineno, alias.name.split(".")[0]))
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append((node.lineno, node.module.split(".")[0]))
    return found


@pytest.mark.parametrize("path", _python_sources(), ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_source_compiles(path: Path) -> None:
    compile(path.read_text(encoding="utf-8"), str(path), "exec")


# Imports known to point outside this repo. Keep this empty: an entry means code that can
# only run on one machine.
KNOWN_LEGACY_IMPORTS: set[tuple[str, str]] = set()   # emptied in phase 1 (#15)

# Declared in `pyproject.toml` [project.optional-dependencies] dev.
DEV_DEPENDENCIES = {"pytest", "hypothesis", "bandit"}


def test_all_imports_resolve() -> None:
    local = _local_module_names()
    stdlib = set(sys.stdlib_module_names)
    missing = []
    for path in _python_sources():
        rel = path.relative_to(REPO_ROOT).as_posix()
        for lineno, name in _top_level_imports(path):
            if name in local or name in stdlib or name in {"__future__", "zhiyi"} or name in DEV_DEPENDENCIES:
                continue
            if (rel, name) in KNOWN_LEGACY_IMPORTS:
                continue
            if importlib.util.find_spec(name) is not None:
                continue
            missing.append(f"{path.relative_to(REPO_ROOT)}:{lineno} imports '{name}'")
    assert not missing, "Unresolvable imports:\n" + "\n".join(missing)


SCRIPT_REF = re.compile(r"""["']([^"'\s/{}]+\.(?:py|sh))["']""")


def test_scripts_run_by_name_exist() -> None:
    """Scripts that the CLI and send.sh launch by file name must exist in the zhiyi package."""
    existing = {p.name for p in PACKAGE.rglob("*") if p.is_file()}
    launchers = [PACKAGE / "cli" / "server.py", PACKAGE / "pipeline" / "send.sh"]
    # Names that are created at run time, not shipped with the harness.
    generated = {"寫_code.py", "假的.py", "inner.py", "f.py", "x.py", "examples.py", "md_input.py"}
    missing = []
    for launcher in launchers:
        text = launcher.read_text(encoding="utf-8")
        refs = set(SCRIPT_REF.findall(text))
        refs |= set(re.findall(r'\$\(dirname "\$0"\)/([^"\s]+\.(?:py|sh))', text))
        for ref in sorted(refs - generated):
            if ref not in existing:
                missing.append(f"{launcher.relative_to(REPO_ROOT)} refers to missing script '{ref}'")
    assert not missing, "\n".join(missing)


def _clean_env(tmp_path: Path) -> dict[str, str]:
    home = tmp_path / "home"
    data = tmp_path / "data"
    home.mkdir()
    data.mkdir()
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(home),
        "USERPROFILE": str(home),
        "ZHIYI_DATA_DIR": str(data),
        "ZHIYI_LANG": "en",
        "LANG": "C.UTF-8",
        "PYTHONIOENCODING": "utf-8",
    }


@pytest.mark.parametrize("command", [t["name"] for t in mcp_server.TOOLS])
def test_every_command_has_help(command: str, tmp_path: Path) -> None:
    res = subprocess.run(
        [*CLI, command, "--help"],
        env=_clean_env(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert res.returncode == 0, res.stderr
    assert f"Usage: zhiyi {command}" in res.stdout


def test_every_zhiyi_subpackage_is_packaged() -> None:
    """A new zhiyi/ subpackage must be listed in pyproject.toml, or an installed wheel silently lacks it."""
    import tomllib

    listed = set(tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]["packages"])
    on_disk = {
        ".".join(p.parent.relative_to(REPO_ROOT).parts)
        for p in PACKAGE.rglob("__init__.py")
        if "__pycache__" not in p.parts
    }
    missing = sorted(on_disk - listed)
    assert not missing, f"Add to [tool.setuptools] packages in pyproject.toml: {missing}"


# Modules that are scripts by design and run work at import time.
IMPORT_SKIP = {"zhiyi.sandbox.box_inner"}   # reads a JSON job from stdin (run inside bwrap via `python -c`)


def test_every_zhiyi_module_imports(tmp_path: Path) -> None:
    """Catch load-time crashes (e.g. a missing `import os`): `--help` never imports most modules."""
    modules = sorted(
        ".".join(p.relative_to(REPO_ROOT).with_suffix("").parts).removesuffix(".__init__")
        for p in PACKAGE.rglob("*.py")
        if "__pycache__" not in p.parts
    )
    modules = [m for m in modules if m not in IMPORT_SKIP]
    script = (
        "import importlib, sys, traceback\n"
        "bad = []\n"
        "for m in sys.argv[1:]:\n"
        "    try:\n"
        "        importlib.import_module(m)\n"
        "    except BaseException:\n"
        "        bad.append(m + ': ' + traceback.format_exc().strip().splitlines()[-1])\n"
        "print('\\n'.join(bad))\n"
        "sys.exit(1 if bad else 0)\n"
    )
    env = {**_clean_env(tmp_path), "PYTHONPATH": str(REPO_ROOT)}
    res = subprocess.run([sys.executable, "-c", script, *modules], env=env, capture_output=True, text=True,
                         encoding="utf-8", stdin=subprocess.DEVNULL, timeout=120, cwd=tmp_path)
    assert res.returncode == 0, "Modules that fail to import:\n" + res.stdout + res.stderr
