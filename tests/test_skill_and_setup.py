"""`zhiyi skill` serves bundled skills/templates, and `zhiyi setup` makes a pip-only install pass the data_dir check."""
from __future__ import annotations

from pathlib import Path

import pytest

from zhiyi import config as zhiyi_config
from zhiyi import skill_files
from zhiyi.cli import server


def test_list_and_print_skills_and_templates(monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    names = [n for n, _ in skill_files.list_skills()]
    assert {"architect", "structure-map", "zhiyi-gate", "template/cli-tool", "template/core-and-shell"} <= set(names)
    listing = server.run_skill({})
    assert "structure-map" in listing and "template/cli-tool" in listing
    assert server.run_skill({"name": "structure-map"}).startswith("---\nname: structure-map")
    assert "Structure Map" in server.run_skill({"name": "template/cli-tool"})


def test_skill_prefers_zh_tw_file_and_rejects_unknown_or_escaping_names(monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    assert skill_files.find_skill("structure-map", "zh-TW").name == "SKILL.zh-TW.md"
    assert skill_files.find_skill("zhiyi-gate", "zh-TW").name == "SKILL.md"   # no zh-TW file -> English
    for bad in ("nope", "", "../skills/architect", "template/../x", "template/a/b"):
        assert skill_files.find_skill(bad) is None
    with pytest.raises(ValueError):
        server.run_skill({"name": "nope"})


def test_pyproject_ships_skills_and_templates_in_the_wheel():
    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert '"zhiyi.skills" = "skills"' in text and '"zhiyi.templates" = "templates"' in text
    assert '"zhiyi.skills" = ["*/*.md"]' in text and '"zhiyi.templates" = ["*/*.md"]' in text


def test_ensure_data_dir_creates_default_once_and_keeps_other_settings(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("ZHIYI_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    cfg = home / ".config" / "zhiyi" / "zhiyi.toml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text('[zhiyi]\nmode = "cloud"\n\n[models.architect]\nmode = "command"\n', encoding="utf-8")
    monkeypatch.setattr(zhiyi_config, "get_data_dir", lambda start_dir=None: None)
    made = zhiyi_config.ensure_data_dir(cfg)
    assert made == home / ".local" / "share" / "zhiyi" and made.is_dir()
    text = cfg.read_text(encoding="utf-8")
    assert 'data_dir = "~/.local/share/zhiyi"' in text and 'mode = "cloud"' in text and "[models.architect]" in text
    monkeypatch.setattr(zhiyi_config, "get_data_dir", lambda start_dir=None: made)
    assert zhiyi_config.ensure_data_dir(cfg) is None
    assert cfg.read_text(encoding="utf-8").count("data_dir") == 1


def test_set_zhiyi_key_creates_section_and_replaces_existing(tmp_path: Path):
    cfg = tmp_path / "zhiyi.toml"
    zhiyi_config._set_zhiyi_key(cfg, "lang", "en")
    assert cfg.read_text(encoding="utf-8") == '[zhiyi]\nlang = "en"\n'
    zhiyi_config._set_zhiyi_key(cfg, "lang", "zh-TW")
    zhiyi_config._set_zhiyi_key(cfg, "data_dir", "~/d")
    assert cfg.read_text(encoding="utf-8") == '[zhiyi]\ndata_dir = "~/d"\nlang = "zh-TW"\n'
    other = tmp_path / "other.toml"
    other.write_text('[models.builder]\nmode = "command"\n', encoding="utf-8")
    zhiyi_config._set_zhiyi_key(other, "lang", "en")
    assert other.read_text(encoding="utf-8") == '[zhiyi]\nlang = "en"\n\n[models.builder]\nmode = "command"\n'
