"""Baseline test for the rebuilt `precheck_all` (#30): the new precheck must block at least every situation the old
one blocked.

The 46 situations below are the ones that characterized the old `precheck_all` (PR #47, closed on purpose: the
rebuild changes behavior, and the new behavior is defined by the structure map and spec, proven through the Zhiyi
pipeline — see examples/dogfood-precheck/). Here each situation states what the new precheck must do:
- `OLD_BLOCKED`: the old precheck raised an error -> the new one must raise an error too (the baseline);
- every other situation must pass, except the ones in `INTENDED_CHANGES`, each with its reason.
Messages are not compared: the new messages are new.
"""
from __future__ import annotations

import json
import platform
import shutil
import stat
from pathlib import Path

import pytest

from zhiyi.pipeline import kp_precheck

# ---------------------------------------------------------------------------
# Small helpers to write design.md and cases files
# ---------------------------------------------------------------------------

def fn_section(name, gets, gives, todo="Do the job described by the name.", extra=""):
    """One `### <name>` block in the design.md format read by parse_design_md."""
    text = f"### {name}\n- 拿到：{gets}\n- 交出：{gives}\n- 要做的事：{todo}\n"
    if extra:
        text += extra + "\n"
    return text


def design(*sections):
    return "# unit design\n\n## Functions\n\n" + "\n".join(sections)


def case(name, args, want, **more):
    item = {"名字": name, "參數": args, "預期": want}
    item.update(more)
    return item


def cases_file(fn_name, items):
    return {"函式": fn_name, "題": items}


# ---------------------------------------------------------------------------
# The cases. Each one is a unit folder.
#   lang:   written to mode.txt as `language: <lang>`
#   design: text of design.md (None = no design.md)
#   files:  extra files; dict/list values are written as JSON, str values as text
#   env:    "no_rustc" / "no_node" hide that tool from PATH lookup;
#           "harness_core": "pass" | "fail" puts a fake legacy binary next to kp_precheck.py
#   needs:  tools that must exist on this machine, else the case is skipped
# ---------------------------------------------------------------------------

PY_ADD = fn_section("add", "a: int, b: int", "int")
PY_ADD_CASES = cases_file("add", [case("normal", [1, 2], 3), case("zero", [0, 0], 0)])

