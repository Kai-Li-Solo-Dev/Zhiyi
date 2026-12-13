"""Adapter for group A (Zhiyi): examples/sub-ledger/core/ledger_core.py already exposes the spec API."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples" / "sub-ledger"))
from core.ledger_core import (  # noqa: E402,F401
    advance_next_due, monthly_cost_cents, summarize_ledger, upcoming_renewals, validate_subscription,
)
