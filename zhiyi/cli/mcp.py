"""Thin JSON-RPC 2.0 MCP server auto-exporting schemas from cli_registry_core (Layer 2)."""

import importlib
import json
import os
import sys
from typing import Any

from zhiyi.core import cli_registry_core

_PROTOCOL_VERSION = "2024-11-05"
_SERVER_INFO = {"name": "zhiyi-vnext", "version": "0.1.0-alpha"}


def list_mcp_tools() -> list[dict[str, Any]]:
    """Auto-export MCP tool schemas directly from the single CLI command registry."""
    return cli_registry_core.export_mcp_tools(cli_registry_core.get_builtin_registry())


def _rpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _arguments_to_argv(
    spec: dict[str, Any], arguments: dict[str, Any]
) -> tuple[list[str] | None, str | None]:
    argv: list[str] = [spec["name"]]
    flag_map = {flag["name"]: flag for flag in spec["flags"]}
    pos_names = [pos["name"] for pos in spec["positional"]]
    known = set(flag_map) | set(pos_names)
    for key in sorted(arguments):
        if key not in known:
            return (None, f"unknown argument: {key}")
    for name, flag in flag_map.items():
        if name not in arguments or arguments[name] is None:
            continue
        val = arguments[name]
        if flag["type"] == "bool":
            if type(val) is not bool:
                return (None, f"argument {name!r} must be a boolean")
            if val:
                argv.append(f"--{name}")
        elif flag["type"] == "list":
            if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                return (None, f"argument {name!r} must be a list of strings")
            argv.extend(f"--{name}={item}" for item in val)
        else:
            if not isinstance(val, str):
                return (None, f"argument {name!r} must be a string")
            argv.append(f"--{name}={val}")
    for pos_name in pos_names:
        if pos_name in arguments and arguments[pos_name] is not None:
            if not isinstance(arguments[pos_name], str):
                return (None, f"argument {pos_name!r} must be a string")
            argv.append(arguments[pos_name])
    return (argv, None)


def _format_mcp_tool_result(
    command: str, payload: dict[str, Any], exit_code: int
) -> dict[str, Any]:
    formatted = cli_registry_core.format_command_output(
        command, payload, mode="mcp", exit_code=exit_code
    )
    return {
        "content": formatted["content"],
        "isError": formatted["isError"],
        "structuredContent": formatted["structuredContent"],
    }


def _handle_tools_call(
    req_id: Any, params: dict[str, Any], repo_root: str
) -> dict[str, Any]:
    tool_name = params.get("name")
    arguments = params.get("arguments", {})
    if not isinstance(tool_name, str) or not tool_name:
        return _rpc_error(req_id, -32602, "missing tool name")
    if not isinstance(arguments, dict):
        return _rpc_error(req_id, -32602, "arguments must be an object")
    tool_map = {tool["name"]: tool["command"] for tool in list_mcp_tools()}
    command = tool_map.get(tool_name)
    if command is None:
        return _rpc_error(req_id, -32602, f"unknown tool: {tool_name}")
    registry = cli_registry_core.get_builtin_registry()
    argv, conv_err = _arguments_to_argv(registry[command], arguments)
    if conv_err is not None:
        res = _format_mcp_tool_result(command, {"error": conv_err}, cli_registry_core.EXIT_USAGE_ERROR)
        return _rpc_result(req_id, res)
    parsed = cli_registry_core.parse_argv(argv or [command], registry=registry)
    if not parsed["ok"]:
        res = _format_mcp_tool_result(command, {"error": parsed["error"]}, parsed["exit_code"])
        return _rpc_result(req_id, res)
    cli_main_mod = importlib.import_module("zhiyi.cli.main")
    result = cli_main_mod.dispatch_command(command, parsed["args"], repo_root)
    raw_code = result.get("exit_code")
    exit_code = (
        raw_code
        if type(raw_code) is int and raw_code in cli_registry_core.VALID_EXIT_CODES
        else (cli_registry_core.EXIT_OK if result.get("ok") else cli_registry_core.EXIT_SYSTEM_ERROR)
    )
    payload = {"summary": result.get("summary", ""), "data": result.get("data", {})}
    return _rpc_result(req_id, _format_mcp_tool_result(command, payload, exit_code))


def handle_mcp_request(
    request: dict[str, Any], cwd: str | None = None
) -> dict[str, Any]:
    """Handle a single JSON-RPC 2.0 MCP request."""
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
        return _rpc_error(None, -32600, "Invalid Request")
    req_id = request.get("id")
    method = request.get("method")
    if not isinstance(method, str) or not method:
        return _rpc_error(req_id, -32600, "Invalid Request: missing method")
    params = request.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return _rpc_error(req_id, -32602, "Invalid params: expected object")
    repo_root = os.getcwd() if cwd is None else cwd
    if method == "initialize":
        return _rpc_result(
            req_id,
            {"protocolVersion": _PROTOCOL_VERSION, "capabilities": {"tools": {}}, "serverInfo": _SERVER_INFO},
        )
    if method == "notifications/initialized":
        return _rpc_result(req_id, {})
    if method == "tools/list":
        return _rpc_result(req_id, {"tools": list_mcp_tools()})
    if method == "tools/call":
        return _handle_tools_call(req_id, params, repo_root)
    return _rpc_error(req_id, -32601, f"Method not found: {method}")


def serve_stdio(cwd: str | None = None) -> int:
    """Run a thin line-delimited JSON-RPC 2.0 loop over stdin/stdout."""
    for raw_line in sys.stdin:
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            req = json.loads(stripped)
        except json.JSONDecodeError as exc:
            resp = _rpc_error(None, -32700, f"Parse error: {exc.msg}")
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_mcp_request(req, cwd=cwd)
        if isinstance(req, dict) and "id" not in req and "error" not in resp:
            continue
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return cli_registry_core.EXIT_OK