CASES = {
    # ---- shared checks (all languages) ----
    "common_missing_design": {
        "lang": "python", "design": None, "files": {},
    },
    "common_design_format_error": {
        "lang": "python",
        "design": "# unit design\n\n## Functions\n\n### add\n- 拿到：a: int\n",
        "files": {},
    },
    "common_design_no_functions": {
        "lang": "python", "design": "# unit design\n\nnothing here\n", "files": {},
    },
    "common_missing_cases_file": {
        "lang": "python", "design": design(PY_ADD), "files": {},
    },
    "common_cases_bad_json": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": "{ not json"},
    },
    "common_fn_field_mismatch_only": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": cases_file("plus", PY_ADD_CASES["題"])},
    },
    "common_one_case_only": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": cases_file("add", [case("normal", [1, 2], 3)])},
    },
    "common_cases_not_list": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": {"函式": "add", "題": {"a": 1}}},
    },
    "common_many_errors_across_functions": {
        "lang": "python",
        "design": design(PY_ADD, fn_section("sub", "a: int, b: int", "int"),
                         fn_section("neg", "a: int", "int"), fn_section("mul", "a: int, b: int", "int")),
        "files": {
            "cases_add.json": cases_file("wrong_name", [case("x", [1, 2], 3)]),
            "cases_sub.json": "[",
            "cases_mul.json": cases_file("mul", [case("a", [1, 2], 2), case("b", [0, 1], 0)]),
        },
    },
    "common_unsupported_language": {
        "lang": "java", "design": design(PY_ADD), "files": {"cases_add.json": PY_ADD_CASES},
    },
    "common_lang_alias_py": {
        "lang": "py", "design": design(PY_ADD), "files": {"cases_add.json": PY_ADD_CASES},
    },
    "common_lang_uppercase_rust_no_rustc": {
        "lang": "Rust",
        "design": design(fn_section("add", "a: i32, b: i32", "i32")),
        "files": {"cases_add.json": cases_file("add", [case("a", ["1", "2"], "3"), case("b", ["0", "0"], "0")])},
        "env": {"no_rustc": True},
    },

    # ---- Rust ----
    "rust_pass": {
        "lang": "rust",
        "design": design(fn_section("add", "a: i32, b: i32", "i32"),
                         fn_section("greet", "name: &str", "String")),
        "files": {
            "cases_add.json": cases_file("add", [case("a", ["1", "2"], "3"), case("b", ["-1", "1"], "0")]),
            "cases_greet.json": cases_file("greet", [case("a", ['"x"'], '"hi x".to_string()'),
                                                     case("b", ['""'], '"hi ".to_string()')]),
        },
        "needs": ["rustc"],
    },
    "rust_pass_with_types_rs": {
        "lang": "rust",
        "design": design(fn_section("area", "p: Point", "i32")),
        "files": {
            "型別.rs": "#[derive(Debug, Clone, PartialEq)]\npub struct Point { pub x: i32, pub y: i32 }\n",
            "cases_area.json": cases_file("area", [case("a", ["Point { x: 2, y: 3 }"], "6"),
                                                   case("b", ["Point { x: 0, y: 3 }"], "0")]),
        },
        "needs": ["rustc"],
    },
    "rust_compile_error_bad_expected": {
        "lang": "rust",
        "design": design(fn_section("add", "a: i32, b: i32", "i32")),
        "files": {"cases_add.json": cases_file("add", [case("a", ["1", "2"], '"three"'), case("b", ["0", "0"], "0")])},
        "needs": ["rustc"],
    },
    "rust_result_ok_and_err": {
        "lang": "rust",
        "design": design(fn_section("parse_age", "s: &str", "Result<u32, String>")),
        "files": {"cases_parse_age.json": cases_file("parse_age", [
            case("ok", ['"12"'], "Ok(12)"), case("err", ['"x"'], 'Err("bad".to_string())')])},
        "needs": ["rustc"],
    },
    "rust_result_only_ok": {
        "lang": "rust",
        "design": design(fn_section("parse_age", "s: &str", "Result<u32, String>")),
        "files": {"cases_parse_age.json": cases_file("parse_age", [
            case("ok", ['"12"'], "Ok(12)"), case("ok2", ['"3"'], "Ok(3)")])},
        "needs": ["rustc"],
    },
    "rust_result_only_ok_no_rustc": {
        "lang": "rust",
        "design": design(fn_section("parse_age", "s: &str", "Result<u32, String>")),
        "files": {"cases_parse_age.json": cases_file("parse_age", [
            case("ok", ['"12"'], "Ok(12)"), case("ok2", ['"3"'], "Ok(3)")])},
        "env": {"no_rustc": True},
    },
    "rust_no_rustc_structure_only": {
        "lang": "rust",
        "design": design(fn_section("add", "a: i32, b: i32", "i32"), fn_section("one", "無", "i32")),
        "files": {
            "cases_add.json": cases_file("add", [case("a", ["1", "2"], "3"), case("b", ["0", "0"], "0"),
                                                 case("c", ["5", "5"], "10")]),
            "cases_one.json": cases_file("one", [case("a", [], "1"), case("b", [], "1")]),
        },
        "env": {"no_rustc": True},
    },
    "rust_case_item_not_dict": {
        "lang": "rust",
        "design": design(fn_section("add", "a: i32, b: i32", "i32")),
        "files": {"cases_add.json": cases_file("add", ["just a string", case("b", ["0", "0"], "0")])},
        "needs": ["rustc"],
    },
    "rust_no_return_type": {
        "lang": "rust",
        "design": design(fn_section("touch", "a: i32", "無")),
        "files": {"cases_touch.json": cases_file("touch", [case("a", ["1"], "()"), {"名字": "b", "參數": ["2"]}])},
        "needs": ["rustc"],
    },
    "rust_harness_core_pass": {
        "lang": "rust",
        "design": design(fn_section("add", "a: i32, b: i32", "i32")),
        "files": {"cases_add.json": cases_file("add", [case("a", ["1", "2"], "3"), case("b", ["0", "0"], "0")])},
        "env": {"harness_core": "pass"},
    },
    "rust_harness_core_fail": {
        "lang": "rust",
        "design": design(fn_section("add", "a: i32, b: i32", "i32")),
        "files": {"cases_add.json": cases_file("add", [case("a", ["1", "2"], "3"), case("b", ["0", "0"], "0")])},
        "env": {"harness_core": "fail"},
    },

    # ---- Python ----
    "python_pass": {
        "lang": "python",
        "design": design(PY_ADD, fn_section("hello", "無", "str")),
        "files": {
            "cases_add.json": PY_ADD_CASES,
            "cases_hello.json": cases_file("hello", [case("a", [], "hi"), case("b", [], "hi")]),
        },
    },
    "python_pass_with_aux_files": {
        "lang": "python", "design": design(PY_ADD),
        "files": {
            "cases_add.json": PY_ADD_CASES,
            "import.txt": "import json\nfrom os import path\nfrom . import sibling\nLIMIT = 3\n",
            "假的.py": "def helper():\n    return 1\n",
        },
    },
    "python_import_txt_syntax_error": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": PY_ADD_CASES, "import.txt": "import (\n"},
    },
    "python_import_txt_unknown_module": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": PY_ADD_CASES,
                  "import.txt": "import json, zz_no_such_module_1\nfrom zz_no_such_module_2.sub import x\n"},
    },
    "python_fake_py_syntax_error": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": PY_ADD_CASES, "假的.py": "def broken(:\n    pass\n"},
    },
    "python_non_json_param_type": {
        "lang": "python",
        "design": design(fn_section("age_on", "born: date, users_dir: Path", "int")),
        "files": {"cases_age_on.json": cases_file("age_on", [case("a", ["2000-01-01", "/x"], 1),
                                                             case("b", ["2001-01-01", "/y"], 0)])},
    },
    "python_bad_signature": {
        "lang": "python",
        "design": design(fn_section("weird", "a: int, 9b: int", "int")),
        "files": {"cases_weird.json": cases_file("weird", [case("a", [1, 2], 3), case("b", [0, 0], 0)])},
    },
    "python_case_missing_keys_and_bad_args": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": cases_file("add", [
            {"名字": "no_want", "參數": [1, 2]},
            case("args_not_list", "1,2", 3),
            case("too_many", [1, 2, 3], 6),
            case("too_few", [1], 1),
            case("ok", [1, 2], 3),
        ])},
    },
    "python_varargs_any_count": {
        "lang": "python",
        "design": design(fn_section("total", "*nums: int", "int")),
        "files": {"cases_total.json": cases_file("total", [case("a", [1, 2, 3], 6), case("b", [], 0)])},
    },
    "python_exception_formats": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": cases_file("add", [
            case("as_string", [1, 2], "ValueError: bad"),
            case("good_throw", [1, 2], {"丟出": "ValueError", "訊息": "bad"}),
            case("empty_throw", [1, 2], {"丟出": ""}),
            case("bad_message", [1, 2], {"丟出": "ValueError", "訊息": 5}),
        ])},
    },
    "python_dict_keys_not_in_spec": {
        "lang": "python",
        "design": design(fn_section("info", "a: int", "dict", todo="Return a dict with key total.")),
        "files": {"cases_info.json": cases_file("info", [
            case("a", [1], {"total": 1, "label": "x"}),
            case("b", [2], [{"rows": 2}]),
        ])},
    },
    "python_dict_keys_in_spec": {
        "lang": "python",
        "design": design(fn_section("info", "a: int", "dict", todo="Return a dict with keys total and items; each item has id.")),
        "files": {"cases_info.json": cases_file("info", [
            case("a", [1], {"total": 1, "items": [{"id": 1}]}),
            case("b", [2], {"丟出": "ValueError"}),
        ])},
    },
    "python_case_item_not_dict": {
        "lang": "python", "design": design(PY_ADD),
        "files": {"cases_add.json": cases_file("add", ["just a string", case("ok", [1, 2], 3)])},
    },

    # ---- C ----
    "c_pass": {
        "lang": "c",
        "design": design(fn_section("add", "int a, int b", "int"),
                         fn_section("reset", "Counter *c", "無"),
                         fn_section("zero", "無", "int")),
        "files": {
            "型別.h": "typedef struct { int n; } Counter;\n",
            "cases_add.json": cases_file("add", [case("a", ["1", "2"], "3"), case("b", ["0", "0"], "0")]),
            "cases_reset.json": cases_file("reset", [
                case("a", ["&c"], None, 準備="Counter c = {5};", 看="c.n"),
                case("b", ["&c"], None, 準備="Counter c = {0};", 看=["c.n", "c.n + 1"]),
            ]),
            "cases_zero.json": cases_file("zero", [case("a", [], "0"), case("b", [], "0")]),
        },
        "needs": ["gcc", "x86_64"],
    },
    "c_compile_error": {
        "lang": "c",
        "design": design(fn_section("add", "int a, int b", "int")),
        "files": {"cases_add.json": cases_file("add", [case("a", ["1", "undefined_name"], "3"),
                                                       case("b", ["0", "0"], "0")])},
        "needs": ["gcc", "x86_64"],
    },
    "c_case_item_not_dict": {
        "lang": "c",
        "design": design(fn_section("add", "int a, int b", "int")),
        "files": {"cases_add.json": cases_file("add", ["just a string", case("b", ["0", "0"], "0")])},
        "needs": ["gcc", "x86_64"],
    },

    # ---- TypeScript ----
    "ts_pass": {
        "lang": "typescript",
        "design": design(fn_section("addPositive", "a: number, b: number", "number"),
                         fn_section("sum", "...xs: number[]", "number")),
        "files": {
            "cases_addPositive.json": cases_file("addPositive", [case("a", [2, 3], 5), case("b", [1], 1)]),
            "cases_sum.json": cases_file("sum", [case("a", [1, 2, 3, 4], 10), case("b", [], 0)]),
        },
    },
    "ts_case_problems": {
        "lang": "typescript",
        "design": design(fn_section("addPositive", "a: number, b: number", "number")),
        "files": {"cases_addPositive.json": cases_file("addPositive", [
            case("too_many", [1, 2, 3], 6),
            {"名字": "no_args"},
            case("args_not_list", {"a": 1}, 1),
            case("as_string", [1, 2], "TypeError: nope"),
            case("keys", [1, 2], {"sum": 3}),
        ])},
    },
    "ts_types_file_ok": {
        "lang": "typescript",
        "design": design(fn_section("addPositive", "a: number, b: number", "number")),
        "files": {
            "types.ts": "const LIMIT = 3;\n",
            "cases_addPositive.json": cases_file("addPositive", [case("a", [2, 3], 5), case("b", [0, 0], 0)]),
        },
        "needs": ["node"],
    },
    "ts_types_file_error": {
        "lang": "typescript",
        "design": design(fn_section("addPositive", "a: number, b: number", "number")),
        "files": {
            "types.ts": "const = ;\n",
            "cases_addPositive.json": cases_file("addPositive", [case("a", [2, 3], 5), {"名字": "x"}]),
        },
        "needs": ["node"],
    },
    "ts_types_file_error_no_node": {
        "lang": "typescript",
        "design": design(fn_section("addPositive", "a: number, b: number", "number")),
        "files": {
            "types.ts": "const = ;\n",
            "cases_addPositive.json": cases_file("addPositive", [case("a", [2, 3], 5), case("b", [0, 0], 0)]),
        },
        "env": {"no_node": True},
    },

    # ---- Go ----
    "go_pass": {
        "lang": "go",
        "design": design(fn_section("Add", "a int, b int", "int")),
        "files": {"cases_Add.json": cases_file("Add", [case("a", [1, 2], 3), case("b", [1, 2, 3], 3)])},
    },
    "go_case_problems": {
        "lang": "go",
        "design": design(fn_section("Add", "a int, b int", "int")),
        "files": {"cases_Add.json": cases_file("Add", [
            {"名字": "no_want", "參數": [1, 2]},
            case("args_not_list", "1", 1),
            case("as_string", [1, 2], "ValueError: not checked in go"),
        ])},
    },
}


