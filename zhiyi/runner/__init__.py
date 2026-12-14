"""System Glue Layer 2 — Runner package exports."""

from zhiyi.runner.cost_log import (
    append_drift_event,
    append_usage_event,
    read_jsonl_events,
)
from zhiyi.runner.model_client import (
    CLI_BACKEND_CAPABILITIES,
    ModelDispatchError,
    dispatch_role_call,
    validate_builder_backend,
)
from zhiyi.runner.pipeline import (
    FACTORY_TOML_TEMPLATE,
    run_check_prep,
    run_doctor,
    run_init,
    run_status,
    run_verify,
    verify_and_record_auditor_report,
)

__all__ = [
    "CLI_BACKEND_CAPABILITIES",
    "FACTORY_TOML_TEMPLATE",
    "ModelDispatchError",
    "append_drift_event",
    "append_usage_event",
    "dispatch_role_call",
    "read_jsonl_events",
    "run_check_prep",
    "run_doctor",
    "run_init",
    "run_status",
    "run_verify",
    "validate_builder_backend",
    "verify_and_record_auditor_report",
]
