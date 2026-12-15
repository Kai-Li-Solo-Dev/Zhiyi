"""Integration tests for KP4 verify wiring (review, acceptance, preset complexity, gate_diff structure_map)."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

from zhiyi.core import role_access_core
from zhiyi.runner._pipeline_ext import run_build
from zhiyi.runner._verify_wiring import run_acceptance_gate
from zhiyi.runner.pipeline import run_verify


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class TestRoleAccessGateDiff(unittest.TestCase):
    def test_gate_diff_allows_structure_map(self) -> None:
        policy = role_access_core.get_role_policy("overall_auditor", mode="gate_diff")
        self.assertIn("structure_map", policy["allowed_artifacts"])
        self.assertNotIn("structure_map", policy["forbidden_artifacts"])
        self.assertTrue(
            role_access_core.is_artifact_allowed("overall_auditor", "structure_map", mode="gate_diff")
        )


class TestReviewGate(unittest.TestCase):
    def _make_clean_repo(self, root: Path) -> None:
        src = "def add(a, b):\n    return a + b\n"
        spec = "# Spec\n- SPEC-ADD-01: add two ints.\n"
        design = "# Design\n- add(a, b)\n"
        cases = json.dumps({"unit": "adder", "cases": []})
        _write(root / "zhiyi.toml", '[harness]\npreset = "strict"\ntarget_src_root = "src"\n')
        _write(root / "structure_map.md", "# Map\n- `adder` (`src/adder.py`)\n")
        _write(root / "src" / "adder.py", src)
        _write(root / "units" / "adder" / "spec.md", spec)
        _write(root / "units" / "adder" / "design.md", design)
        _write(root / "units" / "adder" / "cases.json", cases)
        manifest = {
            "unit": "adder",
            "shipped_path": "src/adder.py",
            "shipped_sha256": _sha(src),
            "spec_sha256": _sha(spec),
            "design_sha256": _sha(design),
            "cases_sha256": _sha(cases),
        }
        _write(root / "units" / "adder" / ".build_manifest.json", json.dumps(manifest))

    def test_clean_review_passes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._make_clean_repo(root)
            res = run_verify(str(root), preset="strict", only="review")
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["exit_code"], 0)

    def test_hash_drift_blocks_strict(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._make_clean_repo(root)
            _write(root / "src" / "adder.py", "def add(a, b):\n    return a + b + 1\n")
            res = run_verify(str(root), preset="strict", only="review")
            self.assertFalse(res["ok"])
            self.assertEqual(res["exit_code"], 1)
            findings = res["data"]["merged_envelope"]["findings"]
            self.assertTrue(any("hash_drift" in f["logical_id"] for f in findings))

    def test_missing_structure_map_entry_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._make_clean_repo(root)
            _write(root / "structure_map.md", "# Map\n(empty)\n")
            res = run_verify(str(root), preset="strict", only="review")
            self.assertFalse(res["ok"])
            findings = res["data"]["merged_envelope"]["findings"]
            self.assertTrue(any("missing_doc_map_entry" in f["logical_id"] for f in findings))

    def test_missing_manifest_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._make_clean_repo(root)
            (root / "units" / "adder" / ".build_manifest.json").unlink()
            res = run_verify(str(root), preset="strict", only="review")
            self.assertFalse(res["ok"])
            findings = res["data"]["merged_envelope"]["findings"]
            self.assertTrue(any("missing_manifest" in f["logical_id"] for f in findings))


class TestAcceptanceGate(unittest.TestCase):
    def test_executable_acceptance_passes_in_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(root / "zhiyi.toml", '[harness]\npreset = "strict"\n')
            _write(root / "units" / "demo" / "spec.md", "# Spec\n- SPEC-D-01: ok\n")
            acc = {
                "unit": "demo",
                "cases": [
                    {
                        "id": "ACC-D-01",
                        "kind": "executable",
                        "spec_id": "SPEC-D-01",
                        "description": "prints 123 in sandbox",
                        "command": "python3 -c 'print(123)'",
                    }
                ],
            }
            _write(root / "units" / "demo" / "acceptance.json", json.dumps(acc))
            res = run_verify(str(root), preset="strict", only="acceptance")
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["exit_code"], 0)

    def test_paper_only_acceptance_blocked_even_in_guided(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(root / "zhiyi.toml", '[harness]\npreset = "guided"\n')
            _write(root / "units" / "demo" / "spec.md", "# Spec\n- SPEC-D-01: ok\n")
            acc = {
                "unit": "demo",
                "cases": [
                    {
                        "id": "ACC-D-01",
                        "kind": "paper",
                        "spec_id": "SPEC-D-01",
                        "description": "paper only",
                        "command": "paper",
                    }
                ],
            }
            _write(root / "units" / "demo" / "acceptance.json", json.dumps(acc))
            res = run_verify(str(root), preset="guided", only="acceptance")
            self.assertFalse(res["ok"])
            self.assertIn(res["exit_code"], (1, 3))
            self.assertTrue(res["data"]["verdict"]["invariant_violations"])

    def test_unavailable_sandbox_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(root / "units" / "demo" / "acceptance.json", json.dumps({"unit": "demo", "cases": []}))
            env, _ = run_acceptance_gate(str(root), {}, {"allowed": False, "backend": "none"})
            self.assertTrue(any("sandbox_unavailable" in f["logical_id"] for f in env["findings"]))


class TestPresetComplexityBuild(unittest.TestCase):
    def test_rust_preset_build_seals_real_complexity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / "zhiyi.toml",
                '[harness]\npreset = "strict"\ntarget_src_root = "src"\n'
                '[lang.rust]\nprobe = ["python3"]\n'
                'check_cmd = ["python3", "-c", "print(1)"]\n'
                'test_cmd = ["python3", "-c", "print(2)"]\n',
            )
            _write(root / "units" / "calc" / "lang.txt", "rust\n")
            _write(root / "units" / "calc" / "spec.md", "# Spec\n- SPEC-C-01: calc\n")
            _write(root / "src" / "calc.rs", "pub fn add(a: i32, b: i32) -> i32 {\n    if a > 0 { a + b } else { b }\n}\n")
            res = run_build(str(root), "calc")
            self.assertTrue(res["ok"], res)
            manifest = res["data"]["manifest"]
            self.assertGreaterEqual(manifest["max_cc"], 2)
            self.assertGreaterEqual(manifest["max_non_empty_lines"], 3)

    def test_rust_preset_build_blocks_excessive_complexity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / "zhiyi.toml",
                '[harness]\npreset = "strict"\ntarget_src_root = "src"\n'
                '[lang.rust]\nprobe = ["python3"]\n'
                'check_cmd = ["python3", "-c", "print(1)"]\n'
                'test_cmd = ["python3", "-c", "print(2)"]\n',
            )
            _write(root / "units" / "big" / "lang.txt", "rust\n")
            _write(root / "units" / "big" / "spec.md", "# Spec\n- SPEC-B-01: big\n")
            branches = "\n".join(f"    if x == {i} {{ return {i}; }}" for i in range(12))
            _write(root / "src" / "big.rs", f"pub fn f(x: i32) -> i32 {{\n{branches}\n    0\n}}\n")
            res = run_build(str(root), "big")
            self.assertFalse(res["ok"])
            self.assertEqual(res["exit_code"], 1)
            self.assertIn("complexity", res["summary"])

    def test_custom_lang_marks_complexity_unchecked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / "zhiyi.toml",
                '[harness]\npreset = "strict"\ntarget_src_root = "src"\n'
                '[lang.customx]\nextensions = [".cx"]\nprobe = ["python3"]\n'
                'check_cmd = ["python3", "-c", "print(1)"]\n'
                'test_cmd = ["python3", "-c", "print(2)"]\n'
                'sandbox_env = {}\ntest_globs = []\n',
            )
            _write(root / "units" / "modx" / "lang.txt", "customx\n")
            _write(root / "src" / "modx.cx", "fn ok() {}\n")
            res = run_build(str(root), "modx")
            self.assertTrue(res["ok"], res)
            self.assertEqual(
                res["data"]["unchecked"],
                [{"item": "complexity:customx", "reason": "no_complexity_provider"}],
            )
            self.assertEqual(
                res["data"]["manifest"]["unchecked"],
                [{"item": "complexity:customx", "reason": "no_complexity_provider"}],
            )


if __name__ == "__main__":
    unittest.main()
