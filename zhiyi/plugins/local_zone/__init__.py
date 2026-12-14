"""Optional 8K deterministic compute-gate plugin (local_zone)."""

from zhiyi.plugins.local_zone.client import (
    apply_template,
    complete_guarded,
    health_check,
    reset_slot,
    tokenize,
)
from zhiyi.plugins.local_zone.gate_core import (
    COMPUTE_INVARIANTS,
    evaluate_post_flight,
    evaluate_pre_flight,
    validate_station_config,
)

__all__ = [
    "COMPUTE_INVARIANTS",
    "apply_template",
    "complete_guarded",
    "evaluate_post_flight",
    "evaluate_pre_flight",
    "health_check",
    "reset_slot",
    "tokenize",
    "validate_station_config",
]
