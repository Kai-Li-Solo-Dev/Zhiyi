"""zhiyi CLI (entry point `zhiyi = zhiyi.cli.main:main`): Clean, grouped, bilingual command-line entrypoint.

Supports:
  zhiyi                         Show grouped command overview (hides low-level tools by default)
  zhiyi --all                   Show all commands including low-level pipeline primitives
  zhiyi --version / -V          Show CLI version
  zhiyi help <cmd>              Show concise usage for a single command
  zhiyi <cmd> -h / --help       Show concise usage for a single command
  zhiyi <cmd> [args...]         Run command (100% compatible with MCP server.TOOLS)
"""
from __future__ import annotations

import difflib
import shlex
import sys
from pathlib import Path

VERSION = "0.1.0"

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

from zhiyi.cli import server  # noqa: E402
from zhiyi import config as zhiyi_config  # noqa: E402

EN_HELP = {
    "doctor": "Diagnose environment (Python, git, ruff, zhiyi.toml, model slots, guard hooks)",
    "lang": "List available languages or switch CLI & Board language (en / zh-TW)",
    "models": "Show which model each role uses, or switch with one preset (`use claude-cli`, `use openai --model ...`)",
    "rules": "Inspect, customize, or factory-reset project guard layers (strict/guarded/sandbox)",
    "scope": "Manage single-task change-boundary lock (set/check/show/clear) for existing codebases",
    "init-product": "Scaffold a new product repo (structure map, acceptance, AGENTS.md, guard hook)",
    "init-unit": "Scaffold a new unit folder ready to pass KP1 check-prep",
    "board": "Start local cross-platform Zhiyi Board web UI (--lan for phone/Tailscale)",
    "status": "Emit 3-layer multi-product status JSON (Products -> Units -> Stages)",
    "check-prep": "KP1: Validate product structure map, unit spec, dependencies, and mode",
    "architect": "Run Architect slot to generate design.md and cases (supports `--only fn1,fn2` partial update)",
    "check-design": "KP2: Validate design.md, function cards, and test cases",
    "audit": "KP2b: Run cold cross-doc audit (local 12B CPT or cloud Auditor slot)",
    "audit-product": "Product-level zero-LLM audit: cross-unit contracts, classification flow, and E2E coverage",
    "build-unit": "KP3: Build all unit functions via Code Builder and verify all cases",
    "build": "KP4: Assemble and verify a unit into its final product module",
    "scout": "Scout slot: Scan codebase for a question and return concise pointers",
    "compress": "Scout slot: Produce <=3KB handoff card from AST & cross-file hotspots",
    "gate": "Gatekeeper: Filter failure logs (log), audit structure_map.md (map), or audit git diff (diff)",
    "product-status": "Show product Git guard status and pending working-tree changes",
    "product-review": "Record real-run & structural verification for the staged product version",
    "check-repo": "Run zero-LLM repo checks (complexity_ratchet, zhiyienv, zhiyilink) before PR or review",
    "py": "Show summary report for a unit folder (all functions & latest runs)",
    "cost": "Summarize verifiable token usage and estimated USD cost from usage.jsonl",
    "report": "Show factual report for a single code-builder run",
    "compare": "Compare cyclomatic complexity, nesting, and line count of two code files",
    "compare-save": "Optional: Record complexity comparison before coding",
    "design": "Check design.md function list against recorded lock",
    "precheck": "KP3 precheck: Verify empty-shell/interface readiness before building",
    "scaffold-prompts": "Generate per-function prompt & case scaffolds from design.md",
    "send": "Send a single function card to Code Builder and run tests",
    "try": "Dry-run a single function against its test cases in sandbox",
}

GROUPS = [
    ("Setup & Overview", "初始化與檢視", ["doctor", "models", "lang", "rules", "scope", "init-product", "init-unit", "board", "status"]),
    ("Core Pipeline (KP1 -> KP4)", "核心開發管線（KP1 -> KP4）", ["check-prep", "architect", "check-design", "audit", "build-unit", "build", "audit-product"]),
    ("Scout, Gate & Reports", "探路、門禁與報告", ["scout", "compress", "gate", "check-repo", "product-status", "product-review", "py", "cost", "report"]),
]

LOW_LEVEL = ["compare", "compare-save", "design", "precheck", "scaffold-prompts", "send", "try"]

OPTIONAL_ARG_CMDS = {"status", "board", "doctor", "models", "lang", "rules", "scope", "cost", "audit-product", "check-repo"}


def _prog() -> str:
    return Path(sys.argv[0]).name or "zhiyi"


def _lang() -> str:
    try:
        return zhiyi_config.get_lang()
    except Exception:
        return "en"


def _tool_map() -> dict[str, dict]:
    return {t["name"]: t for t in server.TOOLS}


def _arg_usage(tool: dict, lang: str) -> str:
    if tool["name"] == "architect":
        return "<folder> [--only fn1,fn2] [notes...]" if lang == "en" else "<單元資料夾> [--only fn1,fn2] [說明...]"
    if tool["name"] == "build":
        return "<folder> [start_line]" if lang == "en" else "<單元資料夾> [啟動行]"
    if tool["name"] == "scope":
        return (
            "<set|check|show|clear> [--allow p1,p2] [--forbid p3] [--repo path] [--json]"
            if lang == "en"
            else "<set|check|show|clear> [--allow p1,p2] [--forbid p3] [--repo 路徑] [--json]"
        )
    parts = []
    optional = tool["name"] in OPTIONAL_ARG_CMDS
    for name in tool["參數"]:
        if lang == "en":
            label = name
        else:
            label = tool["inputSchema"]["properties"][name]["description"].split("：")[0]
        parts.append(f"[{label}]" if optional else f"<{label}>")
    return " ".join(parts)


