import ast
import hashlib
import importlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

UNITS = [
    "fact_envelope_core",
    "decision_ledger_core",
    "lexer_scan_core",
    "complexity_core",
    "config_sandbox_core",
    "policy_preset_core",
    "role_access_core",
    "report_verify_core",
    "cli_registry_core",
    "guard_scope_core",
    "link_review_core",
    "kp_prep_design_core",
    "kp_exam_attrib_core",
    "status_drift_core",
]

ALLOWED_CORE_IMPORTS = {
    "fact_envelope_core": set(),
    "decision_ledger_core": set(),
    "lexer_scan_core": set(),
    "complexity_core": {"zhiyi.core", "zhiyi.core.lexer_scan_core"},
    "config_sandbox_core": set(),
    "policy_preset_core": {"zhiyi.core", "zhiyi.core.fact_envelope_core", "zhiyi.core.config_sandbox_core"},
    "role_access_core": {"zhiyi.core", "zhiyi.core.fact_envelope_core", "zhiyi.core.decision_ledger_core"},
    "report_verify_core": {"zhiyi.core", "zhiyi.core.fact_envelope_core", "zhiyi.core.decision_ledger_core"},
    "cli_registry_core": {"zhiyi.core", "zhiyi.core.fact_envelope_core"},
    "guard_scope_core": {"zhiyi.core", "zhiyi.core.fact_envelope_core"},
    "link_review_core": {"zhiyi.core", "zhiyi.core.fact_envelope_core"},
    "kp_prep_design_core": {
        "zhiyi.core",
        "zhiyi.core.fact_envelope_core",
        "zhiyi.core.decision_ledger_core",
        "zhiyi.core.role_access_core",
    },
    "kp_exam_attrib_core": {
        "zhiyi.core",
        "zhiyi.core.fact_envelope_core",
        "zhiyi.core.complexity_core",
        "zhiyi.core.kp_prep_design_core",
    },
    "status_drift_core": {
        "zhiyi.core",
        "zhiyi.core.fact_envelope_core",
        "zhiyi.core.decision_ledger_core",
        "zhiyi.core.guard_scope_core",
        "zhiyi.core.kp_exam_attrib_core",
    },
}

FORBIDDEN_IO = {"os", "sys", "pathlib", "subprocess", "socket", "urllib", "http", "shutil", "io", "tempfile", "glob"}
EXC_MAP = {"ValueError": ValueError, "TypeError": TypeError, "KeyError": KeyError}
REQUIRED_SANDBOX_CAPS = [
    "argv_exec",
    "fail_closed_probe",
    "home_secret_isolation",
    "network_deny",
    "process_group_reap",
    "write_lock",
]


def _tuples_to_lists(val):
    if isinstance(val, tuple):
        return [_tuples_to_lists(v) for v in val]
    if isinstance(val, list):
        return [_tuples_to_lists(v) for v in val]
    if isinstance(val, dict):
        return {k: _tuples_to_lists(v) for k, v in val.items()}
    return val


def _iter_cases(data):
    if "cases" in data:
        for case in data["cases"]:
            yield case["function"], case
    elif "functions" in data:
        for fn_name, cases in data["functions"].items():
            for case in cases:
                yield fn_name, case


