"""Tests for Zhiyi-built product_audit_core and product_audit shell."""
from __future__ import annotations

from pathlib import Path

from zhiyi.pipeline import product_audit
from zhiyi.pipeline import product_audit_core as core


def test_contract_drift_and_self_enrichment():
    deps = core.parse_unit_deps("1. model (deps: none)\n2. core (deps: model)\n3. cli (deps: model, core)\n")
    assert deps == {"model": [], "core": ["model"], "cli": ["model", "core"]}

    produced = {
        "model": {"decision": ["status", "reason"]},
        "core": {"decision": ["state"]},
    }
    consumed = {
        "core": {"decision": [{"loc": "c1", "keys": ["status", "state"]}]},
        "cli": {"decision": [{"loc": "c2", "keys": ["stale"]}]},
    }
    res = core.check_contract_drift(deps, produced, consumed)
    assert len(res["enriched"]) == 1
    assert res["enriched"][0]["unit"] == "core"
    assert res["enriched"][0]["added_keys"] == ["state"]
    assert len(res["ghost_keys"]) == 1
    assert res["ghost_keys"][0]["downstream"] == "cli"
    assert "stale" in res["ghost_keys"][0]["ghost_keys"]


def test_classification_flow_engine_vs_shell():
    res = core.check_classification_flow(
        canonical_values={"boundary": ["ci", "app_runtime"], "status": ["assigned_boundary"]},
        producers={"boundary": {"ci": ["reader_config"]}, "status": {"assigned_boundary": ["model"]}},
        reader_roles={"ci": ["declare"], "app_runtime": ["read", "declare"]},
        engine_literals=["app_runtime"],
        shell_literals=["ci", "assigned_boundary"],
    )
    dead_vals = {d["value"] for d in res["engine_dead"]}
    assert dead_vals == {"ci", "assigned_boundary"}
    assert len(res["one_sided"]) == 1
    assert res["one_sided"][0]["boundary"] == "ci"


def test_e2e_audit_undecided_gate():
    tcs = [{"name": "t1", "files": ["a.sh", "b.py", "c.py", "d.py"], "literals": ["decide"]}]
    # Without 'undecided' in defined_verdicts, no mega-fixture blind-spot masking alert
    no_undecided = core.audit_e2e_coverage(tcs, ["decide", "inventory"], ["aligned"])
    kinds_no = {f["kind"] for f in no_undecided}
    assert "MEGA_FIXTURE_BLIND_SPOT_MASKING" not in kinds_no
    assert "MISSING_STATE_TRANSITION_TEST" in kinds_no
    assert "UNTESTED_CLI_COMMANDS" in kinds_no

    # With 'undecided' in defined_verdicts, mega-fixture masking IS flagged
    with_undecided = core.audit_e2e_coverage(tcs, ["decide"], ["aligned", "undecided"])
    kinds_yes = {f["kind"] for f in with_undecided}
    assert "MEGA_FIXTURE_BLIND_SPOT_MASKING" in kinds_yes

    # Adding 'stale_decisions' satisfies the state-transition check
    tcs_with_stale = [{"name": "t2", "files": ["a.py"], "literals": ["decide", "stale_decisions"]}]
    res_stale = core.audit_e2e_coverage(tcs_with_stale, ["decide"], ["aligned"])
    assert "MISSING_STATE_TRANSITION_TEST" not in {f["kind"] for f in res_stale}


def test_product_audit_passes_on_zhiyi_repo():
    repo_root = Path(__file__).resolve().parents[1]
    rep = product_audit.run_product_audit(str(repo_root))
    assert rep["summary"]["ok"] is True
    assert rep["summary"]["status"] == "PASS"


def test_kp_design_nested_generic_params():
    from zhiyi.pipeline import kp_design

    sig = kp_design._canonical_def_sig(
        {
            "name": "check_contract_drift",
            "params": "deps: dict[str, list[str]], unit_produced: dict[str, dict[str, list[str]]]",
            "ret": "dict",
        },
        "python",
    )
    assert sig == "def check_contract_drift(deps, unit_produced)"

