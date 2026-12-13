"""Property cases (性質): validation rules, static typecheck, contract keys, KP2b prompt, and TypeScript runner."""
from __future__ import annotations

import json
import shutil

import pytest

from zhiyi.pipeline import case_contract_check as CCC  # noqa: E402
from zhiyi.pipeline import exam  # noqa: E402
from zhiyi.pipeline import keypoints as KP  # noqa: E402
from zhiyi.pipeline import kp_audit_pack  # noqa: E402
from zhiyi.pipeline import property_core as P  # noqa: E402
from zhiyi.pipeline import ts_typecheck_program as TS  # noqa: E402
from zhiyi import init_product as zhiyi_init  # noqa: E402


def _case(checks):
    return {"名字": "p", "reqs": [1], "參數": [{"x": 1, "r": 4}, 2], "預期": {"性質": checks}}


def test_valid_property_case_has_no_problems():
    good = _case([
        ["", "len", 2],
        ["", "len", {"參數": "1"}],
        ["*.r", "<", {"參數": "0.r"}],
        ["0.x", "==", {"參數": "0.x"}],
        ["0", "==", {"x": 1, "r": 2}],
        ["0", "!=", {"x": 9}],
        ["*.tag", "!=", "dry"],
        ["", ">=", 0],
    ])
    assert P.case_problems("f", 1, good, "typescript") == []
    # an ordinary exact case is not a property case and is left alone
    assert P.case_problems("f", 1, {"參數": [1], "預期": 2}, "typescript") == []


@pytest.mark.parametrize("checks", [
    [],                                     # empty list
    [["a", "=="]],                          # not a triple
    [["a..b", "==", 1]],                    # bad path
    [["a", "~=", 1]],                       # unknown op
    [["a", "len", -1]],                     # bad len operand
    [["a", "len", 1.5]],
    [["a", "len", True]],                   # bool is not a valid int for len
    [["a", "len", {"x": 1}]],               # dict literal invalid for len
    [["a", "<", "x"]],                      # order op on a string
    [["a", "<", {"x": 1}]],                 # dict literal invalid for order op
    [["a", "<", True]],                     # bool invalid for order op
    [["a", "==", {"參數": "x"}]],            # argument path must start with an index
    [["a", "==", {"參數": "0.*.r"}]],        # wildcard forbidden in argument path
    [["a", "==", {"參數": "0", "多": 1}]],    # extra keys in arg ref
])
def test_bad_property_checks_are_rejected(checks):
    assert P.case_problems("f", 1, _case(checks), "typescript")


def test_property_case_rejected_outside_typescript_and_with_extra_keys():
    assert P.case_problems("f", 1, _case([["", "len", 1]]), "python")
    bad = {"參數": [], "預期": {"性質": [["", "len", 1]], "x": 1}}
    assert P.case_problems("f", 1, bad, "typescript")


def test_property_evaluator_handles_edge_cases():
    args = [{"x": 1, "r": 4}, 2]
    got = [{"x": 1, "r": 2.5}, {"x": 1, "r": 2.0}]
    assert P.property_failure(got, args, [["", "len", {"參數": "1"}], ["*.r", "<", {"參數": "0.r"}], ["0", "==", {"x": 1, "r": 2.5}]]) == ""
    assert "path not found" in P.property_failure(got, args, [["*.nope", "==", 1]])
    assert "path not found" in P.property_failure([], args, [["*.r", "<", 9]])
    assert "argument path not found" in P.property_failure(got, args, [["*.r", "<", {"參數": "9.r"}]])
    # strict bool vs int equality
    assert "failed" in P.property_failure({"ok": True}, args, [["ok", "==", 1]])
    assert P.property_failure({"ok": True}, args, [["ok", "!=", 1]]) == ""
    # NaN / Infinity via evaluate_rows must fail even on `!=`
    rows = [{
        "名字": "nan_trap",
        "對": False,
        "給了": "[null]",
        "參數": [1],
        "預期": {"性質": [["0", "!=", 0]]},
        "_raw": [None],
        "_non_finite": True,
    }]
    P.evaluate_rows(rows)
    assert rows[0]["對"] is False
    assert "NaN or Infinity" in rows[0]["給了"]
    assert "_raw" not in rows[0] and "_non_finite" not in rows[0]


def test_case_contract_and_ts_typecheck_and_kp2b_prompt():
    cases = [_case([["*.radius", "<", {"參數": "0.r"}], ["*.pos_x", "==", {"參數": "0.x"}]])]
    assert CCC.collect_expected_dict_keys(cases) == ["radius", "pos_x"]
    assert CCC.check_spec_key_coverage("split", "returns { pos_x, radius }", cases) == []
    assert CCC.check_spec_key_coverage("split", "returns { pos_x }", cases)

    lines = TS.case_lines("split", 1, cases[0], typed=True)
    assert any('__zhiyi_prop(__zhiyi_idx(__zhiyi_got_1, 0 as number), "radius");' in ln for ln in lines)
    assert any('__zhiyi_prop(__zhiyi_idx(__zhiyi_got_1, 0 as number), "pos_x");' in ln for ln in lines)

    sys_en, _ = kp_audit_pack.build_audit_messages("u", "", "", "", lang="en")
    sys_zh, _ = kp_audit_pack.build_audit_messages("u", "", "", "", lang="zh-TW")
    assert "性質" in sys_en and "性質" in sys_zh


