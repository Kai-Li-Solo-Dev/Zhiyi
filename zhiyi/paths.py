"""zhiyi/paths.py（原 tools/judge1/zhiyi_paths.py）：中英文雙語專案檔名相容解析（英文優先、100% 向下相容既有中文產品）。"""
from __future__ import annotations

from pathlib import Path


def _pick(base: Path, *names: str) -> Path:
    for name in names:
        cand = base / name
        if cand.exists():
            return cand
    return base / names[0]


def find_structure_map(base: Path) -> Path:
    return _pick(base, "structure_map.md", "結構圖.md")


def find_acceptance(base: Path) -> Path:
    return _pick(base, "acceptance.json", "產品驗收.json")


def find_units_dir(repo: Path) -> Path:
    return _pick(repo, "units", "py工作")


def find_spec(unit: Path) -> Path:
    return _pick(unit, "spec.md", "原話.md")


def find_design(unit: Path) -> Path:
    return _pick(unit, "design.md", "設計.md")


def find_mode_files(unit: Path) -> list[Path]:
    found: list[Path] = []
    for base in (unit.parent, unit):
        for name in ("模式.txt", "mode.txt"):
            cand = base / name
            if cand.is_file():
                found.append(cand)
    return found


def find_audit_report(unit: Path) -> Path:
    return _pick(unit, "audit_report.md", "審查報告.md")


def find_external_dir(unit: Path) -> Path:
    return _pick(unit, "external", "外面")
