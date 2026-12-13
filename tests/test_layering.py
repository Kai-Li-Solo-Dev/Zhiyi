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


SEND_SH = REPO_ROOT / "zhiyi" / "pipeline" / "send.sh"
_LOCAL_ENV_KEYS = {
    "ZHIYI_LLAMA_BIN", "ZHIYI_GEMMA4_MODEL", "ZHIYI_GEMMA4_LORA",
    "JUDGE1_MODEL", "JUDGE1_NO_FALLBACK", "ZHIYI_SCHEDULE_FILE",
}


def _port_in_use(port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _send_sh_harness(tmp_path, served_model: str = ""):
    """Unit files, a fake ZHIYI_PYTHON (no real LLM) and a marker that records when builder_direct is reached."""
    import os
    import stat

    unit = tmp_path / "u"
    unit.mkdir()
    prompt = unit / "prompt_add1.txt"
    cases = unit / "cases_add1.json"
    (unit / "import.txt").write_text("", encoding="utf-8")
    prompt.write_text("add1", encoding="utf-8")
    cases.write_text(json.dumps({"函式": "add1"}), encoding="utf-8")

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
    elif "model_path" in code:
        print({served_model!r})
    elif "json.load" in code:
        print("add1")
    sys.exit(0)
if len(args) >= 2 and args[0] == "-m" and args[1] == "zhiyi.pipeline.builder_direct":
    with open({str(marker)!r}, "w", encoding="utf-8") as f:
        json.dump({{"backend": os.environ.get("JUDGE1_DIRECT_BACKEND"),
                    "writer": os.environ.get("JUDGE1_WRITER")}}, f)
sys.exit(0)
""",
        encoding="utf-8",
    )
    fake_py.chmod(fake_py.stat().st_mode | stat.S_IXUSR)
    env = {k: v for k, v in os.environ.items() if k not in _LOCAL_ENV_KEYS}
    env["ZHIYI_PYTHON"] = str(fake_py)
    return prompt, cases, env, marker


def _run_send_sh(prompt, cases, env):
    import subprocess

    res = subprocess.run(
        ["bash", str(SEND_SH), str(prompt), str(cases)],
        env=env, capture_output=True, text=True, check=False, timeout=120,
    )
    return res.returncode, res.stdout + res.stderr


def test_send_sh_gemma4_falls_back_to_cloud_and_base_exits_2(tmp_path):
    """send.sh: missing local env vars fall back to cloud for gemma4, but exit 2 for gemma4-base."""
    import pytest

    if _port_in_use(8019):
        pytest.skip("something is already listening on 127.0.0.1:8019")
    prompt, cases, env, marker = _send_sh_harness(tmp_path)

    # 1) Default hybrid gemma4 without local env vars -> falls back to cloud ([models.builder])
    rc, out = _run_send_sh(prompt, cases, env)
    assert rc == 0, out
    assert "falling back to the cloud Builder" in out, out
    assert marker.is_file(), "builder_direct was not reached after fallback"
    assert json.loads(marker.read_text(encoding="utf-8"))["backend"] == "", out

    # 2) gemma4-base (ALLOW_FALLBACK=0) without local env vars -> exits 2 with clear message
    marker.unlink()
    rc, out = _run_send_sh(prompt, cases, {**env, "JUDGE1_MODEL": "gemma4-base"})
    assert rc == 2, out
    assert "ZHIYI_LLAMA_BIN" in out and "ZHIYI_GEMMA4_MODEL" in out, out
    assert not marker.exists(), "gemma4-base must not fall back to builder_direct"


def test_send_sh_accepts_llama_bin_as_command_name_on_path(tmp_path):
    """ZHIYI_LLAMA_BIN may be a bare command name found on PATH, not only an absolute path."""
    import os

    import pytest

    if _port_in_use(8019):
        pytest.skip("something is already listening on 127.0.0.1:8019")
    prompt, cases, env, marker = _send_sh_harness(tmp_path)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake_llama = bindir / "llama-server"
    fake_llama.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake_llama.chmod(0o755)
    # Point at a model file that does not exist: the run then stops at the model-file check, which comes
    # right after the binary check, so reaching it proves the binary was found (no server is started).
    missing_gguf = tmp_path / "missing.gguf"
    env = {
        **env,
        "PATH": f"{bindir}{os.pathsep}{env.get('PATH', '')}",
        "ZHIYI_GEMMA4_MODEL": str(missing_gguf),
        "JUDGE1_MODEL": "gemma4-base",
    }
    rc, out = _run_send_sh(prompt, cases, {**env, "ZHIYI_LLAMA_BIN": "llama-server"})
    assert "llama binary not found" not in out, out
    assert "model file not found" in out and str(missing_gguf) in out, out
    assert rc == 1 and not marker.exists(), out

    # A bare name that is not on PATH is still refused up front.
    rc, out = _run_send_sh(prompt, cases, {**env, "ZHIYI_LLAMA_BIN": "no-such-llama-server"})
    assert rc == 2 and "llama binary not found" in out, out


def test_send_sh_never_uses_unverifiable_server_on_8019_without_local_config(tmp_path):
    """No local env vars + some model already on :8019 -> never use it unchecked (cloud for gemma4, exit 2 for base)."""
    import http.server
    import threading

    import pytest

    if _port_in_use(8019):
        pytest.skip("something is already listening on 127.0.0.1:8019")

    class _Fake(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"model_path": "/x/OTHER-model.gguf"}).encode())

        def log_message(self, *args):
            pass

    try:
        srv = http.server.HTTPServer(("127.0.0.1", 8019), _Fake)
    except OSError:
        pytest.skip("cannot bind 127.0.0.1:8019")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        prompt, cases, env, marker = _send_sh_harness(tmp_path, served_model="OTHER-model.gguf")

        rc, out = _run_send_sh(prompt, cases, {**env, "JUDGE1_MODEL": "gemma4-base"})
        assert rc == 2, out
        assert not marker.exists(), "gemma4-base must not run against an unverified model on :8019"

        rc, out = _run_send_sh(prompt, cases, env)
        assert rc == 0, out
        assert "falling back to the cloud Builder" in out, out
        assert json.loads(marker.read_text(encoding="utf-8"))["backend"] == "", out
    finally:
        srv.shutdown()
        srv.server_close()
