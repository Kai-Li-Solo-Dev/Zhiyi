"""Bundled agent skills (skills/) and structure-map templates (templates/), readable after `pip install zhiyi`."""
from __future__ import annotations

from pathlib import Path

_PKG_DIR = Path(__file__).resolve().parent
TEMPLATE_PREFIX = "template/"


def _bundled_dir(kind: str) -> Path:
    """`kind` ("skills" or "templates") inside the installed package, else at the repo root (source checkout)."""
    inside = _PKG_DIR / kind
    return inside if inside.is_dir() else _PKG_DIR.parent / kind


def _first_line_after(text: str, key: str) -> str:
    for line in text.splitlines():
        if line.startswith(key):
            return line[len(key):].strip()
    return ""


def list_skills() -> list[tuple[str, str]]:
    """[(name, one-line description)] for every bundled skill, then every template."""
    out: list[tuple[str, str]] = []
    for skill_md in sorted(_bundled_dir("skills").glob("*/SKILL.md")):
        out.append((skill_md.parent.name, _first_line_after(skill_md.read_text(encoding="utf-8"), "description:")))
    for tpl in sorted(_bundled_dir("templates").glob("*/*.md")):
        out.append((TEMPLATE_PREFIX + tpl.stem, f"{tpl.parent.name} template"))
    return out


def _skill_path(name: str, lang: str) -> Path | None:
    folder = _bundled_dir("skills") / name
    localized = folder / "SKILL.zh-TW.md"
    if lang == "zh-TW" and localized.is_file():
        return localized
    plain = folder / "SKILL.md"
    return plain if plain.is_file() else None


def _template_path(name: str) -> Path | None:
    hits = sorted(_bundled_dir("templates").glob(f"*/{name}.md"))
    return hits[0] if hits else None


def find_skill(name: str, lang: str = "en") -> Path | None:
    """Path of one skill (`structure-map`) or template (`template/cli-tool`); None if unknown."""
    name = name.strip()
    if not name or "/" in name.removeprefix(TEMPLATE_PREFIX) or ".." in name:
        return None
    if name.startswith(TEMPLATE_PREFIX):
        return _template_path(name.removeprefix(TEMPLATE_PREFIX))
    return _skill_path(name, lang)
