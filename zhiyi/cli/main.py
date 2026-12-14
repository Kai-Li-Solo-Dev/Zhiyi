"""Thin CLI entry point delegating all parsing and formatting to cli_registry_core (Layer 2)."""

import importlib
import os
import sys
from typing import Any

from zhiyi.cli import _text_render, board
from zhiyi.core import cli_registry_core

_GLUE_COMMANDS: list[dict[str, Any]] = [
    {
        "name": "board",
        "description": "Generate read-only HTML status board from .zhiyi/events.jsonl.",
        "mcp_exposed": False,
        "flags": [
            {
                "name": "output",
                "type": "str",
                "default": None,
                "choices": None,
                "required": False,
                "description": "Optional output HTML file path.",
            },
        ],
        "positional": [],
    },
    {
        "name": "mcp",
        "description": "Run line-delimited JSON-RPC 2.0 MCP server over stdio.",
        "mcp_exposed": False,
        "flags": [],
        "positional": [],
    },
    {
        "name": "config",
        "description": "Show effective configuration or update zhiyi.toml safely.",
        "mcp_exposed": False,
        "flags": [],
        "positional": [
            {
                "name": "action",
                "required": True,
                "choices": ["show", "set"],
                "description": "Configuration action (show or set).",
            },
            {
                "name": "key",
                "required": False,
                "choices": None,
                "description": "Dotted configuration key for set.",
            },
            {
                "name": "value",
                "required": False,
                "choices": None,
                "description": "Value to assign for set.",
            },
        ],
    },
]

_HELP_GROUPS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("Workspace", (("setup", "tool"), ("init", "tool"), ("config", "tool"), ("doctor", "tool"))),
    (
        "Pipeline",
        (
            ("check-prep", "gate"),
            ("design", "gate"),
            ("audit", "gate"),
            ("build", "gate"),
            ("verify", "gate"),
            ("decide", "tool"),
        ),
    ),
    ("Observe & Bridge", (("status", "tool"), ("board", "tool"), ("mcp", "tool"))),
)


def get_cli_registry() -> dict[str, dict[str, Any]]:
    """Return the validated CLI registry extending builtin commands with glue commands."""
    builtin = list(cli_registry_core.get_builtin_registry().values())
    return cli_registry_core.validate_registry(builtin + _GLUE_COMMANDS)


def _format_help(registry: dict[str, dict[str, Any]], command: str | None = None) -> str:
    if command is not None:
        spec = registry[command]
        lines = [f"Usage: zhiyi {spec['name']} [--json]", f"  {spec['description']}"]
        for pos in spec["positional"]:
            req = "required" if pos["required"] else "optional"
            lines.append(f"  <{pos['name']}> ({req}): {pos['description']}")
        for flag in spec["flags"]:
            lines.append(f"  --{flag['name']} ({flag['type']}): {flag['description']}")
        return "\n".join(lines)
    lines = ["Usage: zhiyi <command> [options] [--json]"]
    seen: set[str] = set()
    for group_name, entries in _HELP_GROUPS:
        group_lines = [
            f"  {name:<12} [{kind}] {registry[name]['description']}"
            for name, kind in entries
            if name in registry
        ]
        if group_lines:
            lines.extend(["", f"{group_name}:", *group_lines])
            seen.update(name for name, _ in entries if name in registry)
    others = [name for name in sorted(registry) if name not in seen]
    if others:
        lines.extend(["", "Other:", *(f"  {n:<12} {registry[n]['description']}" for n in others)])
    return "\n".join(lines)


def _maybe_handle_help(argv: list[str], registry: dict[str, dict[str, Any]]) -> int | None:
    if not argv:
        return None
    first = argv[0]
    if first in {"--help", "-h"}:
        print(_format_help(registry))
        return cli_registry_core.EXIT_OK
    if first == "help":
        target = argv[1] if len(argv) > 1 else None
        if target is not None and target not in registry:
            err = cli_registry_core.format_command_output(
                "help", {"error": f"unknown command: {target}"}, mode="text",
                exit_code=cli_registry_core.EXIT_USAGE_ERROR,
            )
            print(err["content"])
            return cli_registry_core.EXIT_USAGE_ERROR
        print(_format_help(registry, target))
        return cli_registry_core.EXIT_OK
    if first in registry and any(tok in {"--help", "-h"} for tok in argv[1:]):
        print(_format_help(registry, first))
        return cli_registry_core.EXIT_OK
    return None


def _normalize_exit_code(result: dict[str, Any]) -> int:
    raw = result.get("exit_code")
    if type(raw) is int and raw in cli_registry_core.VALID_EXIT_CODES:
        return raw
    return cli_registry_core.EXIT_OK if result.get("ok") else cli_registry_core.EXIT_SYSTEM_ERROR


def _load_pipeline() -> Any:
    return importlib.import_module("zhiyi.runner.pipeline")


