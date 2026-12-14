"""Low-level HTTP JSON transport helpers for local_zone llama-server client."""

import json
import socket
import urllib.error
import urllib.request
from typing import Any


def _join_url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"


def _request_json(
    url: str,
    method: str,
    payload: dict[str, Any] | None,
    timeout_s: float,
) -> tuple[dict[str, Any] | None, bool, str]:
    """Perform an HTTP JSON request; returns (data, timed_out, error_msg)."""
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except (TimeoutError, socket.timeout):
        return (None, True, "request_timed_out")
    except urllib.error.HTTPError as exc:
        return (None, False, f"HTTP {exc.code} {exc.reason}".strip())
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return (None, True, "request_timed_out")
        return (None, False, f"network_error: {exc.reason}")
    except OSError as exc:
        return (None, False, f"network_error: {exc}")
    if not raw.strip():
        return ({}, False, "")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return (None, False, "invalid_json_response")
    if not isinstance(parsed, dict):
        return (None, False, "invalid_json_response")
    return (parsed, False, "")