# ---------------------------------------------------------------------------
# Build the folder, run precheck_all, normalize the result
# ---------------------------------------------------------------------------

def _missing_needs(needs):
    missing = []
    for need in needs:
        if need == "x86_64":
            if platform.machine() not in ("x86_64", "AMD64"):
                missing.append(need)   # gcc is called with -mavx2 -mfma
        elif shutil.which(need) is None:
            missing.append(need)
    return missing


def _write_unit(root, spec):
    unit = root / "unit"
    unit.mkdir(parents=True)
    (unit / "mode.txt").write_text(f"language: {spec['lang']}\n", encoding="utf-8")
    if spec["design"] is not None:
        (unit / "design.md").write_text(spec["design"], encoding="utf-8")
    for name, content in spec["files"].items():
        if isinstance(content, str):
            text = content
        else:
            text = json.dumps(content, ensure_ascii=False, indent=2)
        (unit / name).write_text(text, encoding="utf-8")
    return unit


def _fake_harness_core(mode):
    """A fake legacy `harness_core` binary next to kp_precheck.py (the first place it is looked for)."""
    path = Path(kp_precheck.__file__).resolve().parent / "harness_core"
    if path.exists():
        pytest.skip("a real harness_core is present; this case needs to control it")
    if mode == "pass":
        body = '#!/bin/sh\necho "core ok: $1 $(basename "$2")"\n'
    else:
        body = '#!/bin/sh\necho "core says no" >&2\nexit 3\n'
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def run_case(spec, root, monkeypatch):
    """Build one unit folder, run precheck_all on it, return the raw result dict."""
    env = spec.get("env", {})
    unit = _write_unit(root, spec)

    hidden = set()
    if env.get("no_rustc"):
        hidden.add("rustc")
    if env.get("no_node"):
        hidden.add("node")
    if hidden:
        real_which = shutil.which
        monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name in hidden else real_which(name, *a, **k))

    core = _fake_harness_core(env["harness_core"]) if env.get("harness_core") else None
    try:
        try:
            out = kp_precheck.precheck_all(str(unit))
            result = {"kind": "pass", "message": out}
        except Exception as e:   # noqa: BLE001 - every exception type is part of the behavior
            result = {"kind": "error", "type": type(e).__name__, "message": str(e)}
        result["message"] = result["message"].replace(str(unit.resolve()), "<UNIT>")
        return result
    finally:
        if core is not None:
            core.unlink(missing_ok=True)




