"""Public CLI, MCP, and status board entry points for Zhiyi vNext (Layer 2 — System Glue)."""

from zhiyi.cli.board import render_board_html
from zhiyi.cli.main import cli_main, main
from zhiyi.cli.mcp import handle_mcp_request, list_mcp_tools

__all__ = [
    "main",
    "cli_main",
    "list_mcp_tools",
    "handle_mcp_request",
    "render_board_html",
]
