import ast
import io
import json
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zhiyi.bridges import probe_all_bridges, run_zhiyienv, run_zhiyilink, run_zhiyimap
from zhiyi.cli import handle_mcp_request, list_mcp_tools, main as cli_main_fn, render_board_html
from zhiyi.core import complexity_core, fact_envelope_core
from zhiyi.lang import get_adapter, list_adapters
from zhiyi.plugins.local_zone import (
    evaluate_post_flight,
    evaluate_pre_flight,
    validate_station_config,
)
from zhiyi.runner import (
    ModelDispatchError,
    dispatch_role_call,
    run_check_prep,
    run_doctor,
    run_init,
    run_status,
    run_verify,
    verify_and_record_auditor_report,
)
from zhiyi.sandbox import SandboxError, exec_step, probe_sandbox_backend


class TestZhiyiVNextGlue(unittest.TestCase):
    def test_glue_discipline_stdlib_and_line_limits(self):
        stdlib = set(sys.stdlib_module_names)
        glue_dirs = ["sandbox", "lang", "bridges", "runner", "cli", "plugins"]
        py_files = []
        for d in glue_dirs:
            py_files.extend(sorted((ROOT / "zhiyi" / d).rglob("*.py")))
        self.assertGreaterEqual(len(py_files), 20)

        for path in py_files:
            src = path.read_text(encoding="utf-8")
            lines = src.splitlines()
            self.assertLessEqual(len(lines), 300, f"{path} exceeds 300 lines ({len(lines)})")
            self.assertNotIn("shell=True", src, f"{path} must not use shell=True")
            self.assertNotIn("send.sh", src, f"{path} must not reference send.sh")

            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertTrue(top == "zhiyi" or top in stdlib, f"{path}: non-stdlib {alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    top = mod.split(".")[0]
                    if node.level == 0 and mod:
                        self.assertTrue(top == "zhiyi" or top in stdlib, f"{path}: non-stdlib {mod}")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fn_lines = [ln for ln in lines[node.lineno - 1 : node.end_lineno] if ln.strip()]
                    self.assertLessEqual(
                        len(fn_lines), 40, f"{path}:{node.name} has {len(fn_lines)} non-empty lines (>40)"
                    )

        # local_zone gate_core.py must strictly pass Core complexity limits
        gate_src = (ROOT / "zhiyi" / "plugins" / "local_zone" / "gate_core.py").read_text(encoding="utf-8")
        comp = complexity_core.analyze_code("python", gate_src)
        self.assertTrue(comp["passed"], f"gate_core complexity violation: {comp['functions']}")

    def test_layer2_static_guardrails(self):
        glue_dirs = ["sandbox", "lang", "bridges", "runner", "cli", "plugins"]
        all_glue = [p for d in glue_dirs for p in sorted((ROOT / "zhiyi" / d).rglob("*.py"))]
        runner_cli = [p for d in ("runner", "cli") for p in sorted((ROOT / "zhiyi" / d).rglob("*.py"))]

        # 1. Single decisions.json I/O authority: ONLY zhiyi/runner/_config_io.py
        allowed_ledger = (ROOT / "zhiyi" / "runner" / "_config_io.py").resolve()
        for path in all_glue:
            src = path.read_text(encoding="utf-8")
            if path.resolve() != allowed_ledger:
                self.assertNotIn(
                    "decisions.json", src,
                    f"{path} must delegate decisions.json I/O to zhiyi/runner/_config_io.py",
                )

        # 2 & 3. No in-process exec_module/spec_from_file_location and no hardcoded zhiyi/core
        for path in runner_cli:
            src = path.read_text(encoding="utf-8")
            self.assertNotIn("exec_module", src, f"{path} must not reference exec_module")
            self.assertNotIn("spec_from_file_location", src, f"{path} must not reference spec_from_file_location")
            self.assertNotIn("zhiyi/core", src, f"{path} must not hardcode zhiyi/core")
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, {"exec_module", "spec_from_file_location"}, f"{path}: forbidden attr {node.attr}")
                elif isinstance(node, ast.Name):
                    self.assertNotIn(node.id, {"exec_module", "spec_from_file_location"}, f"{path}: forbidden name {node.id}")
                elif isinstance(node, ast.Call):
                    str_args = [
                        a.value for a in node.args
                        if isinstance(a, ast.Constant) and isinstance(a.value, str)
                    ]
                    for i in range(len(str_args) - 1):
                        self.assertFalse(
                            str_args[i] == "zhiyi" and str_args[i + 1] == "core",
                            f"{path}: hardcoded ('zhiyi', 'core') path join",
                        )

    def test_sandbox_fail_closed_and_five_lang_adapters(self):
        probe = probe_sandbox_backend()
        self.assertIn("allowed", probe)
        self.assertIn("capabilities", probe)
        win_probe = probe_sandbox_backend(platform_override="windows")
        self.assertFalse(win_probe["allowed"])
        with self.assertRaises(SandboxError):
            exec_step(["python3", "-c", "print(1)"], cwd=str(ROOT), probe=win_probe)

        self.assertEqual(list_adapters(), ["c", "go", "python", "rust", "typescript"])
        for lang in list_adapters():
            ad = get_adapter(lang)
            self.assertTrue(isinstance(ad.probe_toolchain(), dict))
            self.assertTrue(len(ad.build_check_argv("sample")) >= 1)
            self.assertTrue(len(ad.build_test_argv("sample")) >= 1)

    def test_bridges_and_model_client_physical_isolation(self):
        probes = probe_all_bridges()
        self.assertEqual(len(probes), 3)
        for fn in (run_zhiyimap, run_zhiyilink, run_zhiyienv):
            env = fn(str(ROOT))
            self.assertIn("source", env)
            self.assertIn("unchecked_scope", env)

        # Code Builder fails closed on unsafe CLI backend and forbidden cases.json
        with self.assertRaises(ModelDispatchError):
            dispatch_role_call(
                "code_builder",
                "implement fn",
                {"prompt_fn": "ok"},
                {"type": "cli", "name": "unknown_cli"},
            )
        with self.assertRaises(ModelDispatchError):
            dispatch_role_call(
                "code_builder",
                "implement fn",
                {"prompt_fn": "ok", "cases": "leak"},
                {"type": "api", "name": "local"},
                file_paths=["cases.json"],
                runner_fn=lambda prompt, cwd: "def f(): pass",
            )
        ok_res = dispatch_role_call(
            "code_builder",
            "implement fn",
            {"prompt_fn": "ok"},
            {"type": "api", "name": "local"},
            file_paths=["prompt_fn.txt"],
            runner_fn=lambda **kw: f"cwd_empty={len(list(Path(kw['cwd']).iterdir())) == 0}",
        )
        self.assertTrue(ok_res["ok"])
        self.assertTrue(ok_res["isolated_tmpdir"])
        self.assertIn("cwd_empty=True", ok_res["output"])

    def test_local_zone_three_compute_invariants(self):
        cfg = validate_station_config({
            "max_tokens": 8000,
            "slots": 1,
            "lifecycle": "on_demand",
            "expected_model": "gemma-e4b-q4",
            "expected_prefix_sha256": "a" * 64,
        })
        over = evaluate_pre_flight(cfg, 8001, "a" * 64, "gemma-e4b-q4", True)
        self.assertFalse(over["allowed"])
        self.assertIn("token_budget_exceeded", over["reasons"])

        dirty = evaluate_pre_flight(cfg, 1200, "a" * 64, "gemma-e4b-q4", False)
        self.assertFalse(dirty["allowed"])
        self.assertIn("slot_state_not_reset", dirty["reasons"])

        clean = evaluate_pre_flight(cfg, 1200, "a" * 64, "gemma-e4b-q4", True)
        self.assertTrue(clean["allowed"])

        trunc = evaluate_post_flight(
            {"prompt_tokens": 1200, "completion_tokens": 500, "cached_tokens": 1000, "truncated": True, "timed_out": False, "grammar_failed": False},
            max_tokens=8000,
        )
        self.assertFalse(trunc["ok"])
        self.assertIn("output_truncated", trunc["failure_reasons"])

    def test_cli_pipeline_mcp_and_board_e2e(self):
        with tempfile.TemporaryDirectory() as tmp:
            # 1. init -> doctor -> verify (guided vs strict)
            init_res = run_init(tmp)
            self.assertEqual(init_res["exit_code"], 0)
            self.assertTrue((Path(tmp) / "zhiyi.toml").exists())

            doc_res = run_doctor(tmp)
            self.assertEqual(doc_res["exit_code"], 0)
            self.assertEqual(len(doc_res["data"]["invariants"]), 5)

            ver_guided = run_verify(tmp, preset="guided")
            self.assertEqual(ver_guided["exit_code"], 0)
            ver_strict = run_verify(tmp, preset="strict")
            self.assertEqual(ver_strict["exit_code"], 1)

            # 2. check-prep (clean vs ambiguity)
            udir = Path(tmp) / "units" / "demo_core"
            udir.mkdir(parents=True)
            (udir / "spec.md").write_text("# Demo\nSPEC-DM-01: pure.\n", encoding="utf-8")
            (udir / "acceptance.json").write_text(
                json.dumps({
                    "unit": "demo_core",
                    "cases": [{"id": "A-1", "kind": "executable", "spec_id": "SPEC-DM-01", "description": "run", "command": "python3 -V"}],
                }),
                encoding="utf-8",
            )
            self.assertEqual(run_check_prep(tmp, "demo_core")["exit_code"], 0)

            # 3. Synchronous report_verify_core enforcement
            env = fact_envelope_core.normalize_envelope("zhiyienv", "1.0.0", ["a.py"], [], [])
            bad_rep = {
                "verdict": "PASS", "role": "co_auditor", "rule_findings": [], "ai_findings": [],
                "unchecked": [], "human_decisions": [],
                "citations": [{"source": "a.py", "quote": "HALLUCINATED"}],
            }
            rv_bad = verify_and_record_auditor_report(tmp, "demo_core", bad_rep, {"a.py": "def f(): pass\n"}, env, [])
            self.assertEqual(rv_bad["exit_code"], 1)

            # 4. CLI main + board + MCP JSON-RPC
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main_fn(["doctor", "--json"], cwd=tmp)
            self.assertEqual(rc, 0)
            self.assertIn("invariants", buf.getvalue())

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc_board = cli_main_fn(["board", "--json"], cwd=tmp)
            self.assertEqual(rc_board, 0)
            self.assertTrue((Path(tmp) / ".zhiyi" / "board.html").exists())
            self.assertIn("&lt;script&gt;", render_board_html([{"event_type": "<script>"}]))

            tools = list_mcp_tools()
            self.assertGreaterEqual(len(tools), 8)
            mcp_resp = handle_mcp_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "zhiyi_doctor", "arguments": {}}}, cwd=tmp)
            self.assertFalse(mcp_resp["result"]["isError"])

        # 5. run_status on our real 14+ sealed units (all 14 sealed core units present)
        st = run_status(str(ROOT))
        self.assertEqual(st["exit_code"], 0)
        self.assertGreaterEqual(len(st["data"]["units"]), 14)
        core_units = {
            p.stem for p in (ROOT / "zhiyi" / "core").glob("*.py")
            if p.stem != "__init__"
        }
        status_units = set(st["data"]["units"].keys()) if isinstance(st["data"]["units"], dict) else {u["unit"] for u in st["data"]["units"]}
        self.assertTrue(core_units.issubset(status_units), f"missing core units: {core_units - status_units}")

    def test_v020_regressions_bwrap_local_zone_and_wired_cli(self) -> None:
        import os
        import pathlib
        import tempfile as _tf
        from unittest import mock as _mock
        from zhiyi.cli.main import main as run_cli_main
        from zhiyi.plugins.local_zone import client as lz_client
        from zhiyi.runner import model_client
        from zhiyi.sandbox import runner as sb_runner

        # 1. bwrap mount order: --tmpfs /tmp and --tmpfs $HOME BEFORE --bind <cwd>
        cmd = sb_runner._wrap_bwrap(["python3", "-c", "print(1)"], "/tmp/demo_proj", {"PATH": "/usr/bin"})
        tmp_idx = cmd.index("/tmp")
        bind_idx = cmd.index("--bind")
        self.assertLess(tmp_idx, bind_idx)
        # Live bwrap execution inside /tmp directory
        with _tf.TemporaryDirectory(dir="/tmp", prefix="zhiyi_bwrap_tmp_") as td:
            res = sb_runner.exec_step(["python3", "-c", "import os; print(os.getcwd())"], cwd=td)
            self.assertTrue(res["ok"], f"bwrap in /tmp failed: {res}")
            self.assertIn(os.path.basename(td), res["stdout"])

        # 2. local_zone payload includes n_predict & stop, and reset_slot 501 has hint
        pl = lz_client._build_completion_payload("hi", 0, 100, 8000, None, 256, ["<end_of_turn>"])
        self.assertEqual(pl["n_predict"], 256)
        self.assertEqual(pl["stop"], ["<end_of_turn>"])
        with _mock.patch.object(lz_client, "_request_json", return_value=(None, False, "HTTP 501 Not Implemented")):
            rs = lz_client.reset_slot("http://127.0.0.1:8080")
            self.assertFalse(rs["ok"])
            self.assertIn("--slot-save-path", rs["error"])

        # 3. model_client accepts local_zone for code_builder
        v = model_client.validate_builder_backend("local_zone", "gemma4")
        self.assertTrue(v["allowed"])

        # 4. CLI init defaults to guided, verify respects zhiyi.toml guided, and setup/decide/design/audit/build wired
        with _tf.TemporaryDirectory(prefix="zhiyi_v020_cli_") as td:
            self.assertEqual(run_cli_main(["init"], cwd=td), 0)
            toml_text = pathlib.Path(td, "zhiyi.toml").read_text(encoding="utf-8")
            self.assertIn('preset = "guided"', toml_text)
            # verify without --preset uses guided from zhiyi.toml (exit 0 with warn, not strict block)
            self.assertEqual(run_cli_main(["verify"], cwd=td), 0)
            # verify --preset strict explicitly blocks on missing external tools
            self.assertEqual(run_cli_main(["verify", "--preset", "strict"], cwd=td), 1)
            # wired commands: setup, decide, build --dry-run
            self.assertEqual(run_cli_main(["setup"], cwd=td), 0)
            self.assertEqual(run_cli_main(["decide", "DEC-001", "confirm", "--reason", "approved"], cwd=td), 0)
            self.assertTrue(pathlib.Path(td, ".zhiyi", "decisions.json").is_file())
            self.assertEqual(run_cli_main(["build", "--unit", "demo_core", "--dry-run"], cwd=td), 0)

    def test_v020_audit_fixes_live_bwrap_http_and_full_cli(self) -> None:
        import http.server
        import json as _json
        import os
        import pathlib
        import tempfile as _tf
        import threading
        from zhiyi.cli.main import main as run_cli_main
        from zhiyi.runner import model_client
        from zhiyi.sandbox import runner as sb_runner

        # 1. Live bwrap $HOME secret isolation (both nested cwd inside HOME & ancestor cwd above HOME)
        with _tf.TemporaryDirectory(prefix="zhiyi_home_test_") as base:
            fake_home = os.path.join(base, "home_user")
            nested_cwd = os.path.join(fake_home, "proj")
            os.makedirs(nested_cwd, exist_ok=True)
            secret_file = os.path.join(fake_home, ".secret_token")
            pathlib.Path(secret_file).write_text("TOP_SECRET", encoding="utf-8")
            old_home = os.environ.get("HOME")
            os.environ["HOME"] = fake_home
            try:
                probe = f"import os; print(os.path.exists({secret_file!r}))"
                r1 = sb_runner.exec_step(["python3", "-c", probe], cwd=nested_cwd)
                self.assertTrue(r1["ok"], f"nested bwrap failed: {r1}")
                self.assertEqual(r1["stdout"].strip(), "False")
                r2 = sb_runner.exec_step(["python3", "-c", probe], cwd=base)
                self.assertTrue(r2["ok"], f"ancestor bwrap failed: {r2}")
                self.assertEqual(r2["stdout"].strip(), "False")
            finally:
                if old_home is None:
                    os.environ.pop("HOME", None)
                else:
                    os.environ["HOME"] = old_home

        # 2. Real local HTTPServer for local_zone HTTP 501 hint & OpenAI API transport
        class _Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = _json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                if self.path == "/apply-template":
                    msgs = body.get("messages", [])
                    content = msgs[0]["content"] if msgs else ""
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(_json.dumps({"prompt": f"<bos>{content}"}).encode("utf-8"))
                elif self.path == "/tokenize":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(_json.dumps({"tokens": [1, 2, 3]}).encode("utf-8"))
                elif self.path.startswith("/slots/"):
                    self.send_response(501)
                    self.end_headers()
                    self.wfile.write(b"Not Implemented")
                elif self.path == "/chat/completions":
                    self.send_response(200)
                    self.end_headers()
                    msg = None if body.get("model") == "null-model" else "def ok(): return 1"
                    self.wfile.write(_json.dumps({"choices": [{"message": {"content": msg}}]}).encode("utf-8"))
                else:
                    self.send_response(404)
                    self.end_headers()

        srv = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            lz_res = model_client.dispatch_role_call(
                role="code_builder",
                prompt="implement add",
                context_bundle={"prompt_fn": "def add(a, b)", "upstream_signatures": ""},
                backend={
                    "type": "local_zone", "name": "gemma4",
                    "base_url": f"http://127.0.0.1:{port}",
                    "station_cfg": {"expected_model": "gemma4", "max_tokens": 8000, "slots": 1, "expected_prefix_sha256": "a" * 64},
                },
            )
            self.assertFalse(lz_res["ok"])
            self.assertIn("--slot-save-path", lz_res["output"])

            api_ok = model_client.dispatch_role_call(
                role="code_builder",
                prompt="implement ok",
                context_bundle={"prompt_fn": "def ok()", "upstream_signatures": ""},
                backend={"type": "api", "name": "deepseek", "base_url": f"http://127.0.0.1:{port}", "model": "ds", "api_key": "k"},
            )
            self.assertTrue(api_ok["ok"])
            self.assertEqual(api_ok["output"], "def ok(): return 1")

            api_null = model_client.dispatch_role_call(
                role="code_builder",
                prompt="implement ok",
                context_bundle={"prompt_fn": "def ok()", "upstream_signatures": ""},
                backend={"type": "api", "name": "deepseek", "base_url": f"http://127.0.0.1:{port}", "model": "null-model", "api_key": "k"},
            )
            self.assertFalse(api_null["ok"])
        finally:
            srv.shutdown()
            srv.server_close()

        # 3. code_builder forbids custom argv override
        with self.assertRaises(model_client.ModelDispatchError):
            model_client.dispatch_role_call(
                role="code_builder",
                prompt="x",
                context_bundle={"prompt_fn": "x", "upstream_signatures": ""},
                backend={"type": "cli", "name": "claude_cli", "argv": ["echo", "bypass"]},
            )

        # 4. CLI design (fail-closed & pass), audit (real citations), non-dry-run build, corrupted decide, doctor --strict
        with _tf.TemporaryDirectory(prefix="zhiyi_full_cli_") as td:
            self.assertEqual(run_cli_main(["init"], cwd=td), 0)
            with unittest.mock.patch("zhiyi.bridges._common.shutil.which", return_value=None):
                self.assertEqual(run_cli_main(["doctor", "--strict"], cwd=td), 1)
            unit_dir = pathlib.Path(td, "units", "tiny_core")
            unit_dir.mkdir(parents=True, exist_ok=True)
            pathlib.Path(unit_dir, "spec.md").write_text("# Spec\n- SPEC-TINY-01: double an int.\n", encoding="utf-8")
            pathlib.Path(unit_dir, "design.md").write_text("# Design\n`double(x)`\n", encoding="utf-8")
            pathlib.Path(unit_dir, "cases.json").write_text(_json.dumps({
                "unit": "tiny_core",
                "cases": [{"id": "T-1", "function": "double", "args": [3], "kwargs": {}, "expected": 6, "raises": None}],
            }), encoding="utf-8")
            # design fails closed when function_lock.json missing
            self.assertEqual(run_cli_main(["design", "--unit", "tiny_core"], cwd=td), 1)
            pathlib.Path(unit_dir, "function_lock.json").write_text(_json.dumps([
                {"name": "double", "params": ["x"], "cc": 1, "nesting": 0, "lines": 2}
            ]), encoding="utf-8")
            self.assertEqual(run_cli_main(["design", "--unit", "tiny_core"], cwd=td), 0)
            # decide BEFORE audit so reconcile_ledger is exercised
            self.assertEqual(run_cli_main(["decide", "DEC-TINY-1", "confirm", "--reason", "ok"], cwd=td), 0)
            # audit with real citation against units/tiny_core/spec.md passes!
            pathlib.Path(unit_dir, "audit_report.json").write_text(_json.dumps({
                "role": "co_auditor", "verdict": "PASS", "rule_findings": [], "ai_findings": [],
                "unchecked": [], "human_decisions": [],
                "citations": [{"source": "units/tiny_core/spec.md", "locator": "L2", "quote": "SPEC-TINY-01: double an int."}],
            }), encoding="utf-8")
            self.assertEqual(run_cli_main(["audit", "--unit", "tiny_core"], cwd=td), 0)
            # non-dry-run build runs cases.json inside sandbox on src/tiny_core.py and writes full manifest
            src_dir = pathlib.Path(td, "src")
            src_dir.mkdir(parents=True, exist_ok=True)
            pathlib.Path(src_dir, "tiny_core.py").write_text("def double(x: int) -> int:\n    return x * 2\n", encoding="utf-8")
            self.assertEqual(run_cli_main(["build", "--unit", "tiny_core"], cwd=td), 0)
            mf = _json.loads(pathlib.Path(unit_dir, ".build_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(mf["tests_passed"], 1)
            self.assertEqual(mf["shipped_path"], "src/tiny_core.py")
            self.assertIn("shipped_sha256", mf)
            # corrupted decisions.json fails closed (exit 3) instead of wiping
            pathlib.Path(td, ".zhiyi", "decisions.json").write_text("{bad json", encoding="utf-8")
            self.assertEqual(run_cli_main(["decide", "D-1", "confirm"], cwd=td), 3)

    def test_layer2_full_cli_chain_e2e(self) -> None:
        from zhiyi.cli.main import main as run_cli_main
        from zhiyi.core import decision_ledger_core

        with tempfile.TemporaryDirectory(dir="/tmp", prefix="zhiyi_l2_chain_") as td:
            root = Path(td)
            # 1-3: init -> setup -> doctor
            self.assertEqual(run_cli_main(["init"], cwd=td), 0)
            self.assertIn('target_src_root = "src"', (root / "zhiyi.toml").read_text(encoding="utf-8"))
            self.assertEqual(run_cli_main(["setup"], cwd=td), 0)
            self.assertEqual(run_cli_main(["doctor"], cwd=td), 0)

            # 4-7: unit prep + pending decision in .zhiyi/decisions.json -> decide -> unblocked
            udir = root / "units" / "calc_core"
            udir.mkdir(parents=True, exist_ok=True)
            (udir / "spec.md").write_text("# Calc\n- SPEC-CALC-01: add two ints.\n", encoding="utf-8")
            (udir / "acceptance.json").write_text(json.dumps({
                "unit": "calc_core",
                "cases": [{"id": "A-1", "kind": "executable", "spec_id": "SPEC-CALC-01", "description": "add", "command": "python3 -V"}],
            }), encoding="utf-8")
            fp = decision_ledger_core.compute_subject_fingerprint("repo", "DEC-CHAIN-1", "pending")
            pending_entry = decision_ledger_core.normalize_decision_entry({
                "id": "DEC-CHAIN-1", "scope": "repo", "topic": "pending",
                "fingerprint": fp, "status": "open", "resolution": "", "actor": "human", "round": 1,
            })
            (root / ".zhiyi" / "decisions.json").write_text(json.dumps([pending_entry], indent=2), encoding="utf-8")
            self.assertEqual(run_cli_main(["check-prep", "--unit", "calc_core"], cwd=td), 1)
            self.assertEqual(run_cli_main(["decide", "DEC-CHAIN-1", "confirm", "--reason", "approved"], cwd=td), 0)
            self.assertEqual(run_cli_main(["check-prep", "--unit", "calc_core"], cwd=td), 0)

            # 8-9: design -> audit
            (udir / "design.md").write_text("# Design\n`add(a, b)`\n", encoding="utf-8")
            (udir / "function_lock.json").write_text(json.dumps([
                {"name": "add", "params": ["a", "b"], "cc": 1, "nesting": 0, "lines": 2}
            ]), encoding="utf-8")
            (udir / "cases.json").write_text(json.dumps({
                "unit": "calc_core",
                "cases": [{"id": "C-1", "function": "add", "args": [2, 5], "kwargs": {}, "expected": 7, "raises": None}],
            }), encoding="utf-8")
            self.assertEqual(run_cli_main(["design", "--unit", "calc_core"], cwd=td), 0)
            (udir / "audit_report.json").write_text(json.dumps({
                "role": "co_auditor", "verdict": "PASS", "rule_findings": [], "ai_findings": [],
                "unchecked": [], "human_decisions": [],
                "citations": [{"source": "units/calc_core/spec.md", "locator": "L2", "quote": "SPEC-CALC-01: add two ints."}],
            }), encoding="utf-8")
            self.assertEqual(run_cli_main(["audit", "--unit", "calc_core"], cwd=td), 0)

            # 10: build inside bwrap on src/calc_core.py + module_path.txt override + traversal guard
            (root / "src").mkdir(parents=True, exist_ok=True)
            (root / "src" / "calc_core.py").write_text("def add(a: int, b: int) -> int:\n    print('noise')\n    return a + b\n", encoding="utf-8")
            self.assertEqual(run_cli_main(["build", "--unit", "calc_core"], cwd=td), 0)
            mf = json.loads((udir / ".build_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(mf["shipped_path"], "src/calc_core.py")
            self.assertEqual(mf["tests_passed"], 1)
            self.assertEqual(mf["tests_total"], 1)

            alt_dir = root / "units" / "alt_core"
            alt_dir.mkdir(parents=True, exist_ok=True)
            (alt_dir / "module_path.txt").write_text("lib/custom_alt.py\n", encoding="utf-8")
            (alt_dir / "cases.json").write_text(json.dumps({
                "unit": "alt_core",
                "cases": [{"id": "A-1", "function": "inc", "args": [4], "kwargs": {}, "expected": 5, "raises": None}],
            }), encoding="utf-8")
            (root / "lib").mkdir(parents=True, exist_ok=True)
            (root / "lib" / "custom_alt.py").write_text("def inc(x: int) -> int:\n    return x + 1\n", encoding="utf-8")
            self.assertEqual(run_cli_main(["build", "--unit", "alt_core"], cwd=td), 0)
            alt_mf = json.loads((alt_dir / ".build_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(alt_mf["shipped_path"], "lib/custom_alt.py")

            (alt_dir / "module_path.txt").write_text("../escape.py\n", encoding="utf-8")
            self.assertEqual(run_cli_main(["build", "--unit", "alt_core"], cwd=td), 2)

            # 11-13: verify -> status -> board
            self.assertEqual(run_cli_main(["verify"], cwd=td), 0)
            buf_st = io.StringIO()
            with redirect_stdout(buf_st):
                self.assertEqual(run_cli_main(["status", "--json"], cwd=td), 0)
            st_data = json.loads(buf_st.getvalue())
            units_map = st_data["payload"]["data"]["units"]
            self.assertIn("calc_core", units_map)
            self.assertEqual(units_map["calc_core"]["status"], "sealed")
            self.assertEqual(run_cli_main(["board"], cwd=td), 0)
            self.assertTrue((root / ".zhiyi" / "board.html").is_file())

    def test_local_zone_apply_template_http_e2e(self) -> None:
        import http.server
        import threading
        from zhiyi.plugins.local_zone import client as lz_client
        from zhiyi.runner import model_client

        state: dict = {"mode": "ok", "calls": [], "payloads": {}}

        class _Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                state["calls"].append(self.path)
                state["payloads"][self.path] = body
                if self.path == "/apply-template":
                    if state["mode"] == "tpl_500":
                        self.send_response(500)
                        self.end_headers()
                        self.wfile.write(b"Internal Server Error")
                        return
                    if state["mode"] == "tpl_bad_schema":
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(json.dumps({"not_prompt": 1}).encode("utf-8"))
                        return
                    msgs = body.get("messages", [])
                    rendered = "<bos><start_of_turn>user\n" + msgs[0]["content"] + "<end_of_turn>\n"
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(json.dumps({"prompt": rendered}).encode("utf-8"))
                elif self.path == "/tokenize":
                    toks = list(range(9001)) if state["mode"] == "over_budget" else [1, 2, 3, 4]
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(json.dumps({"tokens": toks}).encode("utf-8"))
                elif self.path.startswith("/slots/"):
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))
                elif self.path == "/completion":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(json.dumps({
                        "content": "def add(a, b): return a + b",
                        "prompt_tokens": 4, "completion_tokens": 8, "cached_tokens": 0,
                        "truncated": False, "timed_out": False, "grammar_failed": False,
                    }).encode("utf-8"))
                else:
                    self.send_response(404)
                    self.end_headers()

        srv = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        port = srv.server_address[1]
        base_url = f"http://127.0.0.1:{port}"
        station_cfg = {
            "expected_model": "gemma4", "max_tokens": 8000, "slots": 1,
            "expected_prefix_sha256": "a" * 64,
        }
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            # 1. Happy path (use_apply_template=True by default)
            res = model_client.dispatch_role_call(
                role="code_builder", prompt="write add",
                context_bundle={"prompt_fn": "def add(a, b)", "upstream_signatures": ""},
                backend={"type": "local_zone", "name": "gemma4", "base_url": base_url, "station_cfg": station_cfg},
            )
            self.assertTrue(res["ok"], f"expected ok, got {res}")
            self.assertEqual(res["output"], "def add(a, b): return a + b")
            self.assertEqual(state["calls"], ["/apply-template", "/tokenize", "/slots/0?action=erase", "/completion"])
            rendered = "<bos><start_of_turn>user\nwrite add<end_of_turn>\n"
            self.assertEqual(state["payloads"]["/tokenize"]["content"], rendered)
            self.assertEqual(state["payloads"]["/completion"]["prompt"], rendered)

            # 2. Fail-closed on /apply-template HTTP 500
            state["calls"].clear()
            state["mode"] = "tpl_500"
            r500 = model_client.dispatch_role_call(
                role="code_builder", prompt="write add",
                context_bundle={"prompt_fn": "def add(a, b)", "upstream_signatures": ""},
                backend={"type": "local_zone", "name": "gemma4", "base_url": base_url, "station_cfg": station_cfg},
            )
            self.assertFalse(r500["ok"])
            self.assertEqual(state["calls"], ["/apply-template"])

            # 3. Fail-closed on malformed /apply-template JSON (preserves invalid_apply_template_response)
            state["calls"].clear()
            state["mode"] = "tpl_bad_schema"
            rbad = model_client.dispatch_role_call(
                role="code_builder", prompt="write add",
                context_bundle={"prompt_fn": "def add(a, b)", "upstream_signatures": ""},
                backend={"type": "local_zone", "name": "gemma4", "base_url": base_url, "station_cfg": station_cfg},
            )
            self.assertFalse(rbad["ok"])
            self.assertIn("invalid_apply_template_response", rbad["output"])
            self.assertNotIn("network_error", rbad["output"])
            self.assertEqual(state["calls"], ["/apply-template"])

            # 4. Raw prompt override (use_apply_template=False) + empty raw prompt fail-closed
            state["calls"].clear()
            state["payloads"].clear()
            state["mode"] = "ok"
            rraw = model_client.dispatch_role_call(
                role="code_builder", prompt="raw prompt text",
                context_bundle={"prompt_fn": "def add(a, b)", "upstream_signatures": ""},
                backend={
                    "type": "local_zone", "name": "gemma4", "base_url": base_url,
                    "station_cfg": station_cfg, "use_apply_template": False,
                },
            )
            self.assertTrue(rraw["ok"])
            self.assertEqual(state["calls"], ["/tokenize", "/slots/0?action=erase", "/completion"])
            self.assertEqual(state["payloads"]["/tokenize"]["content"], "raw prompt text")
            self.assertEqual(state["payloads"]["/completion"]["prompt"], "raw prompt text")

            rempty = lz_client.complete_guarded(
                base_url=base_url, station_cfg=station_cfg, prompt="   ",
                actual_prefix_sha256="a" * 64, actual_model="gemma4",
            )
            self.assertFalse(rempty["ok"])
            self.assertIn("invalid_prompt", rempty["failure_reasons"])

            # 5. Invariant preservation: rendered prompt exceeding max_tokens blocks before /completion
            state["calls"].clear()
            state["mode"] = "over_budget"
            rover = model_client.dispatch_role_call(
                role="code_builder", prompt="write add",
                context_bundle={"prompt_fn": "def add(a, b)", "upstream_signatures": ""},
                backend={"type": "local_zone", "name": "gemma4", "base_url": base_url, "station_cfg": station_cfg},
            )
            self.assertFalse(rover["ok"])
            self.assertIn("token_budget_exceeded", rover["output"])
            self.assertNotIn("/completion", state["calls"])
        finally:
            srv.shutdown()
            srv.server_close()


    def test_acc_lpc_01_lang_presets_and_custom_toml(self) -> None:
        import tomllib
        from zhiyi.lang import (
            BUILTIN_LANG_PRESETS,
            list_lang_presets,
            probe_preset_tools,
            resolve_lang_preset,
        )
        from zhiyi.lang.presets import PRESET_FIELDS

        self.assertEqual(set(BUILTIN_LANG_PRESETS.keys()), {"python", "rust", "typescript", "go", "c"})
        for name in ("python", "rust", "typescript", "go", "c"):
            preset = resolve_lang_preset(name)
            self.assertEqual(preset["lang"], name)
            for field in PRESET_FIELDS:
                self.assertIn(field, preset)
        self.assertEqual(BUILTIN_LANG_PRESETS["c"]["probe"], ["cc", "ctest"])
        self.assertEqual(BUILTIN_LANG_PRESETS["typescript"]["probe"], ["node", "npx", "npm"])
        self.assertTrue(probe_preset_tools(resolve_lang_preset("python"))["available"])

        toml_cfg = tomllib.loads("""
[lang.zig]
extensions = [".zig"]
probe = ["zig"]
check_cmd = ["zig", "ast-check", "{target}"]
test_cmd = ["zig", "build", "test"]
test_globs = ["src/**/*.zig"]

[lang.zig.sandbox_env]
ZIG_GLOBAL_CACHE_DIR = "/tmp/zig-cache"

[lang.rust]
test_cmd = ["cargo", "test", "--lib"]

[lang.rust.sandbox_env]
RUST_BACKTRACE = "1"
""")
        zig = resolve_lang_preset("zig", toml_cfg)
        self.assertEqual(zig["extensions"], [".zig"])
        self.assertEqual(zig["sandbox_env"], {"ZIG_GLOBAL_CACHE_DIR": "/tmp/zig-cache"})
        self.assertIn("zig", list_lang_presets(toml_cfg))

        rust_ov = resolve_lang_preset("rust", toml_cfg)
        self.assertEqual(rust_ov["test_cmd"], ["cargo", "test", "--lib"])
        self.assertEqual(rust_ov["sandbox_env"]["CARGO_NET_OFFLINE"], "true")
        self.assertEqual(rust_ov["sandbox_env"]["RUST_BACKTRACE"], "1")

        with self.assertRaises(ValueError):
            resolve_lang_preset("rust", {"lang": {"rust": {"check_cmd": "cargo check"}}})
        with self.assertRaises(ValueError):
            resolve_lang_preset("rust", {"lang": {"rust": {"sandbox_env": {"BAD": 123}}}})

    def test_acc_lpc_02_layered_config_and_cli(self) -> None:
        import os
        import tomllib
        from zhiyi.cli.main import main as run_cli_main
        from zhiyi.runner._config_mgr import resolve_effective_config

        with tempfile.TemporaryDirectory(prefix="zhiyi_cfg_") as td:
            # 1. Defaults + 4-layer precedence (cli > env > toml > default)
            (Path(td) / "zhiyi.toml").write_text(
                '[harness]\npreset = "strict"\n\n'
                '[plugins.custom_gates]\n'
                'entries = [{ name = "demo", argv = ["python3", "-V"], config_source = "repo" }]\n',
                encoding="utf-8",
            )
            res = resolve_effective_config(
                td,
                cli_overrides={"limits.timeout_s": 99},
                env_map={"ZHIYI_BUDGET_MAX_GLUE_FILES": "55", "ZHIYI_PRESET": "guided"},
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["config"]["budget"]["max_glue_files"], 55)
            self.assertEqual(res["config"]["budget"]["max_glue_lines"], 6000)
            self.assertEqual(res["config"]["budget"]["max_changed_files_warn"], 12)
            self.assertEqual(res["config"]["harness"]["preset"], "guided")
            self.assertEqual(res["config"]["limits"]["timeout_s"], 99)
            self.assertEqual(res["sources"]["limits.timeout_s"], "cli")
            self.assertEqual(res["sources"]["budget.max_glue_files"], "env")
            self.assertEqual(res["sources"]["harness.preset"], "env")
            self.assertEqual(res["sources"]["budget.max_glue_lines"], "default")

            # Fail-closed on invalid env var or non-dict cli_overrides
            bad_env = resolve_effective_config(td, env_map={"ZHIYI_BUDGET_MAX_GLUE_FILES": "-5"})
            self.assertFalse(bad_env["ok"])
            bad_cli = resolve_effective_config(td, cli_overrides="not-a-dict")  # type: ignore[arg-type]
            self.assertFalse(bad_cli["ok"])

            # 2. CLI config show --json
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = run_cli_main(["config", "show", "--json"], cwd=td)
            self.assertEqual(rc, 0)
            shown = json.loads(buf.getvalue())["payload"]["data"]
            self.assertEqual(shown["config"]["budget"]["max_glue_files"], 40)
            self.assertEqual(shown["config"]["harness"]["preset"], "strict")
            self.assertEqual(shown["sources"]["harness.preset"], "toml")

            # 3. CLI config set persists and preserves list[dict] custom_gates.entries
            self.assertEqual(run_cli_main(["config", "set", "harness.preset", "strict"], cwd=td), 0)
            self.assertEqual(run_cli_main(["config", "set", "budget.max_glue_files", "50"], cwd=td), 0)
            parsed = tomllib.loads((Path(td) / "zhiyi.toml").read_text(encoding="utf-8"))
            self.assertEqual(parsed["harness"]["preset"], "strict")
            self.assertEqual(parsed["budget"]["max_glue_files"], 50)
            self.assertEqual(parsed["plugins"]["custom_gates"]["entries"][0]["name"], "demo")

            # 4. Personal-path block without modifying zhiyi.toml
            before_toml = (Path(td) / "zhiyi.toml").read_text(encoding="utf-8")
            self.assertEqual(run_cli_main(["config", "set", "harness.target_src_root", "/Users/alice/x"], cwd=td), 1)
            self.assertEqual(run_cli_main(["config", "set", "harness.target_src_root", "/home/bob/y"], cwd=td), 1)
            self.assertEqual((Path(td) / "zhiyi.toml").read_text(encoding="utf-8"), before_toml)

            # 5. Plaintext secret key & invalid env var rejected (exit 2); valid api_key_env succeeds
            self.assertEqual(run_cli_main(["config", "set", "models.builder.api_key", "sk-secret"], cwd=td), 2)
            self.assertEqual(run_cli_main(["config", "set", "models.builder.api_key_env", "bad-name"], cwd=td), 2)
            self.assertEqual(run_cli_main(["config", "set", "models.builder.api_key_env", "OPENAI_API_KEY"], cwd=td), 0)

            # 6. zhiyi --help lifecycle grouping
            help_buf = io.StringIO()
            with redirect_stdout(help_buf):
                self.assertEqual(run_cli_main(["--help"], cwd=td), 0)
            help_txt = help_buf.getvalue()
            for heading in ("Workspace:", "Pipeline:", "Observe & Bridge:"):
                self.assertIn(heading, help_txt)
            self.assertIn("[gate]", help_txt)
            self.assertIn("[tool]", help_txt)

    def test_acc_lpc_03_preset_sandbox_build_and_local_zone_thinking(self) -> None:
        import http.server
        import os
        import threading
        from zhiyi.plugins.local_zone import client as lz_client
        from zhiyi.runner import model_client
        from zhiyi.runner._pipeline_ext import run_build

        # 1. Live bwrap preset build + sandbox_env + short-circuit + unchecked missing probe
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="zhiyi_preset_bld_") as td:
            root = Path(td)
            (root / "zhiyi.toml").write_text(
                '[harness]\npreset = "guided"\ndefault_lang = "custom_py"\ntarget_src_root = "src"\n\n'
                '[lang.custom_py]\n'
                'extensions = [".py"]\n'
                'probe = ["python3"]\n'
                r'''check_cmd = ["python3", "-c", "import os, sys; assert os.environ.get('ZHIYI_TEST_ENV') == 'preset_ok'"]''' + '\n'
                r'''test_cmd = ["python3", "-c", "import os; assert os.environ.get('ZHIYI_TEST_ENV') == 'preset_ok'"]''' + '\n'
                'test_globs = ["tests/*.py"]\n\n'
                '[lang.custom_py.sandbox_env]\n'
                'ZHIYI_TEST_ENV = "preset_ok"\n\n'
                '[lang.fail_check]\n'
                'extensions = [".py"]\n'
                'probe = ["python3"]\n'
                'check_cmd = ["python3", "-c", "import sys; sys.exit(1)"]\n'
                r'''test_cmd = ["python3", "-c", "raise RuntimeError('should_not_run')"]''' + '\n'
                'test_globs = ["tests/*.py"]\n\n'
                '[lang.fail_check.sandbox_env]\n'
                'X = "1"\n\n'
                '[lang.missing_bin]\n'
                'extensions = [".mb"]\n'
                'probe = ["zhiyi_nonexistent_bin_xyz"]\n'
                'check_cmd = ["zhiyi_nonexistent_bin_xyz", "{target}"]\n'
                'test_cmd = ["zhiyi_nonexistent_bin_xyz", "test"]\n'
                'test_globs = []\n\n'
                '[lang.missing_bin.sandbox_env]\n'
                'X = "1"\n',
                encoding="utf-8",
            )
            (root / "src").mkdir()
            (root / "src" / "p_ok.py").write_text("x = 1\n", encoding="utf-8")
            (root / "units" / "p_ok").mkdir(parents=True)
            res_ok = run_build(td, "p_ok")
            self.assertEqual(res_ok["exit_code"], 0, f"preset build failed: {res_ok}")
            mf = json.loads((root / "units" / "p_ok" / ".build_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(mf["lang"], "custom_py")

            # Short-circuit on check_cmd failure (test_cmd never runs)
            (root / "src" / "p_fail.py").write_text("x = 1\n", encoding="utf-8")
            (root / "units" / "p_fail").mkdir(parents=True)
            (root / "units" / "p_fail" / "lang.txt").write_text("fail_check\n", encoding="utf-8")
            res_fail = run_build(td, "p_fail")
            self.assertEqual(res_fail["exit_code"], 1)
            self.assertIsNone(res_fail["data"]["test"])

            # Unchecked on missing probe binary (no manifest written)
            (root / "src" / "p_miss.mb").write_text("x = 1\n", encoding="utf-8")
            (root / "units" / "p_miss").mkdir(parents=True)
            (root / "units" / "p_miss" / "lang.txt").write_text("missing_bin\n", encoding="utf-8")
            res_miss = run_build(td, "p_miss")
            self.assertEqual(res_miss["exit_code"], 1)
            self.assertEqual(res_miss["data"]["status"], "unchecked")
            self.assertFalse((root / "units" / "p_miss" / ".build_manifest.json").exists())

        # 2. Local HTTPServer test for local_zone reasoning_budget & thinking stripping
        state: dict = {"payload": None, "content": "<|thought>plan<thought|>\n<think>more</think>def f(): return 1"}

        class _Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                self.send_response(200)
                self.end_headers()
                if self.path == "/apply-template":
                    self.wfile.write(json.dumps({"prompt": body["messages"][0]["content"]}).encode("utf-8"))
                elif self.path == "/tokenize":
                    self.wfile.write(json.dumps({"tokens": [1, 2, 3]}).encode("utf-8"))
                elif self.path.startswith("/slots/"):
                    self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))
                elif self.path == "/completion":
                    state["payload"] = body
                    self.wfile.write(json.dumps({
                        "content": state["content"], "prompt_tokens": 3, "completion_tokens": 10,
                        "cached_tokens": 0, "truncated": False, "timed_out": False, "grammar_failed": False,
                    }).encode("utf-8"))

        srv = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        base_url = f"http://127.0.0.1:{srv.server_address[1]}"
        station_cfg = {"expected_model": "gemma4", "max_tokens": 8000, "slots": 1, "expected_prefix_sha256": "a" * 64}
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        old_budget = os.environ.get("ZHIYI_LOCAL_REASONING_BUDGET")
        try:
            os.environ["ZHIYI_LOCAL_REASONING_BUDGET"] = "128"
            r_env = model_client.dispatch_role_call(
                role="code_builder", prompt="write f",
                context_bundle={"prompt_fn": "def f()", "upstream_signatures": ""},
                backend={"type": "local_zone", "name": "gemma4", "base_url": base_url, "station_cfg": station_cfg},
            )
            self.assertTrue(r_env["ok"])
            self.assertEqual(state["payload"].get("reasoning_budget"), 128)
            self.assertEqual(r_env["output"], "def f(): return 1")

            r_explicit = model_client.dispatch_role_call(
                role="code_builder", prompt="write f",
                context_bundle={"prompt_fn": "def f()", "upstream_signatures": ""},
                backend={
                    "type": "local_zone", "name": "gemma4", "base_url": base_url,
                    "station_cfg": station_cfg, "reasoning_budget": 0, "strip_thinking": False,
                },
            )
            self.assertTrue(r_explicit["ok"])
            self.assertEqual(state["payload"].get("reasoning_budget"), 0)
            self.assertIn("<|thought>plan<thought|>", r_explicit["output"])
            self.assertIn("<think>more</think>", r_explicit["output"])

            os.environ["ZHIYI_LOCAL_REASONING_BUDGET"] = "not-an-int"
            with self.assertRaises(model_client.ModelDispatchError):
                model_client.dispatch_role_call(
                    role="code_builder", prompt="write f",
                    context_bundle={"prompt_fn": "def f()", "upstream_signatures": ""},
                    backend={"type": "local_zone", "name": "gemma4", "base_url": base_url, "station_cfg": station_cfg},
                )
        finally:
            if old_budget is None:
                os.environ.pop("ZHIYI_LOCAL_REASONING_BUDGET", None)
            else:
                os.environ["ZHIYI_LOCAL_REASONING_BUDGET"] = old_budget
            srv.shutdown()
            srv.server_close()

    def test_outside_layer_v2_skills_contracts(self) -> None:
        skill_paths = [
            ROOT / "skills" / "README.md",
            ROOT / "skills" / "maintainer" / "SKILL.md",
            ROOT / "skills" / "architect" / "SKILL.md",
            ROOT / "skills" / "co-auditor" / "SKILL.md",
            ROOT / "skills" / "overall-auditor" / "SKILL.md",
            ROOT / "skills" / "code-builder" / "PROMPT.md",
        ]
        texts: dict[str, str] = {}
        for path in skill_paths:
            self.assertTrue(path.is_file(), f"missing skill file: {path}")
            txt = path.read_text(encoding="utf-8")
            lines = txt.splitlines()
            self.assertLessEqual(len(lines), 35, f"{path} exceeds 35 lines ({len(lines)})")
            self.assertNotIn("acceptance.md", txt, f"{path} must use acceptance.json, not acceptance.md")
            self.assertNotIn("locator", txt, f"{path} must use quote, not locator")
            texts[path.relative_to(ROOT).as_posix()] = txt

        for rel in ("skills/README.md", "skills/maintainer/SKILL.md", "skills/overall-auditor/SKILL.md"):
            self.assertIn("acceptance.json", texts[rel], f"{rel} must reference acceptance.json")
        for rel in ("skills/co-auditor/SKILL.md", "skills/overall-auditor/SKILL.md"):
            self.assertIn("quote", texts[rel], f"{rel} must specify citations[].quote")
        self.assertIn("zhiyi config", texts["skills/maintainer/SKILL.md"])
        self.assertIn("zhiyi verify --json", texts["skills/maintainer/SKILL.md"])

        prompt_txt = texts["skills/code-builder/PROMPT.md"]
        self.assertIn("prompt_fn", prompt_txt)
        self.assertNotIn("CC <= 6", prompt_txt)
        self.assertNotIn("<= 25", prompt_txt)
        self.assertNotIn("nesting <= 3", prompt_txt)

        for rel, txt in texts.items():
            self.assertIn("80/20", txt, f"{rel} must state 80/20 boundary triggers")
            self.assertIn("zhiyi decide", txt, f"{rel} must reference zhiyi decide")
            self.assertIn("anti-expansion", txt.lower(), f"{rel} must state anti-expansion duties")

    def test_outside_layer_v2_expansion_guard_and_pipeline(self) -> None:
        from zhiyi.runner._expansion_guard import (
            check_core_reverse_imports,
            check_unregistered_units,
            evaluate_expansion_guard,
            resolve_budget,
        )

        # 1. resolve_budget validation (bool / negative / non-dict rejected)
        self.assertEqual(resolve_budget(None)["max_glue_files"], 40)
        with self.assertRaises(ValueError):
            resolve_budget({"budget": "bad"})
        with self.assertRaises(ValueError):
            resolve_budget({"budget": {"max_glue_files": True}})
        with self.assertRaises(ValueError):
            resolve_budget({"budget": {"max_glue_lines": 0}})

        with tempfile.TemporaryDirectory(prefix="zhiyi_ol2_guard_") as td:
            root = Path(td)
            # 2. Glue file & line budget overflow + evidence dicts
            (root / "zhiyi.toml").write_text(
                '[harness]\npreset = "guided"\n\n'
                "[budget]\nmax_glue_files = 1\nmax_glue_lines = 5\n",
                encoding="utf-8",
            )
            (root / "zhiyi" / "runner").mkdir(parents=True)
            (root / "zhiyi" / "runner" / "a.py").write_text("x = 1\ny = 2\nz = 3\n", encoding="utf-8")
            (root / "zhiyi" / "runner" / "b.py").write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
            (root / "structure_map.md").write_text("# Map\n- `alpha_core`\n- `product-review`\n", encoding="utf-8")

            env, info = evaluate_expansion_guard(td, {"budget": {"max_glue_files": 1, "max_glue_lines": 5}})
            by_id = {f["logical_id"]: f for f in env["findings"]}
            self.assertIn("expansion:glue_file_budget", by_id)
            self.assertIn("expansion:glue_line_budget", by_id)
            self.assertEqual(by_id["expansion:glue_file_budget"]["confirmed_by"], "rule")
            self.assertEqual(by_id["expansion:glue_file_budget"]["evidence"], {"glue_files": 2, "max_glue_files": 1})
            self.assertEqual(by_id["expansion:glue_line_budget"]["evidence"], {"glue_lines": 6, "max_glue_lines": 5})
            self.assertEqual(info["glue_files"], 2)
            self.assertEqual(info["glue_lines"], 6)

            # Invalid [budget] emits expansion:invalid_budget and falls back to defaults
            bad_env, bad_info = evaluate_expansion_guard(td, {"budget": {"max_glue_files": False}})
            bad_ids = {f["logical_id"]: f for f in bad_env["findings"]}
            self.assertIn("expansion:invalid_budget", bad_ids)
            self.assertTrue(bad_ids["expansion:invalid_budget"]["evidence"]["defaults_applied"])
            self.assertEqual(bad_info["budget"]["max_glue_files"], 40)

            # 3. Layer 1 reverse imports (all 6 Layer 2 groups + bypasses + clean stdlib)
            core_dir = root / "zhiyi" / "core"
            core_dir.mkdir(parents=True)
            (core_dir / "clean_core.py").write_text("import ast\nimport os\nfrom zhiyi.core import fact_envelope_core\n", encoding="utf-8")
            (core_dir / "bad_imports.py").write_text(
                "import zhiyi.runner.pipeline\n"
                "from zhiyi.cli import main\n"
                "from zhiyi.sandbox import runner\n"
                "from zhiyi.lang import presets\n"
                "from zhiyi.plugins import local_zone\n"
                "from zhiyi.bridges import run_zhiyimap\n"
                "from zhiyi import runner as r2\n"
                "from ..runner import pipeline\n"
                "from .. import runner as r3\n",
                encoding="utf-8",
            )
            rev_findings = check_core_reverse_imports(td)
            rev_targets = {f["evidence"]["import"] for f in rev_findings}
            for expected in (
                "zhiyi.runner.pipeline",
                "zhiyi.cli",
                "zhiyi.sandbox",
                "zhiyi.lang",
                "zhiyi.plugins",
                "zhiyi.bridges",
                "zhiyi.runner",
            ):
                self.assertIn(expected, rev_targets, f"missing reverse import detection for {expected}")
            self.assertFalse(any(f["evidence"].get("file") == "clean_core.py" for f in rev_findings))

            # 4. Unregistered units vs structure_map.md (hyphen-safe boundary + missing map)
            for uname in ("alpha_core", "review", "rogue_unit"):
                (root / "units" / uname).mkdir(parents=True)
            u_findings, u_unchecked = check_unregistered_units(td)
            u_ids = {f["logical_id"] for f in u_findings}
            self.assertEqual(u_unchecked, [])
            self.assertNotIn("expansion:unregistered_unit:alpha_core", u_ids)
            self.assertIn("expansion:unregistered_unit:review", u_ids)
            self.assertIn("expansion:unregistered_unit:rogue_unit", u_ids)

            # 5. Pipeline integration: guided vs strict, --only map, and run_status layer_metrics
            ver_guided = run_verify(td, preset="guided")
            self.assertEqual(ver_guided["exit_code"], 0)
            merged_ids = {f["logical_id"] for f in ver_guided["data"]["merged_envelope"]["findings"]}
            self.assertIn("expansion:glue_file_budget", merged_ids)
            self.assertTrue(len(ver_guided["data"]["verdict"]["warnings"]) >= 1)

            ver_strict = run_verify(td, preset="strict")
            self.assertEqual(ver_strict["exit_code"], 1)

            ver_map = run_verify(td, preset="guided", only="map")
            self.assertEqual(ver_map["exit_code"], 0)
            map_ids = {f["logical_id"] for f in ver_map["data"]["merged_envelope"]["findings"]}
            self.assertIn("expansion:glue_file_budget", map_ids)
            self.assertIn("expansion:unregistered_unit:rogue_unit", map_ids)

            st = run_status(td)
            self.assertEqual(st["exit_code"], 0)
            lm = st["data"]["layer_metrics"]
            self.assertEqual(lm["core_files"], 2)
            self.assertEqual(lm["glue_files"], 2)
            self.assertEqual(lm["glue_lines"], 6)
            self.assertGreater(lm["core_lines"], 0)

            # Missing structure_map.md reports honest unchecked_scope entry
            (root / "structure_map.md").unlink()
            miss_f, miss_u = check_unregistered_units(td)
            self.assertEqual(miss_f, [])
            self.assertEqual(len(miss_u), 1)
            self.assertEqual(miss_u[0]["item"], "expansion_guard:unit_registration")



    def test_bridge_native_adapters_and_env_override_consistency(self) -> None:
        import os
        import subprocess as _sp
        from zhiyi.runner._exam_runner import resolve_unit_module_path

        # 1. zhiyimap v2.1.0 native catalog.json (via --out tmp file, schema_version "1.0", conflict/gap/stale/unknown)
        native_map = {
            "schema_version": "1.0",
            "summary": {"by_scope": {"repo": 3, "docs": 1}},
            "facts_by_id": {
                "FACT-02": {
                    "fact_id": "FACT-02", "category": "arch", "subcategory": "layer",
                    "scope": "repo", "status": "gap", "summary": "missing spec link",
                    "source_ref": "docs/a.md:10", "fingerprint": "fp2",
                },
                "FACT-01": {
                    "fact_id": "FACT-01", "category": "env", "subcategory": "var",
                    "scope": "repo", "status": "conflict", "summary": "conflicting default",
                    "source_ref": "src/a.py:4", "fingerprint": "fp1",
                },
                "FACT-03": {
                    "fact_id": "FACT-03", "category": "docs", "subcategory": "note",
                    "scope": "docs", "status": "unknown", "summary": "unparsed binary",
                    "source_ref": "assets/x.bin", "fingerprint": "fp3",
                },
                "FACT-04": {
                    "fact_id": "FACT-04", "category": "docs", "subcategory": "note",
                    "scope": "docs", "status": "ok", "summary": "verified fact",
                    "source_ref": "README.md:1", "fingerprint": "fp4",
                },
            },
        }
        seen_map_argv: list[str] = []

        def _fake_map_run(cmd, **kw):
            seen_map_argv.extend(cmd)
            out_idx = cmd.index("--out") + 1
            Path(cmd[out_idx]).write_text(json.dumps(native_map), encoding="utf-8")
            return _sp.CompletedProcess(cmd, 0, stdout="", stderr="")

        with tempfile.TemporaryDirectory(prefix="zhiyi_map_bridge_") as td:
            with (
                unittest.mock.patch("zhiyi.bridges._common.shutil.which", return_value="/usr/bin/zhiyimap"),
                unittest.mock.patch("zhiyi.bridges._common.subprocess.run", side_effect=_fake_map_run),
            ):
                env_map = run_zhiyimap(td)
            self.assertEqual(seen_map_argv[1:3], ["scan", td])
            self.assertEqual(env_map["source"], "zhiyimap")
            self.assertEqual(env_map["schema_version"], "1.0.0")
            self.assertEqual(env_map["checked_scope"], ["zhiyimap:docs", "zhiyimap:repo"])
            self.assertEqual([f["logical_id"] for f in env_map["findings"]], ["FACT-01", "FACT-02"])
            self.assertTrue(all(f["confirmed_by"] == "rule" and f["evidence"] for f in env_map["findings"]))
            self.assertEqual(env_map["unchecked_scope"], [{"item": "FACT-03", "reason": "unparsed binary"}])

            # Canonical FactEnvelope fallback on stdout when --out file is not written
            canon_map = {
                "source": "zhiyimap", "schema_version": "1.0.0",
                "checked_scope": ["repo"], "unchecked_scope": [], "findings": [],
            }
            with (
                unittest.mock.patch("zhiyi.bridges._common.shutil.which", return_value="/usr/bin/zhiyimap"),
                unittest.mock.patch(
                    "zhiyi.bridges._common.subprocess.run",
                    return_value=_sp.CompletedProcess(["zhiyimap"], 0, stdout=json.dumps(canon_map), stderr=""),
                ),
            ):
                env_canon = run_zhiyimap(td)
            self.assertEqual(env_canon["checked_scope"], ["repo"])
            self.assertEqual(env_canon["findings"], [])

        # 2. zhiyienv v0.3.1 native exit 1 JSON (coverage, verdicts, undecided)
        native_env = {
            "coverage": {
                "scanned": [".env.example", "src/cfg.py"],
                "unreadable": ["secrets.enc"],
                "partial_parse": ["deploy.yaml"],
                "unsupported": ["legacy.ini"],
            },
            "verdicts": [
                {"boundary": "PORT", "status": "ok", "decision": "match", "detail": ""},
                {
                    "boundary": "DATABASE_URL", "status": "drift", "drift": True,
                    "detail": "missing in .env.example", "evidence": ["src/cfg.py:12"],
                },
            ],
            "undecided": [
                {"file": "src/dyn.py", "line": 42, "kind": "dynamic_key", "reason": "computed env name"}
            ],
        }
        with (
            unittest.mock.patch("zhiyi.bridges._common.shutil.which", return_value="/usr/bin/zhiyienv"),
            unittest.mock.patch(
                "zhiyi.bridges._common.subprocess.run",
                return_value=_sp.CompletedProcess(["zhiyienv", "check", ".", "--json"], 1, stdout=json.dumps(native_env), stderr=""),
            ) as mock_env_run,
        ):
            res_env = run_zhiyienv(str(ROOT))
        self.assertEqual(mock_env_run.call_args.args[0][1:], ["check", ".", "--json"])
        self.assertEqual(res_env["schema_version"], "1.0.0")
        self.assertEqual(res_env["checked_scope"], [".env.example", "src/cfg.py"])
        self.assertEqual(len(res_env["findings"]), 1)
        self.assertEqual(res_env["findings"][0]["logical_id"], "env:DATABASE_URL")
        self.assertEqual(res_env["findings"][0]["confirmed_by"], "rule")
        self.assertIn({"item": "secrets.enc", "reason": "unreadable"}, res_env["unchecked_scope"])
        self.assertIn({"item": "deploy.yaml", "reason": "partial_parse"}, res_env["unchecked_scope"])
        self.assertIn({"item": "legacy.ini", "reason": "unsupported"}, res_env["unchecked_scope"])
        self.assertIn({"item": "src/dyn.py:42", "reason": "dynamic_key: computed env name"}, res_env["unchecked_scope"])

        # 3. zhiyilink exit 2 (no_baseline) AND exit 1 native JSON (Undecided + Lost/Orphan/Suspect)
        with (
            unittest.mock.patch("zhiyi.bridges._common.shutil.which", return_value="/usr/bin/zhiyilink"),
            unittest.mock.patch(
                "zhiyi.bridges._common.subprocess.run",
                return_value=_sp.CompletedProcess(["zhiyilink", "check", ".", "--json"], 2, stdout="", stderr="error: no_baseline"),
            ),
        ):
            res_nobase = run_zhiyilink(str(ROOT))
        self.assertEqual(res_nobase["checked_scope"], [])
        self.assertEqual(res_nobase["unchecked_scope"], [{"item": "zhiyilink", "reason": "baseline_missing"}])

        native_link = {
            "exit_code": 1,
            "counts": {"lost": 1, "orphan": 1, "suspect": 1, "undecided": 1},
            "findings": [
                {"kind": "Undecided", "spec_id": "SPEC-U1", "reason": "ambiguous target"},
                {"kind": "Lost", "rule_id": "R1", "spec_id": "SPEC-1", "reason": "symbol deleted", "detail_targets": ["a.py"]},
                {"kind": "Orphan", "rule_id": "R2", "spec_id": "SPEC-2", "reason": "unlinked code", "detail_targets": ["b.py"]},
                {"kind": "Suspect", "rule_id": "R3", "spec_id": "SPEC-3", "reason": "hash changed", "detail_targets": ["c.py"]},
            ],
        }
        with (
            unittest.mock.patch("zhiyi.bridges._common.shutil.which", return_value="/usr/bin/zhiyilink"),
            unittest.mock.patch(
                "zhiyi.bridges._common.subprocess.run",
                return_value=_sp.CompletedProcess(["zhiyilink", "check", ".", "--json"], 1, stdout=json.dumps(native_link), stderr=""),
            ),
        ):
            res_link = run_zhiyilink(str(ROOT))
        self.assertEqual(res_link["checked_scope"], ["zhiyilink:check"])
        self.assertEqual(res_link["unchecked_scope"], [{"item": "SPEC-U1", "reason": "ambiguous target"}])
        self.assertEqual(
            [f["logical_id"] for f in res_link["findings"]],
            ["Lost:SPEC-1", "Orphan:SPEC-2", "Suspect:SPEC-3"],
        )
        self.assertTrue(all(f["confirmed_by"] == "rule" for f in res_link["findings"]))

        # 4. Env-override consistency in resolve_unit_module_path and run_verify
        with tempfile.TemporaryDirectory(prefix="zhiyi_env_ov_") as td:
            root = Path(td)
            (root / "zhiyi.toml").write_text('[harness]\npreset = "guided"\ndefault_lang = "python"\ntarget_src_root = "src"\n', encoding="utf-8")
            (root / "zhiyi" / "runner").mkdir(parents=True)
            (root / "zhiyi" / "runner" / "a.py").write_text("x = 1\n", encoding="utf-8")
            (root / "zhiyi" / "runner" / "b.py").write_text("y = 2\n", encoding="utf-8")
            with unittest.mock.patch.dict(os.environ, {
                "ZHIYI_DEFAULT_LANG": "rust",
                "ZHIYI_TARGET_SRC_ROOT": "crates",
                "ZHIYI_BUDGET_MAX_GLUE_FILES": "1",
            }):
                rel_mod, _, err = resolve_unit_module_path(td, "demo_unit")
                self.assertIsNone(err)
                self.assertEqual(rel_mod, os.path.join("crates", "demo_unit.rs"))
                ver = run_verify(td, preset="guided", only="map")
                ver_ids = {f["logical_id"] for f in ver["data"]["merged_envelope"]["findings"]}
                self.assertIn("expansion:glue_file_budget", ver_ids)

    def test_human_text_output_and_json_preservation(self) -> None:
        from zhiyi.cli.main import main as run_cli_main

        with tempfile.TemporaryDirectory(prefix="zhiyi_text_render_") as td:
            buf_cfg = io.StringIO()
            with redirect_stdout(buf_cfg):
                self.assertEqual(run_cli_main(["config", "show"], cwd=td), 0)
            cfg_txt = buf_cfg.getvalue()
            self.assertTrue(cfg_txt.startswith("[OK] config (exit=0)"))
            self.assertNotIn("data: {", cfg_txt)
            self.assertIn("zhiyi.toml: not found (using defaults)", cfg_txt)
            self.assertIn("[harness]", cfg_txt)
            self.assertIn("preset = guided  (default)", cfg_txt)

            buf_cfg_json = io.StringIO()
            with redirect_stdout(buf_cfg_json):
                self.assertEqual(run_cli_main(["config", "show", "--json"], cwd=td), 0)
            cfg_json = json.loads(buf_cfg_json.getvalue())
            self.assertEqual(cfg_json["command"], "config")
            self.assertEqual(cfg_json["exit_code"], 0)
            self.assertIn("config", cfg_json["payload"]["data"])

        buf_st = io.StringIO()
        with redirect_stdout(buf_st):
            self.assertEqual(run_cli_main(["status"], cwd=str(ROOT)), 0)
        st_txt = buf_st.getvalue()
        self.assertTrue(st_txt.startswith("[OK] status (exit=0)"))
        self.assertNotIn("data: {", st_txt)
        self.assertGreater(len(st_txt.splitlines()), 5)
        self.assertIn("units:", st_txt)

        buf_st_json = io.StringIO()
        with redirect_stdout(buf_st_json):
            self.assertEqual(run_cli_main(["status", "--json"], cwd=str(ROOT)), 0)
        st_json = json.loads(buf_st_json.getvalue())
        self.assertEqual(st_json["command"], "status")
        self.assertEqual(st_json["exit_code"], 0)
        self.assertIn("units", st_json["payload"]["data"])

if __name__ == "__main__":
    unittest.main()