def _format_cmd_help(tool: dict, lang: str) -> str:
    prog = _prog()
    usage = _arg_usage(tool, lang)
    desc = EN_HELP.get(tool["name"], tool["一句"]) if lang == "en" else tool["一句"]
    if lang == "en":
        return f"Usage: {prog} {tool['name']}" + (f" {usage}" if usage else "") + f"\n\n{desc}"
    return f"用法：{prog} {tool['name']}" + (f" {usage}" if usage else "") + f"\n\n{desc}"


def listing(show_all: bool = False) -> str:
    prog = _prog()
    lang = _lang()
    tmap = _tool_map()
    if lang == "en":
        lines = [
            f"{prog} {VERSION} — A disciplined, fail-closed AI engineering harness",
            f"Usage: {prog} <command> [args...]   (lang=en | switch: `{prog} lang zh-TW`)",
        ]
    else:
        lines = [
            f"{prog} {VERSION} — 紀律化、關鍵點把關的 AI 工程產線",
            f"用法：{prog} <指令> [參數…]   （語系：zh-TW｜切換：`{prog} lang en`）",
        ]

    shown = set()
    for title_en, title_zh, names in GROUPS:
        lines.append("")
        lines.append(f"{title_en}:" if lang == "en" else f"{title_zh}：")
        for name in names:
            tool = tmap.get(name)
            if not tool:
                continue
            shown.add(name)
            desc = EN_HELP.get(name, tool["一句"]) if lang == "en" else tool["一句"]
            lines.append(f"  {name:<16} {desc}")

    remaining = [t["name"] for t in server.TOOLS if t["name"] not in shown]
    if remaining:
        lines.append("")
        if show_all:
            lines.append("Advanced / Low-level:" if lang == "en" else "進階底層指令：")
            for name in remaining:
                tool = tmap[name]
                desc = EN_HELP.get(name, tool["一句"]) if lang == "en" else tool["一句"]
                lines.append(f"  {name:<16} {desc}")
        else:
            joined = ", ".join(remaining)
            if lang == "en":
                lines.append(f"Run `{prog} --all` to list {len(remaining)} low-level commands ({joined}).")
                lines.append(f"Run `{prog} help <command>` for command usage.")
            else:
                lines.append(f"執行 `{prog} --all` 展開 {len(remaining)} 個進階底層指令（{joined}）。")
                lines.append(f"執行 `{prog} help <指令>` 查看單一指令用法。")
    return "\n".join(lines)


def _unknown_cmd_error(wanted: str, tmap: dict[str, dict], lang: str) -> str:
    prog = _prog()
    close = difflib.get_close_matches(wanted, list(tmap.keys()), n=3, cutoff=0.5)
    if lang == "en":
        msg = f"error: unknown command '{wanted}'."
        if close:
            msg += f" Did you mean: {', '.join(close)}?"
        msg += f"\nRun `{prog} --help` to see available commands."
        return msg
    msg = f"錯誤：找不到指令「{wanted}」。"
    if close:
        msg += f" 你是不是想打：{', '.join(close)}？"
    msg += f"\n執行 `{prog} --help` 查看可用指令。"
    return msg


def _arg_count_error(tool: dict, got: int, lang: str) -> str:
    prog = _prog()
    want = len(tool["參數"])
    usage = _arg_usage(tool, lang)
    if lang == "en":
        return (
            f"error: `{prog} {tool['name']}` expects {want} argument(s), got {got}.\n"
            f"Usage: {prog} {tool['name']} {usage}".rstrip()
        )
    return (
        f"錯誤：`{prog} {tool['name']}` 需要 {want} 個參數，實際收到 {got} 個。\n"
        f"用法：{prog} {tool['name']} {usage}".rstrip()
    )


def main() -> None:
    args = sys.argv[1:]
    lang = _lang()
    tmap = _tool_map()

    if not args or args[0] in ("-h", "--help"):
        print(listing(show_all="--all" in args))
        return
    if args[0] == "--all":
        print(listing(show_all=True))
        return
    if args[0] in ("-V", "--version"):
        print(f"{_prog()} {VERSION}")
        return
    if args[0] == "help":
        if len(args) == 1:
            print(listing(show_all=False))
            return
        target = tmap.get(args[1])
        if not target:
            sys.exit(_unknown_cmd_error(args[1], tmap, lang))
        print(_format_cmd_help(target, lang))
        return

    wanted = args[0]
    tool = tmap.get(wanted)
    if not tool:
        sys.exit(_unknown_cmd_error(wanted, tmap, lang))

    given = args[1:]
    if given and given[0] in ("-h", "--help"):
        print(_format_cmd_help(tool, lang))
        return

    if wanted == "scout" and len(given) >= 2:
        given = [given[0], " ".join(given[1:])]
    elif wanted == "architect":
        given = [given[0], shlex.join(given[1:])] if len(given) >= 1 else []   # quoted, so notes like "it's" survive
    elif wanted == "build" and len(given) == 1:
        given = [given[0], ""]
    elif wanted in OPTIONAL_ARG_CMDS:
        given = [shlex.join(given)]

    if len(given) != len(tool["參數"]):
        sys.exit(_arg_count_error(tool, len(given), lang))

    arguments = dict(zip(tool["參數"], given))
    try:
        out = tool["function"](arguments)
        if out:
            print(out)
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