def _dispatch_ext(command: str, args: dict[str, Any], repo_root: str) -> dict[str, Any] | None:
    ext = importlib.import_module("zhiyi.runner._pipeline_ext")
    if command == "setup":
        return ext.run_setup(repo_root=repo_root, force=bool(args.get("force", False)))
    if command == "decide":
        return ext.run_decide(
            repo_root=repo_root, decision_id=args["decision-id"],
            action=args["action"], reason=args.get("reason"),
        )
    if command == "design":
        return ext.run_design(repo_root=repo_root, unit=args["unit"])
    if command == "audit":
        return ext.run_audit(repo_root=repo_root, unit=args.get("unit"), mode=args.get("mode") or "unit")
    if command == "build":
        return ext.run_build(repo_root=repo_root, unit=args["unit"], dry_run=bool(args.get("dry-run", False)))
    return None


def _dispatch_pipeline(command: str, args: dict[str, Any], repo_root: str) -> dict[str, Any]:
    pipeline = _load_pipeline()
    if command == "init":
        return pipeline.run_init(repo_root=repo_root, preset=args["preset"], force=args["force"])
    if command == "doctor":
        return pipeline.run_doctor(repo_root=repo_root, strict=bool(args.get("strict", False)))
    if command == "check-prep":
        unit = args.get("unit")
        if not unit:
            return {
                "ok": False, "exit_code": cli_registry_core.EXIT_USAGE_ERROR,
                "command": command, "summary": "missing required flag: --unit",
                "data": {"error": "missing required flag: --unit"},
            }
        return pipeline.run_check_prep(repo_root=repo_root, unit=unit)
    if command == "verify":
        only_list = args.get("only") or []
        only_val = ",".join(only_list) if only_list else None
        return pipeline.run_verify(repo_root=repo_root, preset=args.get("preset"), only=only_val)
    if command == "status":
        return pipeline.run_status(repo_root=repo_root, unit=args.get("unit"))
    ext_res = _dispatch_ext(command, args, repo_root)
    if ext_res is not None:
        return ext_res
    return {
        "ok": False, "exit_code": cli_registry_core.EXIT_SYSTEM_ERROR,
        "command": command, "summary": f"command '{command}' is not yet wired in pipeline",
        "data": {"error": f"command '{command}' is not yet wired in pipeline"},
    }


def dispatch_command(command: str, args: dict[str, Any], repo_root: str) -> dict[str, Any]:
    """Dispatch a validated CLI/MCP command to pipeline or glue handlers."""
    if command == "board":
        return board.generate_board_file(repo_root=repo_root, output_path=args.get("output"))
    if command == "config":
        cfg_mgr = importlib.import_module("zhiyi.runner._config_mgr")
        if args.get("action") == "show":
            return cfg_mgr.run_config_show(repo_root=repo_root)
        return cfg_mgr.run_config_set(repo_root=repo_root, key=args.get("key"), raw_value=args.get("value"))
    try:
        return _dispatch_pipeline(command, args, repo_root)
    except Exception as exc:
        return {
            "ok": False,
            "exit_code": cli_registry_core.EXIT_SYSTEM_ERROR,
            "command": command,
            "summary": str(exc),
            "data": {"error": str(exc)},
        }


def _emit_formatted(
    command: str, payload: dict[str, Any], json_mode: bool, exit_code: int
) -> int:
    if json_mode:
        formatted = cli_registry_core.format_command_output(
            command, payload, mode="json", exit_code=exit_code
        )
        print(formatted["content"])
        return formatted["exit_code"]
    print(_text_render.render_human_output(command, payload, exit_code))
    return exit_code


def main(argv: list[str] | None = None, cwd: str | None = None) -> int:
    """Parse CLI arguments, dispatch the command, emit formatted output, and return exit code."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    repo_root = os.getcwd() if cwd is None else cwd
    registry = get_cli_registry()
    help_code = _maybe_handle_help(raw_argv, registry)
    if help_code is not None:
        return help_code
    parsed = cli_registry_core.parse_argv(raw_argv, registry=registry)
    if not parsed["ok"]:
        cmd_label = parsed["command"] or "zhiyi"
        return _emit_formatted(
            cmd_label, {"error": parsed["error"]}, parsed["json_mode"], parsed["exit_code"]
        )
    command = parsed["command"]
    if command == "mcp":
        mcp_mod = importlib.import_module("zhiyi.cli.mcp")
        return mcp_mod.serve_stdio(cwd=repo_root)
    result = dispatch_command(command, parsed["args"], repo_root)
    exit_code = _normalize_exit_code(result)
    payload: dict[str, Any] = {
        "summary": result.get("summary", ""),
        "data": result.get("data", {}),
    }
    return _emit_formatted(command, payload, parsed["json_mode"], exit_code)


def cli_main() -> None:
    """Console script entry point."""
    sys.exit(main())