def _ts_unit(tmp_path, monkeypatch, cases, ret_type="{ x: number, r: number }[]"):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    prod = tmp_path / "ts_app"
    unit = prod / "units" / "drop_core"
    zhiyi_init.init_product(str(prod))
    zhiyi_init.init_unit(str(unit), language="typescript")
    (prod / "structure_map.md").write_text(
        "# ts_app Structure Map\n\n## 1. Reference Structure\n- Peer.\n\n"
        "## 2. Current Structure\n- Fresh.\n\n## 3. Target Structure\n- Pure.\n\n"
        "## 4. Units\n1. drop_core (lang: typescript | deps: none): Split drops\n",
        encoding="utf-8",
    )
    (unit / "design.md").write_text(
        "# drop_core Design\n\n## Functions\n\n### split\n"
        "- 拿到：d: { x: number, r: number }, n: number\n"
        f"- 交出：{ret_type}\n"
        "- 要做的事：Return n children at d.x, each smaller than d (fields x, r).\n"
        "- 例子：split({x:1,r:4}, 2) -> two smaller drops\n\n"
        "## Requirement Coverage\n- 1: split\n",
        encoding="utf-8",
    )
    (unit / "spec.md").write_text(
        "# drop_core Specification\n\n## Goal\n- Split drops.\n\n## Requirements\n1. split returns n smaller drops at the same x.\n\n## Scope & Boundaries\n- Pure logic only.\n",
        encoding="utf-8",
    )
    path = unit / "cases_split.json"
    path.write_text(json.dumps({"函式": "split", "題": cases}), encoding="utf-8")
    KP.scaffold_prompts(unit, overwrite=True)
    return unit, path


def test_property_cases_pass_precheck_and_run_in_typescript(tmp_path, monkeypatch):
    cases = [
        _case([["", "len", {"參數": "1"}], ["*.r", "<", {"參數": "0.r"}], ["*.x", "==", {"參數": "0.x"}]]),
        {"名字": "none", "reqs": [1], "參數": [{"x": 1, "r": 4}, 0], "預期": []},
        {"名字": "dict_eq", "reqs": [1], "參數": [{"x": 1, "r": 4}, 1],
         "預期": {"性質": [["0", "==", {"x": 1, "r": 2.48}]]}},
        {"名字": "wrong", "reqs": [1], "參數": [{"x": 1, "r": 4}, 2],
         "預期": {"性質": [["*.r", ">", {"參數": "0.r"}]]}},
        {"名字": "empty star", "reqs": [1], "參數": [{"x": 1, "r": 4}, 0],
         "預期": {"性質": [["*.r", "<", 9]]}},
        {"名字": "nan_fails_neq", "reqs": [1], "參數": [{"x": 1, "r": -1}, 1],
         "預期": {"性質": [["*.r", "!=", 0]]}},
    ]
    unit, path = _ts_unit(tmp_path, monkeypatch, cases)
    from zhiyi.sandbox import backend as sandbox_backend
    if not (shutil.which("node") and sandbox_backend.is_available()):
        pytest.skip("node or sandbox backend missing")
    try:
        assert "PASS check-design" in KP.check_design(unit)
    except ValueError as exc:
        if "Creating new namespace failed" in str(exc):
            pytest.skip("bwrap nested namespace unavailable in current sandbox")
        raise

    code = (
        "export function split(d: { x: number, r: number }, n: number): { x: number, r: number }[] {\n"
        "  const out: { x: number, r: number }[] = [];\n"
        "  const r = d.r < 0 ? Number.NaN : Math.round(d.r * 0.62 * 100) / 100;\n"
        "  for (let i = 0; i < n; i++) { out.push({ x: d.x, r }); }\n"
        "  return out;\n"
        "}\n"
    )
    res = exam.check(code, str(path))
    if "Creating new namespace failed" in res.get("載入", ""):
        pytest.skip("bwrap nested namespace unavailable in current sandbox")
    assert res["題數"] == 6 and res["過了"] == 3, res
    nan_row = next(r for r in res["題"] if r["名字"] == "nan_fails_neq")
    assert nan_row["對"] is False and "NaN or Infinity" in nan_row["給了"]