from zhiyi.sandbox.agent_entry import BWRAP_MISSING   # noqa: E402
from zhiyi.sandbox import backend as sandbox_backend   # noqa: E402

# The new precheck runs every case through the language's own compiler / runtime, so it needs that tool.
LANGUAGE_TOOLS = {"rust": ["rustc"], "c": ["gcc", "x86_64"], "typescript": ["node", "tsc"], "go": ["go"]}

# What the old precheck blocked (from its golden answers).
OLD_BLOCKED = {
    "c_case_item_not_dict", "c_compile_error", "common_cases_bad_json", "common_cases_not_list",
    "common_design_format_error", "common_design_no_functions", "common_fn_field_mismatch_only",
    "common_many_errors_across_functions", "common_missing_cases_file", "common_missing_design",
    "common_one_case_only", "common_unsupported_language", "go_case_problems", "python_bad_signature",
    "python_case_item_not_dict", "python_case_missing_keys_and_bad_args", "python_dict_keys_not_in_spec",
    "python_exception_formats", "python_fake_py_syntax_error", "python_import_txt_syntax_error",
    "python_import_txt_unknown_module", "python_non_json_param_type", "rust_case_item_not_dict",
    "rust_compile_error_bad_expected", "rust_harness_core_fail", "ts_case_problems", "ts_types_file_error",
}

