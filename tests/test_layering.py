"""CI / architectural hygiene checks for Issue #126 backed by pure layer_check_core."""
from __future__ import annotations

import json
import re
from pathlib import Path

from zhiyi.guard import layer_check_core as core

REPO_ROOT = Path(__file__).resolve().parents[1]
PKG_ROOT = REPO_ROOT / "zhiyi"

LOW_LAYERS = ["guard", "metrics", "sandbox", "config", "prep_checks", "structure_map_parser"]
HIGH_LAYERS = ["pipeline", "cli"]
PKG_NAMES = ["zhiyi", "zunft"]
PERSONAL_MARKERS = [
    "llama-build",
    "inkling-2card",
    "歷史CPT",
    "pod_loras",
    "models-scout",
    "models-gemma4e4b",
    "products/cpt",
    "SCHEDULE-li-dev",
    "/Users/",
    "/home/",
]
CONFIG_CALLS = [
    "get_slot",
    "get_tool_path",
    "load_config",
    "get_data_dir",
    "os.environ.get",
    "os.environ",
]


def test_zhiyi_package_layering_and_hygiene() -> None:
    layer_hits: list[dict] = []
    path_hits: list[dict] = []
    config_hits: list[dict] = []

    for py_file in sorted(PKG_ROOT.rglob("*.py")):
        rel = py_file.relative_to(PKG_ROOT).as_posix()
        src = py_file.read_text(encoding="utf-8")
        layer_hits.extend(
            core.check_import_layering(rel, src, LOW_LAYERS, HIGH_LAYERS, PKG_NAMES)
        )
        path_hits.extend(core.check_personal_paths(rel, src, PERSONAL_MARKERS))
        config_hits.extend(
            core.check_module_level_config_reads(rel, src, CONFIG_CALLS)
        )

    result = core.format_layer_violations(layer_hits, path_hits, config_hits)
    assert result["passed"], result["summary"]


def test_no_personal_paths_in_shell_scripts() -> None:
    hits = []
    for sh_file in sorted(PKG_ROOT.rglob("*.sh")):
        rel = sh_file.relative_to(PKG_ROOT).as_posix()
        for lineno, line in enumerate(sh_file.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for marker in PERSONAL_MARKERS:
                if marker in line:
                    hits.append(f"{rel}:{lineno} -> {marker}")
    assert hits == [], f"Personal path markers in shell scripts: {hits}"


def test_no_e402_workarounds_in_zhiyi_package() -> None:
    e402_re = re.compile(r"#\s*noqa:[^\n]*\bE402\b")
    offenders = []
    for py_file in sorted(PKG_ROOT.rglob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        if e402_re.search(src):
            offenders.append(py_file.relative_to(PKG_ROOT).as_posix())
    assert offenders == [], f"Unexpected noqa: E402 workarounds: {offenders}"


def test_layer_check_core_unit_cases_all_pass() -> None:
    unit_dir = REPO_ROOT / "units" / "layer_check_core"
    case_files = sorted(unit_dir.glob("cases_*.json"))
    assert len(case_files) > 0
    total = 0
    for cf in case_files:
        payload = json.loads(cf.read_text(encoding="utf-8"))
        fn = getattr(core, payload["函式"])
        for case in payload["題"]:
            total += 1
            args = case["參數"]
            actual = fn(*args) if isinstance(args, list) else fn(**args)
            assert actual == case["預期"], f"{payload['函式']}::{case['名字']} failed"
    assert total > 0


def test_send_sh_gemma4_falls_back_to_cloud_and_base_exits_2(tmp_path):
    """send.sh: missing local env vars fall back to cloud for gemma4, but exit 2 for gemma4-base."""
    import json
    import os
    import socket
    import stat
    import subprocess

    # Skip only if something is already listening on 127.0.0.1:8019 in this environment
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if sock.connect_ex(("127.0.0.1", 8019)) == 0:
            return

    unit = tmp_path / "u"
    unit.mkdir()
    prompt = unit / "prompt_add1.txt"
    cases = unit / "cases_add1.json"
    (unit / "import.txt").write_text("", encoding="utf-8")
    prompt.write_text("add1", encoding="utf-8")
    cases.write_text(json.dumps({"函式": "add1"}), encoding="utf-8")

    # Minimal ZHIYI_PYTHON stub so bash runs send.sh end-to-end without calling a real LLM
    marker = tmp_path / "builder_env.json"
    fake_py = tmp_path / "fake_py.sh"
    fake_py.write_text(
        f"""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if len(args) >= 2 and args[0] == "-c":
    code = args[1]
    if "get_lang" in code:
        print("en")
    elif "get_runtime_mode" in code:
        print("hybrid")
    elif "json.load" in code:
        print("add1")
    elif "passed_functions" in code:
        sys.exit(0)
    sys.exit(0)
if len(args) >= 2 and args[0] == "-m":
    mod = args[1]
    if mod == "zhiyi.pipeline.builder_direct":
        with open({str(marker)!r}, "w", encoding="utf-8") as f:
            json.dump({{
                "backend": os.environ.get("JUDGE1_DIRECT_BACKEND"),
                "writer": os.environ.get("JUDGE1_WRITER"),
            }}, f)
    sys.exit(0)
sys.exit(0)
""",
        encoding="utf-8",
    )
    fake_py.chmod(fake_py.stat().st_mode | stat.S_IXUSR)

    send_sh = REPO_ROOT / "zhiyi" / "pipeline" / "send.sh"
    base_env = {
        k: v for k, v in os.environ.items()
        if k not in {
            "ZHIYI_LLAMA_BIN",
            "ZHIYI_GEMMA4_MODEL",
            "ZHIYI_GEMMA4_LORA",
            "JUDGE1_MODEL",
            "JUDGE1_NO_FALLBACK",
            "ZHIYI_SCHEDULE_FILE",
        }
    }
    base_env["ZHIYI_PYTHON"] = str(fake_py)

    # 1) Default hybrid gemma4 without local env vars -> falls back to cloud ([models.builder])
    res_gemma4 = subprocess.run(
        ["bash", str(send_sh), str(prompt), str(cases)],
        env=base_env,
        capture_output=True,
        text=True,
        check=False,
    )
    out_gemma4 = res_gemma4.stdout + res_gemma4.stderr
    assert res_gemma4.returncode == 0, out_gemma4
    assert "falling back to the cloud Builder" in out_gemma4, out_gemma4
    assert marker.is_file(), "builder_direct was not reached after fallback"
    recorded = json.loads(marker.read_text(encoding="utf-8"))
    assert recorded["backend"] == "", recorded

    # 2) gemma4-base (ALLOW_FALLBACK=0) without local env vars -> exits 2 with clear message
    marker.unlink()
    base_only_env = {**base_env, "JUDGE1_MODEL": "gemma4-base"}
    res_base = subprocess.run(
        ["bash", str(send_sh), str(prompt), str(cases)],
        env=base_only_env,
        capture_output=True,
        text=True,
        check=False,
    )
    out_base = res_base.stdout + res_base.stderr
    assert res_base.returncode == 2, out_base
    assert "ZHIYI_LLAMA_BIN" in out_base and "ZHIYI_GEMMA4_MODEL" in out_base, out_base
    assert not marker.exists(), "gemma4-base must not fall back to builder_direct"
