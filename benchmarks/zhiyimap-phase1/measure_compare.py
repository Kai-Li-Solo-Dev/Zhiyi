#!/usr/bin/env python3
"""Reproducible AST complexity & multi-repo benchmark comparator for Zhiyimap case study.

Usage:
    python3 measure_compare.py --impl "Zhiyimap:/path/to/zhiyimap" --impl "Plain:/path/to/plain" \
        --repo "SWE-agent:/path/to/sweagent" --repo "Celery:/path/to/celery"

Each implementation directory must have an ``intake.py`` that accepts
``scan <repo> --out <file>``.

Kept exactly as used for the numbers in README.md. Known differences from
Zhiyi's own gate (``zhiyi/metrics/complexity.py::ast_cyclomatic_complexity``):
- ``calc_cc`` does not count ``assert``; it counts a comprehension as +1 and
  ignores its ``if`` filters; it skips ``case name:`` captures as well as ``case _:``.
- ``ast.walk`` enters nested functions, so an outer function's CC also includes
  its inner functions' branches (and the inner ones are listed again on their own).
- "loc" drops blank lines and lines that are only a comment.
- Files are split into tests only by a ``tests/`` directory or a ``test_`` prefix;
  ``conftest.py``, ``*_test.py`` and ``test/`` count as product code.
"""
from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def calc_cc(node: ast.AST) -> int:
    cc = 1
    for child in ast.walk(node):
        if isinstance(
            child,
            (
                ast.If,
                ast.While,
                ast.For,
                ast.AsyncFor,
                ast.ExceptHandler,
                ast.With,
                ast.AsyncWith,
                ast.IfExp,
                ast.comprehension,
            ),
        ):
            cc += 1
        elif isinstance(child, ast.BoolOp):
            cc += len(child.values) - 1
        elif isinstance(child, ast.Match):
            cc += sum(
                1
                for c in child.cases
                if not (isinstance(c.pattern, ast.MatchAs) and c.pattern.pattern is None)
            )
    return cc


def measure_ast(root: Path) -> dict:
    py_files = sorted(p for p in root.rglob("*.py") if "__pycache__" not in p.parts)
    prod = [p for p in py_files if "tests" not in p.parts and not p.name.startswith("test_")]
    tests = [p for p in py_files if p not in prod]

    def _stats(files: list[Path]) -> dict:
        total_lines = loc = 0
        funcs: list[tuple[int, str, str, int]] = []
        for f in files:
            src = f.read_text(encoding="utf-8", errors="replace")
            lines = src.splitlines()
            total_lines += len(lines)
            loc += sum(1 for ln in lines if ln.strip() and not ln.strip().startswith("#"))
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    funcs.append((calc_cc(node), f.relative_to(root).as_posix(), node.name, node.lineno))
        funcs.sort(reverse=True)
        return {
            "files": len(files),
            "lines": total_lines,
            "loc": loc,
            "functions": len(funcs),
            "max_cc": funcs[0][0] if funcs else 0,
            "cc_gt_10": sum(1 for x in funcs if x[0] > 10),
            "top5": funcs[:5],
        }

    return {"prod": _stats(prod), "tests": _stats(tests)}


def extract_facts(data: dict) -> list[dict]:
    if isinstance(data.get("facts"), list):
        return data["facts"]
    facts: list[dict] = []
    for key in ("categories", "subcategories"):
        container = data.get(key)
        if isinstance(container, dict):
            for val in container.values():
                if isinstance(val, dict):
                    for sub in val.values():
                        if isinstance(sub, list):
                            facts.extend(sub)
                elif isinstance(val, list):
                    facts.extend(val)
    return facts


def bench_repo(entry_script: Path, repo_path: Path, out_json: Path) -> dict:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, str(entry_script), "scan", str(repo_path), "--out", str(out_json)],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    dt = time.perf_counter() - t0
    if proc.returncode != 0 or not out_json.exists():
        return {"ok": False, "time_s": round(dt, 2), "error": proc.stderr.strip()[:200]}
    data = json.loads(out_json.read_text(encoding="utf-8"))
    facts = extract_facts(data)
    core = [f for f in facts if f.get("scope") == "core"]
    core_conf = [f for f in core if f.get("status") == "conflict"]
    return {
        "ok": True,
        "time_s": round(dt, 2),
        "size_kb": round(out_json.stat().st_size / 1024),
        "facts": len(facts),
        "core_conflicts": len(core_conf),
        "env_conflicts": sum(
            1 for f in core_conf if "env" in str(f.get("subcategory", "")) or "env" in str(f.get("category", ""))
        ),
        "unref_modules": sum(
            1 for f in core if "unreferenced" in str(f.get("subcategory", "")) or "unreferenced" in str(f.get("category", ""))
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Zhiyimap vs baseline implementations.")
    parser.add_argument("--impl", action="append", default=[], help="Label:/path/to/impl_dir")
    parser.add_argument("--repo", action="append", default=[], help="Label:/path/to/git_repo")
    args = parser.parse_args()

    impls = [tuple(x.split(":", 1)) for x in args.impl]
    repos = [tuple(x.split(":", 1)) for x in args.repo]

    for label, path_str in impls:
        m = measure_ast(Path(path_str))
        print(f"[AST] {label}: prod={m['prod']} | tests={m['tests']}")

    with tempfile.TemporaryDirectory() as tmp:
        for rlabel, rpath in repos:
            print(f"\n[REPO] {rlabel}")
            for ilabel, ipath in impls:
                entry = Path(ipath) / "intake.py"
                res = bench_repo(entry, Path(rpath), Path(tmp) / f"{rlabel}_{ilabel}.json")
                print(f"  {ilabel:20s} -> {res}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
