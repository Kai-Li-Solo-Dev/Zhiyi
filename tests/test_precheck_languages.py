"""Shared verification table for the KP2a empty-shell precheck (#30).

Every language takes the same situations, through the same path (a stub that stops with ZHIYI_STUB, run by the
normal exam runner). A situation a language cannot catch is written down as a KNOWN GAP, not hidden; if a gap
starts being caught, this test fails so the table gets updated.

Gaps today, and why (the language's own nature, not the harness):
- wrong expected type: Python (dynamic types; the stub stops before the expected value is touched),
  C (gcc only warns when an int is compared with a string), Go (the comparison is reflect.DeepEqual(any, any)).
- broken literal: not expressible in Python / TypeScript cases, whose arguments are JSON values.
"""
from __future__ import annotations

import json
import platform
import shutil

import pytest

from zhiyi.pipeline import kp_precheck

# language -> (params in design.md, return type, good arguments, good expected, tools it needs)
LANGS = {
    "python": ("a: int, b: int", "int", [1, 2], 3, []),
    "rust": ("a: i32, b: i32", "i32", ["1", "2"], "3", ["rustc"]),
    "c": ("int a, int b", "int", ["1", "2"], "3", ["gcc"]),
    "typescript": ("a: number, b: number", "number", [1, 2], 3, ["node", "tsc"]),
    "go": ("a int, b int", "int", ["1", "2"], "3", ["go"]),
}

# situation -> {language: argument list or expected value that makes the case wrong}
BAD = {
    "too_many_args": {"python": [1, 2, 3], "rust": ["1", "2", "3"], "c": ["1", "2", "3"], "typescript": [1, 2, 3], "go": ["1", "2", "3"]},
    "too_few_args": {"python": [1], "rust": ["1"], "c": ["1"], "typescript": [1], "go": ["1"]},
    "wrong_expected_type": {"python": "x", "rust": '"x"', "c": '"x"', "typescript": "x", "go": '"x"'},
    "broken_literal": {"rust": ["1 +", "2"], "c": ["1 +", "2"], "go": ["1 +", "2"]},
}

KNOWN_GAPS = {("wrong_expected_type", "python"), ("wrong_expected_type", "c"), ("wrong_expected_type", "go")}


def _skip_without_tools(lang):
    missing = [t for t in LANGS[lang][4] if shutil.which(t) is None]
    if lang == "c" and platform.machine() not in ("x86_64", "AMD64"):
        missing.append("x86_64")   # the exam compiles C with -mavx2 -mfma
    if missing:
        pytest.skip(f"needs {missing}")


def _unit(tmp_path, lang, cases):
    gets, ret = LANGS[lang][0], LANGS[lang][1]
    unit = tmp_path / "unit"
    unit.mkdir()
    (unit / "mode.txt").write_text(f"language: {lang}\n", encoding="utf-8")
    (unit / "design.md").write_text(f"# unit\n\n### add\n- 拿到：{gets}\n- 交出：{ret}\n- 要做的事：Return a + b.\n", encoding="utf-8")
    (unit / "cases_add.json").write_text(json.dumps({"函式": "add", "題": cases}, ensure_ascii=False), encoding="utf-8")
    return unit


from zhiyi.sandbox.agent_entry import BWRAP_MISSING   # noqa: E402
from zhiyi.sandbox import backend as sandbox_backend   # noqa: E402


def _outcome(unit):
    try:
        kp_precheck.precheck_all(str(unit))
        return "pass"
    except sandbox_backend.SandboxUnavailableError:
        pytest.skip("needs sandbox backend: without it every sandboxed case stops with SandboxUnavailableError")
    except ValueError as e:
        if BWRAP_MISSING in str(e) or (not sandbox_backend.is_available() and sandbox_backend.probe().detail_en in str(e)):
            pytest.skip("needs sandbox backend: without it every sandboxed case stops with SandboxUnavailableError")
        return "error"


def _good(lang, name):
    return {"名字": name, "參數": LANGS[lang][2], "預期": LANGS[lang][3]}


@pytest.mark.parametrize("lang", sorted(LANGS))
def test_good_cases_reach_the_stub(lang, tmp_path):
    _skip_without_tools(lang)
    assert _outcome(_unit(tmp_path, lang, [_good(lang, "a"), _good(lang, "b")])) == "pass"


@pytest.mark.parametrize("situation,lang", [(s, lang) for s in sorted(BAD) for lang in sorted(LANGS) if lang in BAD[s]])
def test_bad_case(situation, lang, tmp_path):
    _skip_without_tools(lang)
    bad = BAD[situation][lang]
    case = {"名字": situation, "參數": LANGS[lang][2], "預期": bad} if situation == "wrong_expected_type" else \
        {"名字": situation, "參數": bad, "預期": LANGS[lang][3]}
    got = _outcome(_unit(tmp_path, lang, [_good(lang, "a"), case]))
    want = "pass" if (situation, lang) in KNOWN_GAPS else "error"
    assert got == want, f"{situation} in {lang}: {got} (update KNOWN_GAPS if a gap is now caught)"


def test_missing_tool_is_an_error(tmp_path, monkeypatch):
    real_which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "tsc" else real_which(name, *a, **k))
    with pytest.raises(ValueError, match="tsc"):
        kp_precheck.precheck_all(str(_unit(tmp_path, "typescript", [_good("typescript", "a"), _good("typescript", "b")])))


def test_doctor_reports_missing_language_tool(monkeypatch):
    from zhiyi import doctor
    real_which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "tsc" else real_which(name, *a, **k))
    item = doctor._language_tools_check("en")
    assert item["status"] == "WARN" and "TypeScript (tsc)" in item["detail"]
