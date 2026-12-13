"""Regression tests for single-source zero-arg design contract and parser normalization."""
from __future__ import annotations

import pytest

from zhiyi.pipeline import architect_direct as arch_direct
from zhiyi.pipeline import kp_design


@pytest.mark.parametrize(
    "marker",
    ["無", "（無）", "(無)", "無參數", "无参数", "沒有", "none", "None", "(none)", "`none`", "()", "void", "no args"],
)
def test_parse_design_md_normalizes_zero_arg_markers(marker: str):
    md = (
        "# stub_unit Design\n\n"
        "### stub_text\n"
        f"- 拿到：{marker}\n"
        "- 交出：str\n"
        "- 要做的事：return 'ZHIYI_STUB'\n"
        "- 例子：stub_text() -> 'ZHIYI_STUB'\n"
    )
    parsed = kp_design.parse_design_md(md, strict=True)
    assert parsed["errors"] == []
    assert len(parsed["functions"]) == 1
    assert parsed["functions"][0]["params"] == ""


def test_architect_prompt_shares_single_source_zero_arg_rule():
    prompt_note = arch_direct._load_architect_skill_excerpt("python")
    assert kp_design.DESIGN_ZERO_ARG_RULE in prompt_note
