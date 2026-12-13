"""Cross-platform sandbox used to run generated code (Linux bwrap, macOS Seatbelt): fail-closed, no network, no home directory."""
from zhiyi.sandbox.backend import SandboxStatus, SandboxUnavailableError, exec_sandboxed, exec_step, is_available, probe

__all__ = [
    "SandboxStatus",
    "SandboxUnavailableError",
    "exec_sandboxed",
    "exec_step",
    "is_available",
    "probe",
]
