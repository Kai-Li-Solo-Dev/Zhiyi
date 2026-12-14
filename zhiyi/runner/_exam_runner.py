"""Sandboxed cases.json / preset exam runner and safe unit module path resolver (Layer 2)."""

import json
import os
from typing import Any

from zhiyi.lang.presets import list_lang_presets, probe_preset_tools, resolve_lang_preset
from zhiyi.runner._config_mgr import resolve_effective_config
from zhiyi.sandbox.runner import SandboxError, exec_step

_SANDBOX_EXAM_SCRIPT: str = """import contextlib, io, json, os, runpy, sys

def _main():
    mod_path, cases_path = sys.argv[1], sys.argv[2]
    sys.path.insert(0, os.getcwd())
    with open(cases_path, "r", encoding="utf-8") as fh:
        cases = json.load(fh).get("cases", [])
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            ns = runpy.run_path(mod_path)
    except Exception as exc:
        print(json.dumps({
            "passed": 0, "total": len(cases),
            "failures": [f"module_load_error: {type(exc).__name__}: {exc}"],
        }))
        return
    exc_map = {"ValueError": ValueError, "TypeError": TypeError, "KeyError": KeyError, "RuntimeError": RuntimeError}
    passed, failures = 0, []
    for c in cases:
        fn = ns.get(c["function"])
        if not callable(fn):
            failures.append(f"{c['id']}: missing function {c['function']}")
            continue
        exc_type = exc_map.get(c.get("raises")) if c.get("raises") else None
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                got = fn(*c.get("args", []), **c.get("kwargs", {}))
            if exc_type is not None or got != c.get("expected"):
                failures.append(f"{c['id']}: mismatch")
            else:
                passed += 1
        except Exception as exc:
            if exc_type is not None and isinstance(exc, exc_type):
                passed += 1
            else:
                failures.append(f"{c['id']}: unexpected {type(exc).__name__}")
    print(json.dumps({"passed": passed, "total": len(cases), "failures": failures}))

_main()
"""


def _validate_unit_name(unit: Any) -> str | None:
    """Validate unit identifier against path traversal or empty values."""
    if not isinstance(unit, str):
        return "invalid unit name"
    clean = unit.strip()
    if not clean or clean in (".", "..") or "/" in clean or "\\" in clean or ".." in clean:
        return "invalid unit name"
    return None


def _validate_rel_subpath(
    root: str, raw_rel: str, label: str
) -> tuple[str, str, str | None]:
    """Validate a relative path stays strictly inside repo_root after realpath."""
    if not isinstance(raw_rel, str) or not raw_rel.strip():
        return ("", "", f"invalid {label}: empty path")
    clean = raw_rel.strip()
    if clean == "." or os.path.isabs(clean):
        return ("", "", f"invalid {label}: must be a relative subpath")
    real_root = os.path.realpath(root)
    real_target = os.path.realpath(os.path.join(real_root, clean))
    try:
        common = os.path.commonpath([real_root, real_target])
    except ValueError:
        return ("", "", f"invalid {label}: path escapes repo root")
    if real_target == real_root or common != real_root:
        return ("", "", f"invalid {label}: path escapes repo root")
    return (os.path.relpath(real_target, real_root), real_target, None)


def resolve_unit_lang(
    repo_root: str, unit: str, cfg: dict[str, Any], rel_mod: str | None = None
) -> str:
    """Resolve unit language via lang.txt > rel_mod extension > harness.default_lang > python."""
    lang_file = os.path.join(os.path.realpath(repo_root), "units", unit.strip(), "lang.txt")
    if os.path.isfile(lang_file):
        try:
            with open(lang_file, "r", encoding="utf-8") as fh:
                raw_lang = fh.read().strip().lower()
            if raw_lang:
                return raw_lang
        except OSError:
            pass
    if rel_mod:
        ext = os.path.splitext(rel_mod)[1].lower()
        if ext:
            for name in list_lang_presets(cfg):
                try:
                    preset = resolve_lang_preset(name, cfg)
                except ValueError:
                    continue
                if ext in [e.lower() for e in preset["extensions"]]:
                    return name
    harness = cfg.get("harness") if isinstance(cfg, dict) else {}
    default_lang = harness.get("default_lang") if isinstance(harness, dict) else None
    return default_lang.strip().lower() if isinstance(default_lang, str) and default_lang.strip() else "python"


