"""Deterministic Expansion Budget & Map-to-Repo Guard (Layer 2 Glue)."""

import ast
import os
import re
from typing import Any

from zhiyi.core import fact_envelope_core

DEFAULT_BUDGET: dict[str, int] = {"max_glue_files": 40, "max_glue_lines": 6000, "max_changed_files_warn": 12}
FORBIDDEN_CORE_IMPORTS: tuple[str, ...] = (
    "zhiyi.runner", "zhiyi.cli", "zhiyi.sandbox", "zhiyi.lang", "zhiyi.plugins", "zhiyi.bridges",
)
_PKG_NAME: str = "zhiyi"
_CORE_SUBDIR: str = "core"


def resolve_budget(config: dict[str, Any] | None) -> dict[str, int]:
    """Resolve and validate [budget] settings against DEFAULT_BUDGET."""
    budget = dict(DEFAULT_BUDGET)
    if config is None or "budget" not in config:
        return budget
    budget_cfg = config.get("budget")
    if not isinstance(budget_cfg, dict):
        raise ValueError("budget section must be a table")
    for key in DEFAULT_BUDGET:
        if key in budget_cfg:
            val = budget_cfg[key]
            if type(val) is not int or val <= 0:
                raise ValueError(f"budget.{key} must be a positive integer")
            budget[key] = val
    return budget


def _count_py_tree(root_dir: str, exclude_subdir: str | None = None) -> tuple[int, int]:
    """Count .py files and total lines under root_dir, pruning __pycache__."""
    if not os.path.isdir(root_dir):
        return (0, 0)
    abs_root = os.path.abspath(root_dir)
    files, lines = 0, 0
    for dirpath, dirnames, filenames in os.walk(abs_root):
        dirnames[:] = [
            d for d in sorted(dirnames)
            if d != "__pycache__" and not (dirpath == abs_root and d == exclude_subdir)
        ]
        for fname in sorted(filenames):
            if fname.endswith(".py"):
                files += 1
                with open(os.path.join(dirpath, fname), encoding="utf-8", errors="replace") as fh:
                    lines += len(fh.read().splitlines())
    return (files, lines)


def collect_layer_metrics(repo_root: str, pkg_name: str = _PKG_NAME, core_subdir: str = _CORE_SUBDIR) -> dict[str, int]:
    """Collect Layer 1 Core and Layer 2 Glue Python file/line counts."""
    pkg_dir = os.path.join(os.path.abspath(repo_root), pkg_name)
    core_dir = os.path.join(pkg_dir, core_subdir)
    core_files, core_lines = _count_py_tree(core_dir)
    glue_files, glue_lines = _count_py_tree(pkg_dir, exclude_subdir=core_subdir)
    return {
        "core_files": core_files, "core_lines": core_lines,
        "glue_files": glue_files, "glue_lines": glue_lines,
        "total_files": core_files + glue_files, "total_lines": core_lines + glue_lines,
    }


def _extract_import_targets(src: str, pkg_name: str = _PKG_NAME) -> list[str]:
    """Extract normalized absolute and relative-parent import targets from source."""
    tree = ast.parse(src)
    targets: list[str] = []
    seen: set[str] = set()
    for node in ast.walk(tree):
        candidates: list[str] = []
        if isinstance(node, ast.Import):
            candidates = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            candidates = [node.module] + [f"{node.module}.{a.name}" for a in node.names if a.name != "*"]
        elif isinstance(node, ast.ImportFrom) and node.level >= 2:
            base = f"{pkg_name}.{node.module}" if node.module else pkg_name
            candidates = ([base] if node.module else []) + [f"{base}.{a.name}" for a in node.names if a.name != "*"]
        for item in candidates:
            if item not in seen:
                seen.add(item)
                targets.append(item)
    return targets


