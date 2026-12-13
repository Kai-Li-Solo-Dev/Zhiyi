"""Unit & sandbox integration tests for TypeScript and Go language support."""
from __future__ import annotations

import json
import shutil

import pytest

from zhiyi.pipeline import keypoints as KP  # noqa: E402
from zhiyi.pipeline import exam  # noqa: E402
from zhiyi.metrics import complexity  # noqa: E402
from zhiyi import init_product as zhiyi_init  # noqa: E402


def test_ts_and_go_complexity_measures():
    ts_code = """
export function addPositive(a: number, b: number): number {
  if (a < 0 || b < 0) {
    throw new Error("negative");
  }
  return a + b;
}
"""
    ts_rows = complexity.measure_ts(ts_code, "addPositive")
    assert len(ts_rows) == 1
    assert ts_rows[0]["def"] == "addPositive"
    assert ts_rows[0]["路數"] == 3
    assert ts_rows[0]["巢狀"] == 1
    assert ts_rows[0]["行數"] == 6

    go_code = """
func AddPositive(a int, b int) int {
	if a < 0 || b < 0 {
		return 0
	}
	return a + b
}
"""
    go_rows = complexity.measure_go(go_code, "AddPositive")
    assert len(go_rows) == 1
    assert go_rows[0]["def"] == "AddPositive"
    assert go_rows[0]["路數"] == 3
    assert go_rows[0]["巢狀"] == 1
    assert go_rows[0]["行數"] == 6


def test_ts_prep_precheck_and_sandbox_runner(tmp_path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    prod = tmp_path / "ts_app"
    unit = prod / "units" / "math_core"
    zhiyi_init.init_product(str(prod))
    zhiyi_init.init_unit(str(unit), language="typescript")

    assert (unit / "types.ts").is_file()
    assert exam.language_of(unit) == "typescript"

    (prod / "structure_map.md").write_text(
        "# ts_app Structure Map\n\n"
        "## 1. Reference Structure\n- Peer: lodash pure utils.\n\n"
        "## 2. Current Structure\n- Fresh TS unit.\n\n"
        "## 3. Target Structure\n- Pure TS functions.\n\n"
        "## 4. Units\n1. math_core (lang: typescript | deps: none): Pure math helpers\n",
        encoding="utf-8",
    )
    (unit / "design.md").write_text(
        "# math_core Design\n\n## Functions\n\n### addPositive\n"
        "- 拿到：a: number, b: number\n"
        "- 交出：number\n"
        "- 要做的事：Throw Error if a < 0 or b < 0; otherwise return a + b.\n"
        "- 例子：addPositive(2, 3) -> 5; addPositive(-1, 2) -> Error\n\n"
        "## Requirement Coverage\n"
        "- 1: addPositive\n"
        "- 2: addPositive\n",
        encoding="utf-8",
    )
    cases_path = unit / "cases_addPositive.json"
    cases_path.write_text(
        json.dumps({
            "函式": "addPositive",
            "題": [
                {"名字": "sum positive", "reqs": [1], "參數": [2, 3], "預期": 5},
                {"名字": "reject negative", "reqs": [2], "參數": [-1, 2], "預期": {"丟出": "Error"}},
            ],
        }),
        encoding="utf-8",
    )

    from zhiyi.sandbox import backend as sandbox_backend
    KP.scaffold_prompts(unit, overwrite=True)
    if not (shutil.which("node") and sandbox_backend.is_available()):
        pytest.skip("node or sandbox backend unavailable in this environment")
    assert "PASS check-design" in KP.check_design(unit)

    if shutil.which("node") and sandbox_backend.is_available():
        code = (
            "export function addPositive(a: number, b: number): number {\n"
            "  if (a < 0 || b < 0) { throw new Error('negative'); }\n"
            "  return a + b;\n"
            "}\n"
        )
        res = exam.check(code, str(cases_path))
        if "Creating new namespace failed" in res.get("載入", ""):
            pytest.skip("bwrap nested namespace unavailable in current sandbox")
        assert res["過了"] == 2 and res["題數"] == 2, res


def test_go_prep_precheck_and_sandbox_runner(tmp_path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    prod = tmp_path / "go_app"
    unit = prod / "units" / "math_core"
    zhiyi_init.init_product(str(prod))
    zhiyi_init.init_unit(str(unit), language="go")

    assert (unit / "types.go").is_file()
    assert exam.language_of(unit) == "go"

    (prod / "structure_map.md").write_text(
        "# go_app Structure Map\n\n"
        "## 1. Reference Structure\n- Peer: Go stdlib math helpers.\n\n"
        "## 2. Current Structure\n- Fresh Go unit.\n\n"
        "## 3. Target Structure\n- Pure Go functions.\n\n"
        "## 4. Units\n1. math_core (lang: go | deps: none): Pure math helpers\n",
        encoding="utf-8",
    )
    (unit / "design.md").write_text(
        "# math_core Design\n\n## Functions\n\n### ClampInt\n"
        "- 拿到：v int, lo int, hi int\n"
        "- 交出：int\n"
        "- 要做的事：If v < lo return lo; if v > hi return hi; otherwise return v.\n"
        "- 例子：ClampInt(5, 0, 10) -> 5; ClampInt(-2, 0, 10) -> 0\n\n"
        "## Requirement Coverage\n"
        "- 1: ClampInt\n"
        "- 2: ClampInt\n",
        encoding="utf-8",
    )
    cases_path = unit / "cases_ClampInt.json"
    cases_path.write_text(
        json.dumps({
            "函式": "ClampInt",
            "題": [
                {"名字": "in range", "reqs": [1], "參數": ["5", "0", "10"], "預期": "5"},
                {"名字": "below min", "reqs": [2], "參數": ["-2", "0", "10"], "預期": "0"},
            ],
        }),
        encoding="utf-8",
    )

    from zhiyi.sandbox import backend as sandbox_backend
    KP.scaffold_prompts(unit, overwrite=True)
    if not (shutil.which("go") and sandbox_backend.is_available()):
        pytest.skip("go or sandbox backend unavailable in this environment")
    assert "PASS check-design" in KP.check_design(unit)

    if shutil.which("go") and sandbox_backend.is_available():
        code = (
            "func ClampInt(v int, lo int, hi int) int {\n"
            "\tif v < lo {\n\t\treturn lo\n\t}\n"
            "\tif v > hi {\n\t\treturn hi\n\t}\n"
            "\treturn v\n"
            "}\n"
        )
        res = exam.check(code, str(cases_path))
        if "Creating new namespace failed" in res.get("載入", "") or res.get("載入", "").strip() == "go run 編不過／跑不起來：":
            pytest.skip("bwrap nested namespace unavailable in current sandbox")
        assert res["過了"] == 2 and res["題數"] == 2, res
