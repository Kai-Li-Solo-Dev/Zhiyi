"""Thin I/O model dispatch shell with Code Builder physical isolation (Layer 2 — System Glue)."""

import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
from typing import Any

from zhiyi.core import role_access_core
from zhiyi.core.fact_envelope_core import require_non_empty_str


class ModelDispatchError(RuntimeError):
    """Raised when a role dispatch violates boundary or isolation contracts."""


CLI_BACKEND_CAPABILITIES: dict[str, dict[str, Any]] = {
    "claude_cli": {
        "disable_tools": True,
        "non_interactive_single_turn": True,
        "default_argv": ["claude", "--print", "--tools", ""],
    },
    "codex_cli": {
        "disable_tools": False,
        "non_interactive_single_turn": True,
        "default_argv": ["codex", "exec"],
    },
    "gemini_cli": {
        "disable_tools": False,
        "non_interactive_single_turn": True,
        "default_argv": ["gemini", "-p"],
    },
    "ollama_cli": {
        "disable_tools": True,
        "non_interactive_single_turn": True,
        "default_argv": ["ollama", "run"],
    },
}

_DEFAULT_CLI_TIMEOUT_SEC: float = 120.0


def _extract_backend_spec(backend: Any) -> tuple[str, str]:
    if not isinstance(backend, dict):
        raise ModelDispatchError("backend must be a dict")
    raw_type = backend.get("type") if "type" in backend else backend.get("backend_type")
    raw_name = backend.get("name") if "name" in backend else backend.get("backend_name")
    try:
        clean_type = require_non_empty_str(raw_type, "backend.type").lower()
        clean_name = require_non_empty_str(raw_name, "backend.name")
    except ValueError as exc:
        raise ModelDispatchError(str(exc)) from exc
    return (clean_type, clean_name)


def validate_builder_backend(backend_type: str, backend_name: str) -> dict[str, Any]:
    try:
        clean_type = require_non_empty_str(backend_type, "backend_type").lower()
        clean_name = require_non_empty_str(backend_name, "backend_name")
    except ValueError as exc:
        raise ModelDispatchError(str(exc)) from exc
    if clean_type == "cli":
        caps = CLI_BACKEND_CAPABILITIES.get(clean_name)
        if caps is None:
            raise ModelDispatchError(f"unknown CLI backend for code_builder (fail-closed): {clean_name!r}")
        if caps.get("disable_tools") is not True or caps.get("non_interactive_single_turn") is not True:
            raise ModelDispatchError(
                f"CLI backend {clean_name!r} does not satisfy code_builder isolation "
                "(requires disable_tools=True and non_interactive_single_turn=True)"
            )
        return {"allowed": True, "backend_type": clean_type, "backend_name": clean_name, "capabilities": dict(caps)}
    if clean_type in {"api", "local_zone", "mock"}:
        return {
            "allowed": True,
            "backend_type": clean_type,
            "backend_name": clean_name,
            "capabilities": {"disable_tools": True, "non_interactive_single_turn": True},
        }
    raise ModelDispatchError(f"unsupported backend_type for code_builder (fail-closed): {clean_type!r}")


def _resolve_cli_argv(backend: dict[str, Any], backend_name: str, role: str = "") -> list[str]:
    custom_argv = backend.get("argv")
    if custom_argv is not None:
        if role == "code_builder":
            raise ModelDispatchError("custom argv override is forbidden for code_builder")
        if not isinstance(custom_argv, list) or not custom_argv or any(
            not isinstance(arg, str) or not arg for arg in custom_argv
        ):
            raise ModelDispatchError("backend.argv must be a non-empty list of non-empty strings")
        return list(custom_argv)
    caps = CLI_BACKEND_CAPABILITIES.get(backend_name)
    if caps is None or not caps.get("default_argv"):
        raise ModelDispatchError(f"no CLI argv configured for backend {backend_name!r}")
    return list(caps["default_argv"])