def check_core_reverse_imports(repo_root: str, pkg_name: str = _PKG_NAME, core_subdir: str = _CORE_SUBDIR) -> list[dict[str, Any]]:
    """Verify Layer 1 core modules have zero reverse imports from Layer 2."""
    pkg_dir = os.path.join(os.path.abspath(repo_root), pkg_name)
    core_dir = os.path.join(pkg_dir, core_subdir)
    if not os.path.isdir(core_dir):
        return []
    findings: list[dict[str, Any]] = []
    for fname in sorted(os.listdir(core_dir)):
        fpath = os.path.join(core_dir, fname)
        if not fname.endswith(".py") or not os.path.isfile(fpath):
            continue
        try:
            with open(fpath, encoding="utf-8", errors="replace") as fh:
                targets = _extract_import_targets(fh.read(), pkg_name)
        except (SyntaxError, OSError) as exc:
            findings.append({
                "logical_id": f"expansion:core_parse_error:{fname}",
                "summary": f"Failed to parse core module '{fname}': {exc}",
                "evidence": {"file": fname, "error": str(exc)}, "confirmed_by": "rule", "status": "open",
            })
            continue
        for target in targets:
            if any(target == p or target.startswith(p + ".") for p in FORBIDDEN_CORE_IMPORTS):
                findings.append({
                    "logical_id": f"expansion:reverse_import:{fname}:{target}",
                    "summary": f"Core module '{fname}' imports forbidden Layer 2 module '{target}'",
                    "evidence": {"file": fname, "import": target}, "confirmed_by": "rule", "status": "open",
                })
    return findings


def check_unregistered_units(repo_root: str) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Check that every units/<name> directory is registered in structure_map.md."""
    root = os.path.abspath(repo_root)
    map_path, units_dir = os.path.join(root, "structure_map.md"), os.path.join(root, "units")
    if not os.path.isfile(map_path):
        return ([], [{"item": "expansion_guard:unit_registration", "reason": "structure_map.md not found"}])
    try:
        with open(map_path, encoding="utf-8", errors="replace") as fh:
            map_text = fh.read()
    except OSError as exc:
        return ([], [{"item": "expansion_guard:unit_registration", "reason": str(exc)}])
    if not os.path.isdir(units_dir):
        return ([], [])
    findings: list[dict[str, Any]] = []
    for name in sorted(os.listdir(units_dir)):
        if name.startswith(".") or name.startswith("_") or not os.path.isdir(os.path.join(units_dir, name)):
            continue
        if re.search(rf"(?<![A-Za-z0-9_-]){re.escape(name)}(?![A-Za-z0-9_-])", map_text) is None:
            findings.append({
                "logical_id": f"expansion:unregistered_unit:{name}",
                "summary": f"Unit directory 'units/{name}' is not registered in structure_map.md",
                "evidence": {"unit": name, "map_path": "structure_map.md"}, "confirmed_by": "rule", "status": "open",
            })
    return (findings, [])


def evaluate_expansion_guard(repo_root: str, config: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run expansion budget, reverse-import, and unit-registration checks."""
    findings: list[dict[str, Any]] = []
    try:
        budget = resolve_budget(config)
    except ValueError as exc:
        budget = dict(DEFAULT_BUDGET)
        findings.append({
            "logical_id": "expansion:invalid_budget",
            "summary": f"Invalid [budget] configuration in zhiyi.toml: {exc}",
            "evidence": {"error": str(exc), "defaults_applied": True}, "confirmed_by": "rule", "status": "open",
        })
    metrics = collect_layer_metrics(repo_root)
    if metrics["glue_files"] > budget["max_glue_files"]:
        findings.append({
            "logical_id": "expansion:glue_file_budget",
            "summary": f"Layer 2 Glue file count ({metrics['glue_files']}) exceeds budget ({budget['max_glue_files']})",
            "evidence": {"glue_files": metrics["glue_files"], "max_glue_files": budget["max_glue_files"]},
            "confirmed_by": "rule", "status": "open",
        })
    if metrics["glue_lines"] > budget["max_glue_lines"]:
        findings.append({
            "logical_id": "expansion:glue_line_budget",
            "summary": f"Layer 2 Glue line count ({metrics['glue_lines']}) exceeds budget ({budget['max_glue_lines']})",
            "evidence": {"glue_lines": metrics["glue_lines"], "max_glue_lines": budget["max_glue_lines"]},
            "confirmed_by": "rule", "status": "open",
        })
    findings.extend(check_core_reverse_imports(repo_root))
    unit_findings, unchecked = check_unregistered_units(repo_root)
    findings.extend(unit_findings)
    checked = ["expansion_guard:glue_budget", "expansion_guard:core_reverse_imports"]
    if not unchecked:
        checked.append("expansion_guard:unit_registration")
    env = fact_envelope_core.normalize_envelope("expansion_guard", "1.0.0", checked, unchecked, findings)
    return (env, {**metrics, "budget": budget})