def resolve_unit_module_path(repo_root: str, unit: str) -> tuple[str, str, str | None]:
    """Resolve unit target module path via module_path.txt override or target_src_root + lang preset."""
    unit_err = _validate_unit_name(unit)
    if unit_err is not None:
        return ("", "", unit_err)
    clean_unit = unit.strip()
    root = os.path.realpath(repo_root)
    override_path = os.path.join(root, "units", clean_unit, "module_path.txt")
    if os.path.isfile(override_path):
        try:
            with open(override_path, "r", encoding="utf-8") as fh:
                override_rel = fh.read().strip()
        except OSError as exc:
            return ("", "", f"failed to read module_path.txt: {exc}")
        return _validate_rel_subpath(root, override_rel, "module_path.txt")
    eff = resolve_effective_config(root)
    if not eff["ok"]:
        return ("", "", eff["error"] or "failed to resolve configuration")
    cfg = eff["config"]
    harness = cfg.get("harness", {})
    if not isinstance(harness, dict):
        return ("", "", "invalid [harness] section in zhiyi.toml")
    raw_root = harness.get("target_src_root", "src")
    if not isinstance(raw_root, str) or not raw_root.strip():
        return ("", "", "invalid target_src_root in zhiyi.toml")
    unit_lang = resolve_unit_lang(root, clean_unit, cfg)
    try:
        preset = resolve_lang_preset(unit_lang, cfg)
    except ValueError as exc:
        return ("", "", str(exc))
    rel_mod = os.path.join(raw_root.strip(), f"{clean_unit}{preset['extensions'][0]}")
    return _validate_rel_subpath(root, rel_mod, "target_src_root")


def _parse_exam_output(step: dict[str, Any]) -> tuple[int, int, list[str]]:
    """Parse JSON summary emitted by the sandboxed exam runner process."""
    if step.get("timed_out"):
        return (0, 0, ["exam_timed_out"])
    if not step.get("ok"):
        detail = (step.get("stderr") or step.get("stdout") or "sandbox_exit_nonzero").strip()
        return (0, 0, [f"exam_runner_failed: {detail}"])
    try:
        parsed = json.loads(step.get("stdout", "").strip())
    except (json.JSONDecodeError, TypeError):
        return (0, 0, ["invalid_exam_output"])
    if not isinstance(parsed, dict):
        return (0, 0, ["invalid_exam_output"])
    passed, total, failures = parsed.get("passed"), parsed.get("total"), parsed.get("failures")
    if (
        not isinstance(passed, int) or isinstance(passed, bool)
        or not isinstance(total, int) or isinstance(total, bool)
        or not isinstance(failures, list)
    ):
        return (0, 0, ["invalid_exam_output"])
    return (passed, total, [str(f) for f in failures])


def run_sandboxed_exam(
    repo_root: str, mod_path: str, cases_path: str, timeout_s: float = 30.0
) -> tuple[int, int, list[str]]:
    """Execute unit cases.json against mod_path inside zhiyi.sandbox.runner.exec_step."""
    real_root = os.path.realpath(repo_root)
    try:
        step = exec_step(
            argv=["python3", "-c", _SANDBOX_EXAM_SCRIPT, os.path.realpath(mod_path), os.path.realpath(cases_path)],
            cwd=real_root,
            timeout_s=timeout_s,
        )
    except (SandboxError, ValueError, OSError) as exc:
        return (0, 0, [f"sandbox_error: {exc}"])
    return _parse_exam_output(step)


def _render_preset_argv(cmd: list[str], target_rel: str) -> list[str]:
    """Substitute exact '{target}' tokens with target_rel without shell expansion."""
    return [target_rel if tok == "{target}" else tok for tok in cmd]


def run_preset_build_checks(
    repo_root: str, preset: dict[str, Any], target_rel: str, timeout_s: float = 60.0
) -> dict[str, Any]:
    """Run preset probe, check_cmd, and test_cmd inside the sandbox with preset sandbox_env."""
    probe = probe_preset_tools(preset)
    if not probe["available"]:
        return {
            "status": "unchecked", "ok": False, "check": None, "test": None, "failures": [],
            "unchecked": [{"item": f"lang_probe:{preset['lang']}", "reason": f"missing_tools: {', '.join(probe['missing'])}"}],
        }
    real_root = os.path.realpath(repo_root)
    env = preset["sandbox_env"]
    try:
        check_step = exec_step(
            argv=_render_preset_argv(preset["check_cmd"], target_rel),
            cwd=real_root, timeout_s=timeout_s, extra_env=env,
        )
    except (SandboxError, ValueError, OSError) as exc:
        return {"status": "failed", "ok": False, "unchecked": [], "check": None, "test": None, "failures": [f"check_cmd_error: {exc}"]}
    if not check_step.get("ok"):
        detail = (check_step.get("stderr") or check_step.get("stdout") or "check_cmd_failed").strip()
        return {"status": "failed", "ok": False, "unchecked": [], "check": check_step, "test": None, "failures": [f"check_cmd_failed: {detail}"]}
    try:
        test_step = exec_step(
            argv=_render_preset_argv(preset["test_cmd"], target_rel),
            cwd=real_root, timeout_s=timeout_s, extra_env=env,
        )
    except (SandboxError, ValueError, OSError) as exc:
        return {"status": "failed", "ok": False, "unchecked": [], "check": check_step, "test": None, "failures": [f"test_cmd_error: {exc}"]}
    failures: list[str] = []
    if not test_step.get("ok"):
        detail = (test_step.get("stderr") or test_step.get("stdout") or "test_cmd_failed").strip()
        failures.append(f"test_cmd_failed: {detail}")
    ok = not failures
    return {"status": "passed" if ok else "failed", "ok": ok, "unchecked": [], "check": check_step, "test": test_step, "failures": failures}