def _run_cli_subprocess(
    backend: dict[str, Any],
    backend_name: str,
    prompt: str,
    cwd: str | None,
    role: str = "",
) -> tuple[bool, str]:
    argv = _resolve_cli_argv(backend, backend_name, role=role)
    timeout = backend.get("timeout", _DEFAULT_CLI_TIMEOUT_SEC)
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
        raise ModelDispatchError("backend.timeout must be a positive number")
    if backend.get("sandbox_cli") is True:
        from zhiyi.sandbox.runner import SandboxError, exec_step
        try:
            res = exec_step(argv, cwd=cwd or os.getcwd(), timeout_s=float(timeout))
        except SandboxError as exc:
            raise ModelDispatchError(f"sandbox CLI failed for {backend_name!r}: {exc}") from exc
        return (bool(res["ok"]), res["stdout"] if res["ok"] else (res["stderr"] or res["stdout"]))
    try:
        proc = subprocess.run(
            argv, input=prompt, text=True, capture_output=True, cwd=cwd, timeout=timeout, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ModelDispatchError(f"CLI subprocess execution failed for {backend_name!r}: {exc}") from exc
    return (proc.returncode == 0, proc.stdout if proc.returncode == 0 else (proc.stderr or proc.stdout))


def _normalize_runner_result(
    raw: Any,
    role: str,
    backend_name: str,
    isolated_tmpdir: bool,
) -> dict[str, Any]:
    if isinstance(raw, str):
        return {"ok": True, "role": role, "backend": backend_name, "output": raw, "isolated_tmpdir": isolated_tmpdir}
    if isinstance(raw, dict):
        return {
            "ok": bool(raw.get("ok", True)),
            "role": role,
            "backend": backend_name,
            "output": str(raw.get("output", "")),
            "isolated_tmpdir": isolated_tmpdir,
        }
    raise ModelDispatchError(f"runner_fn returned unsupported result type: {type(raw).__name__}")


def _run_openai_api(backend: dict[str, Any], prompt: str) -> tuple[bool, str]:
    base_url = str(backend.get("base_url") or "").rstrip("/")
    model = str(backend.get("model") or "")
    api_key = str(backend.get("api_key") or "")
    if not api_key and backend.get("api_key_env"):
        api_key = os.environ.get(str(backend["api_key_env"]), "")
    if not base_url or not model or not api_key:
        raise ModelDispatchError("api backend requires base_url, model, and api_key (or api_key_env)")
    timeout = backend.get("timeout", _DEFAULT_CLI_TIMEOUT_SEC)
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
        raise ModelDispatchError("backend.timeout must be a positive number")
    url = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}]}).encode("utf-8")
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            parsed = json.loads(resp.read().decode("utf-8"))
        content = parsed["choices"][0]["message"]["content"] if isinstance(parsed, dict) else None
        if not isinstance(content, str):
            return (False, "api_error: response missing string message.content")
        return (True, content)
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, TypeError, ValueError, OSError) as exc:
        return (False, f"api_error: {exc}")


def _resolve_local_zone_thinking(backend: dict[str, Any]) -> tuple[int | None, bool]:
    from zhiyi.runner._config_mgr import resolve_effective_config
    res = resolve_effective_config(backend.get("cwd") or os.getcwd())
    if not res["ok"]:
        raise ValueError(res["error"] or "invalid config")
    lz_cfg = res["config"].get("plugins", {}).get("local_zone", {})
    budget = backend["reasoning_budget"] if "reasoning_budget" in backend else lz_cfg.get("reasoning_budget")
    strip = backend["strip_thinking"] if "strip_thinking" in backend else lz_cfg.get("strip_thinking", True)
    return (budget, strip)


