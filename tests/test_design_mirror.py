"""看設計的檢查。跑法：cd ~/harness/tools/judge1 && ~/harness/.venv/bin/python -m pytest -q test_看設計.py"""

import re

import pytest

from zhiyi.pipeline import design_mirror as D   # noqa: E402


@pytest.fixture(autouse=True)
def _zh_tw(monkeypatch):
    """These checks read the zh-TW text word for word; the English output has its own tests below."""
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")


WORDS = "# 第 1 步\n\n## 這支 py 做的範圍\n把 x 變成 z。\n\n## 要求\n1. 先變成 y\n2. 再變成 z\n"
DESIGN = ("## 函式（2 個）\nmake_a\n- 拿到：x\n- 交出：y\n- 例子：(1) -> 2\n\n"
          "make_b\n- 拿到：y\n- 交出：z\n- 例子：\n  ({\"a\": 1, ...}, words) -> 3\n  (2) -> 3\n")


def folder_with(tmp_path, design, words=WORDS):
    (tmp_path / "設計.md").write_text(design, encoding="utf-8")
    (tmp_path / "原話.md").write_text(words, encoding="utf-8")
    return tmp_path


def test_says_what_it_read_and_never_passes_or_fails(tmp_path):
    """印讀到的函式、範圍和要求的原話、四個問題；整份沒有「過了」「沒過」這種判決。"""
    text = D.look(str(folder_with(tmp_path, DESIGN)))
    assert "我讀到的函式（2 個）" in text and "make_a、make_b" in text
    assert "把 x 變成 z。" in text and "1. 先變成 y" in text and "2. 再變成 z" in text
    assert text.count("？") >= 4
    assert "沒有過或不過" in text


def test_no_function_read_points_to_the_example_layout(tmp_path):
    text = D.look(str(folder_with(tmp_path, "### 1\n- 函式名：`make_a`\n- 拿到：x\n")))
    assert "我讀到的函式（0 個）" in text and "docs/pipeline-spec.md" in text


def test_requirement_without_a_function_is_named(tmp_path):
    """設計寫了「要求對到哪個函式」：沒寫的那一條、名字不在函式裡的那一條，都說出來；都寫了就說都寫了。"""
    cover = "\n## 要求對到哪個函式\n1：make_a\n2：make_c\n"
    text = D.look(str(folder_with(tmp_path, DESIGN + cover)))
    assert "要求 2 寫的名字沒有一個是系統讀到的函式：make_c" in text and "要求 1" not in text.split("要求對到")[0][-1:]
    text = D.look(str(folder_with(tmp_path, DESIGN + cover.replace("make_c", "make_b"))))
    assert "每一條要求都寫了" in text
    text = D.look(str(folder_with(tmp_path, DESIGN + "\n## 要求對到哪個函式\n1：make_a\n")))
    assert "要求 2 還沒有寫是誰在負責" in text
    text = D.look(str(folder_with(tmp_path, DESIGN + "\n## 要求對到哪個函式\n1：make_a\n2：全部的函式都只做上面這些\n")))
    assert "每一條要求都寫了" in text   # 不對到某一個函式的要求，寫了字就算寫了
    text = D.look(str(folder_with(tmp_path, DESIGN + "\n## 要求對到哪個函式\n- 1（先變成 y）：make_a\n- 2（再變成 z）：make_b\n")))
    assert "每一條要求都寫了" in text   # 號碼後面先有一段括號的說明也讀得懂


def test_count_line_only_when_the_design_says_a_different_number(tmp_path):
    """設計寫的個數跟系統讀到的不一樣才有那一行。"""
    assert D.count_line(DESIGN) is None
    more = DESIGN.replace("函式（2 個）", "函式（3 個）") + "\n### 3. make_c（收尾）\n- 函式名：make_c\n"
    line = D.count_line(more)
    assert "寫「函式（3 個）」，系統讀到 2 個：make_a、make_b" in line
    assert D.count_line("沒有寫個數的設計\nmake_a\n- 拿到：x\n") is None


def test_it_writes_nothing(tmp_path):
    folder_with(tmp_path, DESIGN)
    D.look(str(tmp_path))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["原話.md", "設計.md"]


def test_mirror_in_english_has_no_chinese(tmp_path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    words = "# Step 1\n\n## Scope\nturn x into z.\n\n## Requirements\n1. first y\n2. then z\n"
    design = "make_a\n- 拿到：x\n- 交出：y\n"
    text = D.look(folder_with(tmp_path, design, words))
    for word in ("設計.md", "原話.md", "要求對到哪個函式", "拿到"):   # file names and design-format words are data
        text = text.replace(word, "")
    assert "The functions I read (1)" in text
    assert not re.search("[\u4e00-\u9fff]", text), text


ENGLISH_SPEC = ("# Step 1\n\n## Goal\nTurn x into z.\n\n## Scope & Boundaries\nOnly x to z.\n\n## Non-goals\nNo w.\n\n"
                "## Requirements\n1. first y\nREQ-2: then z\n")


def english_unit(tmp_path, design):
    (tmp_path / "spec.md").write_text(ENGLISH_SPEC, encoding="utf-8")
    (tmp_path / "design.md").write_text(design, encoding="utf-8")
    return str(tmp_path)


def test_english_headings_are_read(tmp_path, monkeypatch):
    """A spec with English headings shows its scope, non-goals and requirements; ## Requirement Coverage is read."""
    monkeypatch.setenv("ZHIYI_LANG", "en")
    design = DESIGN + "\n## Requirement Coverage\n- REQ-1: make_a\n- REQ-2: make_b\n"
    text = D.look(english_unit(tmp_path, design))
    assert '"Scope & Boundaries" section' in text and "Only x to z." in text
    assert '"Non-goals" section' in text and "No w." in text
    assert "1. first y" in text and "2. then z" in text
    assert "Every requirement names a function." in text


def test_english_missing_coverage_names_the_english_heading(tmp_path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    text = D.look(english_unit(tmp_path, DESIGN))
    assert 'no "## Requirement Coverage" section yet' in text
    text = D.look(english_unit(tmp_path, DESIGN + "\n## Requirement Coverage\n- REQ-1: make_a\n"))
    assert "Requirement 2 does not say who is responsible yet." in text


def test_chinese_spec_reads_coverage_written_in_english(tmp_path):
    """A zh-TW spec whose design uses ## Requirement Coverage is read the same way (KP2a accepts both)."""
    cover = "\n## Requirement Coverage\n1: make_a\n2: make_b\n"
    text = D.look(str(folder_with(tmp_path, DESIGN + cover)))
    assert "每一條要求都寫了" in text