class TestZhiyiVNextCores(unittest.TestCase):
    def test_all_853_blind_cases_and_schema(self):
        total = 0
        for unit in UNITS:
            mod = importlib.import_module(f"zhiyi.core.{unit}")
            data = json.loads((ROOT / "units" / unit / "cases.json").read_text(encoding="utf-8"))
            rn = data.get("runner_notes")
            self.assertIsInstance(rn, dict, f"{unit}: runner_notes must be a dict")
            tuple_fns = set(rn.get("tuple_functions", []))
            for fn_name, case in _iter_cases(data):
                total += 1
                fn = getattr(mod, fn_name)
                args = case.get("args", [])
                kwargs = case.get("kwargs", {})
                raises = (
                    case.get("raises")
                    or case.get("expect_error")
                    or case.get("expected_error")
                    or case.get("raises_error")
                    or case.get("error")
                )
                cid = case.get("id", f"{fn_name}#{total}")
                if raises:
                    with self.assertRaises(EXC_MAP[raises], msg=f"{unit}:{cid}"):
                        (fn(**args) if isinstance(args, dict) else fn(*args, **kwargs))
                else:
                    got = fn(**args) if isinstance(args, dict) else fn(*args, **kwargs)
                    if "expect_partial" in case:
                        for k, v in case["expect_partial"].items():
                            self.assertEqual(got.get(k), v, f"{unit}:{cid}:{k}")
                        for k in case.get("expect_non_empty_fields", []):
                            self.assertTrue(bool(got.get(k)), f"{unit}:{cid}:non_empty:{k}")
                    else:
                        exp_raw = case["expected"] if "expected" in case else case["expect"]
                        got_cmp = _tuples_to_lists(got) if fn_name in tuple_fns else got
                        self.assertEqual(got_cmp, exp_raw, f"{unit}:{cid}")
        self.assertEqual(total, 853)

    def test_single_source_and_manifest_hashes(self):
        for unit in UNITS:
            udir = ROOT / "units" / unit
            manifest = json.loads((udir / ".build_manifest.json").read_text(encoding="utf-8"))
            src_path = ROOT / "zhiyi" / "core" / f"{unit}.py"
            self.assertTrue(src_path.exists())
            self.assertEqual(hashlib.sha256(src_path.read_bytes()).hexdigest(), manifest["shipped_sha256"])
            self.assertEqual(hashlib.sha256((udir / "spec.md").read_bytes()).hexdigest(), manifest["spec_sha256"])
            self.assertEqual(hashlib.sha256((udir / "design.md").read_bytes()).hexdigest(), manifest["design_sha256"])
            self.assertEqual(hashlib.sha256((udir / "cases.json").read_bytes()).hexdigest(), manifest["cases_sha256"])
            self.assertFalse((udir / f"{unit}.py").exists(), f"Duplicate source in units/{unit}")

    def test_dogfood_complexity_and_pure_stdlib(self):
        from zhiyi.core import complexity_core

        stdlib = set(sys.stdlib_module_names)
        for unit in UNITS:
            src = (ROOT / "zhiyi" / "core" / f"{unit}.py").read_text(encoding="utf-8")
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root_mod = alias.name.split(".")[0]
                        self.assertNotIn(root_mod, FORBIDDEN_IO, f"{unit} imports forbidden I/O {alias.name}")
                        self.assertIn(root_mod, stdlib, f"{unit} imports non-stdlib {alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    modname = node.module or ""
                    if modname in ALLOWED_CORE_IMPORTS[unit]:
                        if modname == "zhiyi.core":
                            for alias in node.names:
                                full = f"zhiyi.core.{alias.name}"
                                self.assertIn(full, ALLOWED_CORE_IMPORTS[unit], f"{unit} imports disallowed {full}")
                        continue
                    root_mod = modname.split(".")[0]
                    self.assertNotIn(root_mod, FORBIDDEN_IO, f"{unit} imports forbidden I/O {modname}")
                    self.assertIn(root_mod, stdlib, f"{unit} imports non-stdlib {modname}")

            report = complexity_core.analyze_code("python", src)
            self.assertTrue(report["passed"], f"Complexity violation in {unit}: {report['functions']}")

    def test_fourteen_core_end_to_end_pipeline(self):
        from zhiyi.core import (
            cli_registry_core,
            complexity_core,
            config_sandbox_core,
            decision_ledger_core,
            fact_envelope_core,
            guard_scope_core,
            kp_exam_attrib_core,
            kp_prep_design_core,
            lexer_scan_core,
            link_review_core,
            policy_preset_core,
            report_verify_core,
            role_access_core,
            status_drift_core,
        )

        # 1. CLI Registry (#9) parses verify command
        parsed = cli_registry_core.parse_argv(["verify", "--preset", "strict"])
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["command"], "verify")

        # 2. Lexer + Complexity (#3, #4)
        rust_src = 'fn is_url(s: &str) -> bool {\n    s.starts_with("http://")\n}\n'
        blanked = lexer_scan_core.blank_code("rust", rust_src)
        self.assertEqual(len(blanked), len(rust_src))
        comp = complexity_core.analyze_code("rust", rust_src)
        self.assertTrue(comp["passed"])

        # 3. Config/Sandbox (#5) + FactEnvelope (#1) + DecisionLedger (#2) + PolicyPreset (#6)
        sb = config_sandbox_core.evaluate_sandbox_policy("linux", {k: True for k in REQUIRED_SANDBOX_CAPS})
        self.assertTrue(sb["allowed"])
        env = fact_envelope_core.normalize_envelope(
            source="zhiyienv",
            schema_version="1.0.0",
            checked_scope=["src/url.rs"],
            unchecked_scope=[{"item": "zhiyilink", "reason": "tool_not_installed"}],
            findings=[{
                "logical_id": "ENV-001",
                "summary": "APP_BASE_URL missing from .env.example",
                "status": "open",
                "confirmed_by": "rule",
                "evidence": {"file": "src/url.rs", "symbol": "is_url"},
            }],
        )
        fp = decision_ledger_core.compute_subject_fingerprint("unit:url", "case_fold", "lowercase scheme & host")
        dec = decision_ledger_core.normalize_decision_entry({
            "id": "DEC-1", "scope": "unit:url", "topic": "case_fold",
            "fingerprint": fp, "status": "confirmed", "resolution": "lowercase", "actor": "human", "round": 1,
        })
        reconciled = decision_ledger_core.reconcile_ledger([dec], {"DEC-1": fp})
        strict_verdict = policy_preset_core.evaluate_gate_verdict(env, policy_preset_core.resolve_policy("strict"), sandbox_status=sb)
        self.assertEqual(strict_verdict["status"], "block")
        guided_verdict = policy_preset_core.evaluate_gate_verdict(env, policy_preset_core.resolve_policy("guided"), sandbox_status=sb)
        self.assertEqual(guided_verdict["status"], "warn")

        # 4. RoleAccess (#7) + ReportVerify (#8)
        builder_check = role_access_core.validate_dispatch_boundary(
            "code_builder", {"prompt_fn": "ok", "cases": "leak"}, file_paths=["prompt_is_url.txt", "Cases_url.JSON"]
        )
        self.assertFalse(builder_check["allowed"])
        good_report = {
            "verdict": "FLAG",
            "role": "overall_auditor",
            "rule_findings": [],
            "ai_findings": [],
            "unchecked": [{"item": "zhiyilink", "reason": "tool_not_installed"}],
            "human_decisions": [],
            "citations": [{"source": "src/url.rs", "quote": "fn is_url"}],
        }
        self.assertTrue(report_verify_core.verify_auditor_report(good_report, {"src/url.rs": rust_src}, env, reconciled)["ok"])

        # 5. GuardScope (#10) + LinkReview (#11)
        scope = guard_scope_core.evaluate_scope_boundary(["src/url.rs"], ["src/**"], ["src/secrets/**"])
        self.assertTrue(scope["passed"])
        link_rep = link_review_core.audit_unit_links("url_core", "zhiyi/core", ["SPEC-URL-01"], ["is_url"], [{"spec_id": "SPEC-URL-01", "fqn": "zhiyi.core.url_core::is_url"}], ["spec.md", "design.md", "cases.json"])
        self.assertTrue(link_rep["ok"])

        # 6. KP1/KP2a Prep (#12) -> KP3/KP4 Exam & Attribution (#13) -> Status & Drift (#14)
        spec_text = "# Spec\nSPEC-URL-01: normalize url.\n"
        acc = {
            "unit": "url_core",
            "cases": [{
                "id": "ACC-1", "kind": "executable", "spec_id": "SPEC-URL-01",
                "description": "normalizes url", "command": "python3 -m unittest",
            }],
        }
        kp1 = kp_prep_design_core.evaluate_kp1_prep(spec_text, acc, reconciled)
        self.assertTrue(kp1["ready"])

        cases_doc = {
            "unit": "url_core",
            "cases": [
                {"id": "U-1", "function": "is_url", "args": ["http://a"], "kwargs": {}, "expected": True, "raises": None},
                {"id": "U-2", "function": "is_url", "args": [123], "kwargs": {}, "expected": None, "raises": "TypeError"},
            ],
        }
        kp3 = kp_exam_attrib_core.grade_kp3_exam(
            cases_doc,
            [
                {"case_id": "U-1", "actual": True, "raised": None},
                {"case_id": "U-2", "actual": None, "raised": "TypeError"},
            ],
        )
        kp4 = kp_exam_attrib_core.evaluate_kp4_acceptance(
            acc, [{"case_id": "ACC-1", "passed": True, "actual": "ok"}], valid_spec_ids=["SPEC-URL-01"]
        )
        comp_py = kp_exam_attrib_core.reconcile_complexity("python", "def is_url(s):\n    return s.startswith('http://')\n")
        attrib = kp_exam_attrib_core.attribute_exam_outcome("url_core", kp3, comp_py, kp4_result=kp4)
        self.assertEqual(attrib["category"], "pass")

        gates = {
            "kp1_ready": True, "kp2_audited": True, "kp3_passed": True,
            "kp4_passed": True, "manifest_sealed": True, "halted": False,
        }
        status_env = status_drift_core.build_status_envelope(
            "url_core", gates, history={"exam_outcomes": ["pass"]}, decisions=reconciled, attribution=attrib
        )
        self.assertEqual(status_env["recommendation"]["stage"], "sealed")
        self.assertEqual(status_env["recommendation"]["status"], "sealed")
        self.assertFalse(status_env["drift"]["drift_detected"])


if __name__ == "__main__":
    unittest.main()
