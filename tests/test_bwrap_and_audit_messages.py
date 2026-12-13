"""Regression tests for clean missing-bwrap error, doctor FAIL, and accurate audit downgrade warning."""
from __future__ import annotations

from zhiyi.pipeline import kp_audit_pack
from zhiyi.sandbox import box


def test_box_missing_bwrap_returns_clean_broken_message(monkeypatch):
    def _raise_fnf(*args, **kwargs):
        raise FileNotFoundError("bwrap")

    monkeypatch.setattr(box.subprocess, "run", _raise_fnf)
    _, runs = box.run_full("def f(): return 1\n", "f", [], [[]])
    assert len(runs) == 1
    assert "broken" in runs[0]
    assert "bwrap (bubblewrap) not found" in runs[0]["broken"]


def test_pass_downgraded_to_flag_does_not_say_auditor_emitted_flag():
    v = kp_audit_pack.parse_audit_verdict("Looks good.\nVERDICT: PASS", req_ids=["1", "2"])
    assert v["verdict"] == "FLAG"
    assert v["ok"] is False
    assert v["missing_reqs"] == ["1", "2"]
    assert v["invalid_flag"] is False
    summary = kp_audit_pack.format_audit_summary("u1", v, 1.0, lang="en")
    assert "did not explicitly audit: REQ-1, REQ-2" in summary
    assert "Auditor emitted FLAG without citing" not in summary


def test_bare_flag_without_req_still_marks_invalid_flag():
    v = kp_audit_pack.parse_audit_verdict("Something feels off.\nVERDICT: FLAG", req_ids=["1"])
    assert v["verdict"] == "FLAG"
    assert v["invalid_flag"] is True


def test_check_design_without_bwrap_stops_with_clear_message(tmp_path, monkeypatch):
    """The path users hit: check-design runs the KP2a precheck through agent_entry.execute_bash.
    Without bwrap it must stop with the install message, not a FileNotFoundError traceback,
    and must not run anything outside the sandbox."""
    import shutil
    from pathlib import Path

    import pytest

    from zhiyi.pipeline import keypoints
    from zhiyi.sandbox import backend as sandbox_backend

    src = Path(__file__).resolve().parents[1] / "examples" / "dogfood-precheck"
    product = tmp_path / "product"
    shutil.copytree(src, product)
    unit = product / "units" / "python_param_types"

    real_which = shutil.which
    monkeypatch.setattr(sandbox_backend.sys, "platform", "linux")
    monkeypatch.setattr(sandbox_backend.shutil, "which", lambda name, *a, **k: None if name == "bwrap" else real_which(name, *a, **k))
    sandbox_backend.reset_probe_cache()

    def no_unsandboxed_run(*args, **kwargs):
        raise AssertionError("a case was run without the sandbox")

    monkeypatch.setattr(sandbox_backend.subprocess, "Popen", no_unsandboxed_run)
    try:
        with pytest.raises(ValueError, match=r"bwrap \(bubblewrap\) not found"):
            keypoints.check_design(unit)
    finally:
        sandbox_backend.reset_probe_cache()
