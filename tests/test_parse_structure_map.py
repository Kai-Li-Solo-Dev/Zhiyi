"""Tests for the pure structure_map_parser unit wired into kp_prep and architect_direct."""

from zhiyi.pipeline import kp_prep, structure_map_parser


VALID_EN = """# demo
## 1. Reference Structure
Studied graphlib.py.
## 2. Current Structure
Monolithic function.
## 3. Target Structure
Pure unit + thin shell.
## 4. Units
Note (not a unit): prose lines without a leading list marker must be ignored
1. core (lang: python | deps: none): core rules
2. app (lang: python | deps: core): app wiring
"""

VALID_ZH = """# 中文範例
## 1. 參考的結構
讀過 stdlib。
## 2. 現在的結構
單體函式。
## 3. 合我們需要的結構
純單元加薄殼。
## 4. 拆成的單元
備註（散文）：不該被當成單元
1、`核心`（語言：python｜依賴：無）：純規則
2、外殼（語言：python；依賴：核心、core_helper）：接線
- core_helper (lang: python | deps: -): 輔助
"""


def test_parse_valid_en_ignores_prose_lines():
    res = kp_prep.parse_structure_map(VALID_EN)
    assert res["errors"] == []
    assert [u["name"] for u in res["units"]] == ["core", "app"]
    assert res["units"][0]["deps"] == []
    assert res["units"][1]["deps"] == ["core"]


def test_parse_valid_zh_variants_and_fullwidth_punctuation():
    res = kp_prep.parse_structure_map(VALID_ZH)
    assert res["errors"] == []
    assert [u["name"] for u in res["units"]] == ["核心", "外殼", "core_helper"]
    assert res["units"][0]["deps"] == []
    assert res["units"][1]["deps"] == ["核心", "core_helper"]
    assert res["units"][2]["deps"] == []


def test_parse_catches_unread_duplicate_unknown_and_cycle_and_placeholder_helper(monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    bad = """## 1. Reference Structure
Describe a well-built peer product's layering
## 2. Current Structure
TODO: unread
## 3. Target Structure
ok
## 4. Units
1. a (lang: python | deps: b, ghost): first
2. b (lang: python | deps: a): second
3. a (lang: python | deps: b): duplicate
"""
    res = kp_prep.parse_structure_map(bad)
    joined = "\n".join(res["errors"])
    assert "沒讀" in joined
    assert "重複" in joined
    assert "未知" in joined
    assert "循環" in joined
    assert "structure-map/SKILL.md" not in joined
    perrs = structure_map_parser.placeholder_errors(bad)
    assert len(perrs) == 1 and "structure-map/SKILL.md" in perrs[0]


def test_find_placeholder_marker_tuple_order():
    txt = "請填寫一個成熟同類產品的結構拆法 then Describe a well-built peer product's layering"
    assert structure_map_parser.find_placeholder_marker(txt) == "Describe a well-built peer product's layering"
    assert structure_map_parser.find_placeholder_marker("clean text") is None