# Situations whose outcome changes on purpose: name -> (new outcome, reason).
INTENDED_CHANGES = {
    "common_lang_uppercase_rust_no_rustc": ("error", "a missing compiler is an error, not a silent structure-only PASS"),
    "rust_no_rustc_structure_only": ("error", "a missing compiler is an error, not a silent structure-only PASS"),
    "rust_result_only_ok_no_rustc": ("error", "a missing compiler is an error, not a silent structure-only PASS"),
    "ts_types_file_error_no_node": ("error", "a missing node is an error, not a silent PASS"),
    "go_pass": ("error", "case b calls Add(a, b) with 3 arguments; the old precheck never compiled Go cases"),
    "ts_pass": ("error", "case b calls addPositive(a, b) with 1 argument; tsc now type-checks TypeScript cases"),
    "rust_no_return_type": ("error", "case b has no 預期; the real exam would compile `got == (None)` and fail too"),
    "python_pass_with_aux_files": ("error", "import.txt has `from . import sibling`; the real exam cannot load it either"),
    "c_pass": ("error", "a single-string 看 is not one of the two shapes real C cases use (no 看, or 看/預期 lists)"),
    "rust_harness_core_fail": ("pass", "the old block came from a fake legacy harness_core binary; that path is gone and the cases are valid"),
}