def test_bad_property_case_and_typo_field_fail_check_design(tmp_path, monkeypatch):
    from zhiyi.sandbox import backend as sandbox_backend
    if not sandbox_backend.is_available():
        pytest.skip(f"check-design needs a sandbox: {sandbox_backend.probe().detail_en}")
    good = {"名字": "none", "reqs": [1], "參數": [{"x": 1, "r": 4}, 0], "預期": []}
    unit, _ = _ts_unit(tmp_path, monkeypatch, [good, _case([["*.r", "~", 1]])])
    with pytest.raises(ValueError, match="unknown op"):
        KP.check_design(unit)

    unit2, _ = _ts_unit(tmp_path, monkeypatch, [good, _case([["*.nope", "==", 1]])])
    with pytest.raises(ValueError, match="nope"):
        KP.check_design(unit2)

    unit3, _ = _ts_unit(tmp_path, monkeypatch, [good, _case([["*.r", "<", {"參數": "0.*.r"}]])])
    with pytest.raises(ValueError, match="no `\\*`"):
        KP.check_design(unit3)


def _union_ts_unit(tmp_path, monkeypatch, cases):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    prod = tmp_path / "union_app"
    unit = prod / "units" / "encounter_core"
    zhiyi_init.init_product(str(prod))
    zhiyi_init.init_unit(str(unit), language="typescript")
    (prod / "structure_map.md").write_text(
        "# union_app Structure Map\n\n## 1. Reference Structure\n- Peer.\n\n"
        "## 2. Current Structure\n- Fresh.\n\n## 3. Target Structure\n- Pure.\n\n"
        "## 4. Units\n1. encounter_core (lang: typescript | deps: none): Step encounter\n",
        encoding="utf-8",
    )
    (unit / "types.ts").write_text(
        'export type PopEvent = { type: "pop"; id: number };\n'
        'export type WashEvent = { type: "wash"; zone: number; meta: { alpha: number } };\n'
        'export type VictoryEvent = { type: "victory"; score: number };\n'
        "export type GameEvent = PopEvent | WashEvent | VictoryEvent;\n"
        "export type StepResult = { events: GameEvent[] };\n",
        encoding="utf-8",
    )
    (unit / "design.md").write_text(
        "# encounter_core Design\n\n## Functions\n\n### step\n"
        "- 拿到：zone: number\n"
        "- 交出：StepResult\n"
        "- 要做的事：Return { events } with a wash event (fields type, zone, meta, alpha) or empty list.\n"
        "- 例子：step(0) -> wash event in zone 0\n\n"
        "## Requirement Coverage\n- 1: step\n",
        encoding="utf-8",
    )
    (unit / "spec.md").write_text(
        "# encounter_core Specification\n\n## Goal\n- Step encounter.\n\n"
        "## Requirements\n1. step returns events.\n\n"
        "## Scope & Boundaries\n- Pure logic only.\n",
        encoding="utf-8",
    )
    path = unit / "cases_step.json"
    path.write_text(json.dumps({"函式": "step", "題": cases}), encoding="utf-8")
    KP.scaffold_prompts(unit, overwrite=True)
    return unit, path


def test_property_cases_support_discriminated_union_events(tmp_path, monkeypatch):
    valid_cases = [
        {"名字": "wash_event", "reqs": [1], "參數": [0],
         "預期": {"性質": [["events", "len", 1], ["events.0.type", "==", "wash"], ["events.0.zone", "==", 0], ["events.0.meta.alpha", ">", 0]]}},
        {"名字": "empty", "reqs": [1], "參數": [-1], "預期": {"events": []}},
    ]
    unit, path = _union_ts_unit(tmp_path / "ok", monkeypatch, valid_cases)
    from zhiyi.sandbox import backend as sandbox_backend
    if not (shutil.which("node") and sandbox_backend.is_available()):
        pytest.skip("node or sandbox backend missing")
    try:
        assert "PASS check-design" in KP.check_design(unit)
    except ValueError as exc:
        if "Creating new namespace failed" in str(exc):
            pytest.skip("bwrap nested namespace unavailable in current sandbox")
        raise

    code = (
        "export function step(zone: number): StepResult {\n"
        "  if (zone < 0) return { events: [] };\n"
        '  return { events: [{ type: "wash", zone, meta: { alpha: 0.5 } }] };\n'
        "}\n"
    )
    res = exam.check(code, str(path))
    if "Creating new namespace failed" in res.get("載入", ""):
        pytest.skip("bwrap nested namespace unavailable in current sandbox")
    assert res["題數"] == 2 and res["過了"] == 2, res

    typo_cases = [
        {"名字": "bad_field", "reqs": [1], "參數": [0],
         "預期": {"性質": [["events.0.nope", "==", 0]]}},
        {"名字": "empty", "reqs": [1], "參數": [-1], "預期": {"events": []}},
    ]
    unit_bad, _ = _union_ts_unit(tmp_path / "typo", monkeypatch, typo_cases)
    with pytest.raises(ValueError, match="nope"):
        KP.check_design(unit_bad)
