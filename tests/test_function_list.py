"""函式清單的檢查。跑法：python -m pytest -q tests/test_function_list.py"""

from zhiyi.pipeline import function_list as L   # noqa: E402

import pytest


@pytest.fixture(autouse=True)
def records_in_tmp(tmp_path, monkeypatch):
    """記清單的地方換到暫存的資料夾，不碰真的紀錄。這些檢查逐字讀 zh-TW 的字；英文的在最後。"""
    monkeypatch.setattr(L, "records", lambda: tmp_path / "紀錄")
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")


DESIGN = "## 函式（2 個）\nmake_a\n- 拿到：x\n- 交出：y\n\nmake_b\n- 拿到：y\n- 交出：z\n"


def test_names_from_the_standard_example():
    """標準例子（例子_condition_label.md）的排法讀得出三個函式。"""
    text = (L.PAGE.parent / "例子_condition_label.md").read_text(encoding="utf-8")
    assert L.names_in(text) == ["make_label", "save_label", "read_state"]


def test_first_time_records_then_same_design_passes(tmp_path):
    (tmp_path / "設計.md").write_text(DESIGN, encoding="utf-8")
    ok, said = L.check(tmp_path)
    assert ok and "記下函式清單（2 個）：make_a、make_b" in said
    assert L.recorded(tmp_path) == ["make_a", "make_b"]
    assert L.check(tmp_path, "make_b")[0]


def test_redefining_a_function_passes(tmp_path):
    """拿到、交出改了（重新定義）照樣收：法只管函式有哪幾個。"""
    (tmp_path / "設計.md").write_text(DESIGN, encoding="utf-8")
    L.check(tmp_path)
    (tmp_path / "設計.md").write_text(DESIGN.replace("- 拿到：y", "- 拿到：一包 {\"y\": y, \"n\": 3}"), encoding="utf-8")
    assert L.check(tmp_path, "make_b")[0]


def test_added_removed_or_renamed_function_is_refused_with_the_law(tmp_path):
    (tmp_path / "設計.md").write_text(DESIGN, encoding="utf-8")
    L.check(tmp_path)
    for changed in (DESIGN + "\nmake_c\n- 拿到：z\n", DESIGN.split("make_b")[0], DESIGN.replace("make_b", "make_b2")):
        (tmp_path / "設計.md").write_text(changed, encoding="utf-8")
        ok, said = L.check(tmp_path)
        assert not ok and "法：函式的數量定了，不能拆、不能加。" in said and "重新定義" in said


def test_sending_a_function_not_in_the_list_is_refused(tmp_path):
    (tmp_path / "設計.md").write_text(DESIGN, encoding="utf-8")
    L.check(tmp_path)
    ok, said = L.check(tmp_path, "make_c")
    assert not ok and "make_c 不在函式清單裡" in said and "法：" in said


def test_no_design_or_no_function_found(tmp_path):
    assert not L.check(tmp_path)[0]
    (tmp_path / "設計.md").write_text("隨便寫的字\n", encoding="utf-8")
    ok, said = L.check(tmp_path)
    assert not ok and "找不到函式" in said and L.record_of(tmp_path) is None


def test_record_is_not_in_the_py_folder_and_deleting_nothing_there_resets_it(tmp_path):
    """清單不記在 py 的資料夾裡：那個資料夾裡沒有東西可以刪掉重記。"""
    (tmp_path / "設計.md").write_text(DESIGN, encoding="utf-8")
    L.check(tmp_path)
    assert [p.name for p in tmp_path.iterdir() if p.name != "紀錄"] == ["設計.md"]
    (tmp_path / "設計.md").write_text(DESIGN + "\nmake_c\n- 拿到：z\n", encoding="utf-8")
    assert not L.check(tmp_path)[0]


def test_old_record_in_the_folder_is_moved_out(tmp_path):
    """11/23 以前記在 py 資料夾裡的 函式清單.json：第一次遇到就搬出去，名字照舊算數。"""
    (tmp_path / "設計.md").write_text(DESIGN, encoding="utf-8")
    (tmp_path / "函式清單.json").write_text('{"函式": ["make_a", "make_b"], "時間": "2026-11-23 15:50"}', encoding="utf-8")
    assert L.recorded(tmp_path) == ["make_a", "make_b"]
    assert not (tmp_path / "函式清單.json").exists()


def test_law_needs_no_repo_file(monkeypatch, tmp_path):
    """裝成套件後沒有 judge1.0/：法還是印得出來，不讀檔。"""
    monkeypatch.setattr(L, "PAGE", tmp_path / "不存在" / "做一支py.md")
    assert L.law().startswith("法：函式的數量定了，不能拆、不能加。")


def test_law_matches_the_page():
    """套件裡的法跟 judge1.0/做一支py.md 寫的那一行一字不差。"""
    lines = [x for x in L.PAGE.read_text(encoding="utf-8").splitlines() if x.startswith("法：")]
    assert lines == [L.law()]


def test_refusals_and_law_in_english(tmp_path, monkeypatch):
    import re
    monkeypatch.setenv("ZHIYI_LANG", "en")
    han = re.compile("[\u4e00-\u9fff]")
    ok, said = L.check(tmp_path)
    assert not ok and said.startswith("Refused:") and not han.search(said.replace("設計.md", "")), said
    (tmp_path / "設計.md").write_text(DESIGN, encoding="utf-8")
    ok, said = L.check(tmp_path)
    assert ok and said == "Function list recorded (2): make_a, make_b"
    ok, said = L.check(tmp_path, "make_c")
    assert not ok and "The Law:" in said and not han.search(said), said