def expected_outcome(name):
    if name in INTENDED_CHANGES:
        return INTENDED_CHANGES[name][0]
    return "error" if name in OLD_BLOCKED else "pass"


def test_every_old_block_is_still_blocked_or_explained():
    """The baseline itself: nothing the old precheck blocked may silently pass now."""
    unexplained = [n for n in OLD_BLOCKED if expected_outcome(n) != "error" and n not in INTENDED_CHANGES]
    assert unexplained == []
    assert set(INTENDED_CHANGES) <= set(CASES) and OLD_BLOCKED <= set(CASES)


@pytest.mark.parametrize("name", sorted(CASES))
def test_new_precheck_outcome(name, tmp_path, monkeypatch):
    spec = CASES[name]
    hides_tools = bool(spec.get("env", {}).get("no_rustc") or spec.get("env", {}).get("no_node"))
    needs = list(spec.get("needs", []))
    if not hides_tools:
        needs += LANGUAGE_TOOLS.get(spec["lang"].lower(), [])
    missing = _missing_needs(needs)
    if missing:
        pytest.skip(f"needs {missing}")
    result = run_case(spec, tmp_path, monkeypatch)
    if result["kind"] == "error" and (BWRAP_MISSING in result["message"] or (not sandbox_backend.is_available() and sandbox_backend.probe().detail_en in result["message"])):
        pytest.skip("needs sandbox backend: without it every sandboxed case stops with SandboxUnavailableError")
    assert result["kind"] == expected_outcome(name), result
    if result["kind"] == "error":
        assert result["type"] == "ValueError", result   # no more crashes (the old one raised AttributeError)
