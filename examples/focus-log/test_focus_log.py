from __future__ import annotations

import pytest

from core import timeline_core as TC


def test_single_open_interval_invariant_and_summary():
    ivs = TC.start_interval([], "2026-12-10T09:00", ["DeepWork", " zhiyi "], "Design gates")
    with pytest.raises(ValueError):
        TC.start_interval(ivs, "2026-12-10T09:30", ["other"], "")
    ivs = TC.stop_interval(ivs, "2026-12-10T10:30")
    ivs = TC.start_interval(ivs, "2026-12-10T11:00", ["deepwork"], "Audit")
    ivs = TC.stop_interval(ivs, "2026-12-10T12:00")
    assert TC.summarize_by_tag(ivs) == {"deepwork": 150, "zhiyi": 90}


def test_daily_markdown_log_formatting():
    ivs = TC.start_interval([], "2026-12-10T09:00", ["work"], "Review")
    ivs = TC.stop_interval(ivs, "2026-12-10T10:15")
    assert TC.format_daily_log(ivs, "2026-12-10") == "- 09:00-10:15 (75m) #work — Review"
    assert TC.format_daily_log(ivs, "2026-12-11") == ""


def test_fail_closed_invalid_timeline_operations():
    with pytest.raises(ValueError):
        TC.stop_interval([], "2026-12-10T10:00")
    with pytest.raises(ValueError):
        TC.interval_minutes({"start": "2026-12-10T10:00", "end": "2026-12-10T09:00"})
