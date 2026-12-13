"""Unit tests for the max-functions-per-unit check-design gate."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from zhiyi.pipeline import keypoints as kp
from zhiyi.pipeline import kp_precheck


def _make_unit(tmp_path: Path, n_fns: int) -> Path:
    """Create a minimal valid Python unit with n_fns functions."""
    (tmp_path / "structure_map.md").write_text(
        "# Map\n\n## 0. Usage\n- Who: dev\n- When / why: test\n- With what: cli\n"
        "- Scale / bounds: small\n- What users value: accuracy\n- Out of scope: none\n\n"
        "## 1. Reference Structure\n- ref\n\n"
        "## 2. Current Structure\n- cur\n\n"
        "## 3. Target Structure\n- tgt\n\n"
        "## 4. Units\n1. sample (lang: python | deps: none): sample unit\n",
        encoding="utf-8",
    )
    (tmp_path / "acceptance.json").write_text(
        json.dumps({"case": "smoke", "method": "real_run", "expected": {"ok": True}, "actual": {"ok": True}}),
        encoding="utf-8",
    )
    u = tmp_path / "units" / "sample"
    u.mkdir(parents=True)
    (u / "mode.txt").write_text("language: python\nmode: direct\nwriter: config\nstructure_map: ../../structure_map.md\n", encoding="utf-8")
    (u / "spec.md").write_text(
        "# sample\n\n## Goal\nTest max functions gate.\n\n## Requirements\n1. Add one to input integer.\n\n## Scope\nPure Python.\n",
        encoding="utf-8",
    )
    fn_blocks = []
    fn_names = []
    for i in range(n_fns):
        name = f"fn_{i:02d}"
        fn_names.append(name)
        fn_blocks.append(
            f"### {name}\n"
            f"- 拿到：`x: int`\n"
            f"- 交出：`int`\n"
            f"- 要做的事：Add one to input integer `x` and return `x + 1`.\n"
            f"- 例子：`{name}(1)` -> `2`\n"
        )
        (u / f"cases_{name}.json").write_text(
            json.dumps({"函式": name, "題": [{"名字": "basic", "reqs": [1], "參數": [1], "預期": 2}]}),
            encoding="utf-8",
        )
    cov = f"## Requirement Coverage\n- REQ-1: {', '.join(fn_names)}\n"
    (u / "design.md").write_text("# sample\n\n" + "\n".join(fn_blocks) + "\n" + cov, encoding="utf-8")
    return u


def test_max_functions_default_allows_20(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ZHIYI_MAX_FUNCTIONS_PER_UNIT", raising=False)
    monkeypatch.setattr(kp_precheck, "precheck_all", lambda folder: "PASS precheck (mock)")
    u = _make_unit(tmp_path, 20)
    out = kp.check_design(u)
    assert "PASS check-design" in out


def test_max_functions_default_blocks_21(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ZHIYI_MAX_FUNCTIONS_PER_UNIT", raising=False)
    monkeypatch.setattr(kp_precheck, "precheck_all", lambda folder: "PASS precheck (mock)")
    u = _make_unit(tmp_path, 21)
    with pytest.raises(ValueError, match=r"Too many functions in one unit: 21 > 20"):
        kp.check_design(u)


def test_max_functions_env_override_and_disable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(kp_precheck, "precheck_all", lambda folder: "PASS precheck (mock)")
    u = _make_unit(tmp_path, 16)

    monkeypatch.setenv("ZHIYI_MAX_FUNCTIONS_PER_UNIT", "15")
    with pytest.raises(ValueError, match=r"Too many functions in one unit: 16 > 15"):
        kp.check_design(u)

    monkeypatch.setenv("ZHIYI_MAX_FUNCTIONS_PER_UNIT", "0")
    out = kp.check_design(u)
    assert "PASS check-design" in out


def test_max_functions_allows_already_locked_legacy_unit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ZHIYI_MAX_FUNCTIONS_PER_UNIT", raising=False)
    monkeypatch.setattr(kp_precheck, "precheck_all", lambda folder: "PASS precheck (mock)")
    u = _make_unit(tmp_path, 21)
    locked = {"函式": [f"fn_{i:02d}" for i in range(21)]}
    monkeypatch.setattr(kp_precheck.function_list, "record_of", lambda folder: locked)
    out = kp.check_design(u)
    assert "PASS check-design" in out