def _run_local_zone(backend: dict[str, Any], prompt: str) -> tuple[bool, str]:
    from zhiyi.plugins.local_zone import client as lz_client
    base_url = str(backend.get("base_url") or "")
    station_cfg = backend.get("station_cfg")
    if not base_url or not isinstance(station_cfg, dict):
        raise ModelDispatchError("local_zone backend requires base_url and station_cfg dict")
    use_tpl = bool(backend.get("use_apply_template", True))
    messages = (
        backend["messages"] if "messages" in backend else [{"role": "user", "content": prompt}]
    ) if use_tpl else None
    try:
        reasoning_budget, strip_thinking = _resolve_local_zone_thinking(backend)
        res = lz_client.complete_guarded(
            base_url=base_url, station_cfg=station_cfg, prompt=prompt,
            actual_prefix_sha256=str(backend.get("prefix_sha256") or station_cfg.get("expected_prefix_sha256", "")),
            actual_model=str(backend.get("model") or station_cfg.get("expected_model", "")),
            slot_id=int(backend.get("slot_id", 0)),
            reset_before_call=bool(backend.get("reset_before_call", True)),
            grammar=backend.get("grammar"), timeout_s=float(backend.get("timeout", 60.0)),
            max_output_tokens=backend.get("max_output_tokens"), stop=backend.get("stop"),
            messages=messages, reasoning_budget=reasoning_budget, strip_thinking=strip_thinking,
        )
    except (ValueError, TypeError) as exc:
        raise ModelDispatchError(f"local_zone configuration error: {exc}") from exc
    return (bool(res["ok"]), str(res["content"] if res["ok"] else "; ".join(res["failure_reasons"])))


def _execute_transport(
    role: str,
    prompt: str,
    context_bundle: dict[str, Any],
    backend: dict[str, Any],
    backend_type: str,
    backend_name: str,
    cwd: str | None,
    isolated_tmpdir: bool,
    runner_fn: Any,
) -> dict[str, Any]:
    if runner_fn is not None:
        if not callable(runner_fn):
            raise ModelDispatchError("runner_fn must be callable")
        raw = runner_fn(
            prompt=prompt,
            context_bundle=context_bundle,
            backend=backend,
            cwd=cwd,
            tools_disabled=(role == "code_builder"),
        )
        return _normalize_runner_result(raw, role, backend_name, isolated_tmpdir)
    if backend_type == "cli":
        ok, output = _run_cli_subprocess(backend, backend_name, prompt, cwd, role=role)
        return {"ok": ok, "role": role, "backend": backend_name, "output": output, "isolated_tmpdir": isolated_tmpdir}
    if backend_type == "api":
        ok, output = _run_openai_api(backend, prompt)
        return {"ok": ok, "role": role, "backend": backend_name, "output": output, "isolated_tmpdir": isolated_tmpdir}
    if backend_type == "local_zone":
        ok, output = _run_local_zone(backend, prompt)
        return {"ok": ok, "role": role, "backend": backend_name, "output": output, "isolated_tmpdir": isolated_tmpdir}
    raise ModelDispatchError(f"backend_type {backend_type!r} requires runner_fn for dispatch")


def dispatch_role_call(
    role: str,
    prompt: str,
    context_bundle: dict[str, Any],
    backend: dict[str, Any],
    file_paths: list[str] | None = None,
    runner_fn: Any = None,
    mode: str | None = None,
) -> dict[str, Any]:
    try:
        clean_prompt = require_non_empty_str(prompt, "prompt")
        boundary = role_access_core.validate_dispatch_boundary(
            role, context_bundle, file_paths=file_paths, mode=mode
        )
    except ValueError as exc:
        raise ModelDispatchError(str(exc)) from exc
    if not boundary["allowed"]:
        reasons = ", ".join(boundary["violations"])
        raise ModelDispatchError(f"dispatch boundary rejected for role {role!r}: {reasons}")
    backend_type, backend_name = _extract_backend_spec(backend)
    if role == "code_builder":
        validate_builder_backend(backend_type, backend_name)
        with tempfile.TemporaryDirectory(prefix="zhiyi_builder_") as empty_tmpdir:
            return _execute_transport(
                role, clean_prompt, context_bundle, backend, backend_type, backend_name, empty_tmpdir, True, runner_fn
            )
    return _execute_transport(
        role, clean_prompt, context_bundle, backend, backend_type, backend_name, backend.get("cwd"), False, runner_fn
    )
