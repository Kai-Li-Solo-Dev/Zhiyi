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
from importlib import metadata as _metadata
import shlex
import sys
from pathlib import Path

try:
    VERSION = _metadata.version("zhiyi")
except Exception:
    VERSION = "0.1.2"

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

from zhiyi.cli import server  # noqa: E402
from zhiyi.cli import commands_v2  # noqa: E402
from zhiyi import config as zhiyi_config  # noqa: E402

EN_HELP = {
    "setup": "Guided or 1-line setup (local AI or cloud-only + Overall Auditor `gate`)",
    "run": "Plan/run pipeline gears in order (KP1->KP4); stops fail-closed on BLOCK",
    "verify": "Run deterministic pre-PR checks (scope, check-repo, audit-product; `--dry-run` for plan)",
    "doctor": "Diagnose environment (Python, git, ruff, zhiyi.toml, model slots, guard hooks)",
    "lang": "List available languages or switch CLI & Board language (en / zh-TW)",
    "models": "Show which model each role uses, or switch with one preset (`use claude-cli`, `use openai --model ...`)",
    "rules": "Inspect, customize, or factory-reset project guard layers (strict/guarded/sandbox)",
    "skill": "List bundled agent skills & structure-map templates, or print one (`zhiyi skill structure-map`)",
    "scope": "Manage single-task change-boundary lock (set/check/show/clear) for existing codebases",
    "init-product": "Scaffold a new product repo (structure map, acceptance, AGENTS.md, guard hook)",
    "init-unit": "Scaffold a new unit folder ready to pass KP1 check-prep",
    "board": "Start local cross-platform Zhiyi Board web UI (--lan for phone/Tailscale)",
    "status": "Show concise repo/unit status summary with drift signals (`--json` for full 3-layer payload)",
    "check-prep": "KP1: Validate product structure map, unit spec, dependencies, and mode",
    "architect": "Run Architect slot to generate design.md and cases (supports `--only fn1,fn2` partial update)",
    "check-design": "KP2: Validate design.md, function cards, and test cases",
    "audit": "KP2b: Run cold cross-doc audit (supports --only fn1,fn2 incremental mode)",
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

ZH_V2_HELP = {
    "setup": "引導或一行完成環境與角色設定（本機 AI／純雲端＋Overall Auditor）",
    "run": "依序規劃／推動管線齒輪（KP1->KP4），遇擋下即 Fail-Closed 停止",
    "verify": "執行送 PR 前零 LLM 靜態總檢（scope / check-repo / audit-product；`--dry-run` 僅印計畫）",
}

CMD_LLM = {
    "setup": "zero-LLM", "status": "zero-LLM", "board": "zero-LLM", "cost": "zero-LLM",
    "run": "mixed", "init-product": "zero-LLM", "init-unit": "zero-LLM",
    "scope": "zero-LLM", "gate": "LLM", "verify": "mixed",
    "doctor": "zero-LLM", "models": "zero-LLM", "rules": "zero-LLM", "skill": "zero-LLM",
    "check-prep": "zero-LLM", "architect": "LLM", "check-design": "zero-LLM",
    "audit": "LLM", "build-unit": "LLM", "build": "zero-LLM",
}

GEAR_CMDS = ["check-prep", "architect", "check-design", "audit", "build-unit", "build"]

GROUPS = [
    ("Daily (Start & Status)", "日常（上手與現況）", ["setup", "status", "board", "cost"]),
    ("Pipeline", "核心管線", ["run", "init-product", "init-unit"]),
    ("Guardrails & Review", "護欄與送審", ["scope", "gate", "verify"]),
    ("Setup & Config", "設定與診斷", ["doctor", "models", "rules"]),
]

LOW_LEVEL = ["compare", "compare-save", "design", "precheck", "scaffold-prompts", "send", "try"]

OPTIONAL_ARG_CMDS = {"skill", "status", "board", "doctor", "models", "lang", "rules", "scope", "cost", "audit-product", "check-repo"}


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
    if tool["name"] == "audit":
        return "<folder> [--only fn1,fn2]" if lang == "en" else "<單元資料夾> [--only fn1,fn2]"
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


def _format_cmd_row(name: str, tmap: dict[str, dict], lang: str) -> str | None:
    tool = tmap.get(name)
    if not tool and name not in ZH_V2_HELP:
        return None
    zh_desc = tool["一句"] if tool else ZH_V2_HELP[name]
    desc = EN_HELP.get(name, zh_desc) if lang == "en" else zh_desc
    tag = CMD_LLM.get(name, "zero-LLM")
    return f"  {name:<14} [{tag:<8}]  {desc}"


def listing(show_all: bool = False, show_gears: bool = False) -> str:
    prog = _prog()
    lang = _lang()
    tmap = _tool_map()
    if lang == "en":
        lines = [
            f"{prog} {VERSION} — A disciplined, fail-closed AI engineering harness",
            f"Usage: {prog} <command> [args...]   (lang=en | `--json` for machine contract; exit 0=pass 1=block 2=usage/env 3=internal)",
        ]
    else:
        lines = [
            f"{prog} {VERSION} — 紀律化、關鍵點把關的 AI 工程產線",
            f"用法：{prog} <指令> [參數…]   （語系：zh-TW｜加 `--json` 輸出機器合約；exit 0/1/2/3）",
        ]

    shown: set[str] = set()
    active_groups = list(GROUPS)
    if show_gears or show_all:
        active_groups.append(("Single Gears (KP1 -> KP4)", "單獨齒輪（KP1 -> KP4）", GEAR_CMDS))
    for title_en, title_zh, names in active_groups:
        lines.append("")
        lines.append(f"{title_en}:" if lang == "en" else f"{title_zh}：")
        for name in names:
            row = _format_cmd_row(name, tmap, lang)
            if row:
                shown.add(name)
                lines.append(row)

    remaining = [t["name"] for t in server.TOOLS if t["name"] not in shown]
    if show_all and remaining:
        lines.append("")
        lines.append("Advanced / Legacy:" if lang == "en" else "進階與舊版指令：")
        for name in remaining:
            row = _format_cmd_row(name, tmap, lang)
            if row:
                lines.append(row)
    else:
        gears_str = ", ".join(GEAR_CMDS)
        lines.append("")
        if lang == "en":
            lines.append(f"Single gears (`{prog} --gears`): {gears_str}")
            lines.append(f"Run `{prog} --all` for all commands  |  `{prog} help <command>` for usage.")
        else:
            lines.append(f"單獨齒輪（`{prog} --gears`）：{gears_str}")
            lines.append(f"執行 `{prog} --all` 展開全部指令｜`{prog} help <指令>` 查看用法。")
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


def _pack_legacy_args(wanted: str, clean: list[str]) -> list[str]:
    if wanted == "scout" and len(clean) >= 2:
        return [clean[0], " ".join(clean[1:])]
    if wanted in ("architect", "audit"):
        return [clean[0], shlex.join(clean[1:])] if len(clean) >= 1 else []
    if wanted == "build" and len(clean) == 1:
        return [clean[0], ""]
    if wanted in OPTIONAL_ARG_CMDS:
        return [shlex.join(clean)]
    return clean


def _emit_gate_result(wanted: str, target: str, ok: bool, msg: str) -> None:
    owner = "" if ok else ("MAINTAINER" if wanted == "check-prep" else "ARCHITECT")
    text, code = commands_v2.render_gate_json(wanted, target, ok, msg, owner=owner)
    print(text)
    sys.exit(code)


def _invoke_tool(wanted: str, tool: dict, given: list[str], lang: str) -> None:
    if wanted == "status" and "--json" not in given:
        rest = [g for g in given if g != "--summary"]
        text, code = commands_v2.run_status_summary(rest[0] if rest else "", False)
        print(text)
        sys.exit(code)
    as_json = wanted in commands_v2.GATE_COMMANDS and "--json" in given
    clean = [g for g in given if g not in ("--json", "--summary")] if (as_json or wanted == "status") else given
    clean = _pack_legacy_args(wanted, clean)
    if len(clean) != len(tool["參數"]):
        print(_arg_count_error(tool, len(clean), lang), file=sys.stderr)
        sys.exit(2)
    arguments = dict(zip(tool["參數"], clean))
    try:
        out = tool["function"](arguments)
        if as_json:
            _emit_gate_result(wanted, clean[0] if clean else "", True, out or "")
        if out:
            print(out)
    except ValueError as e:
        if as_json:
            _emit_gate_result(wanted, clean[0] if clean else "", False, str(e))
        sys.exit(str(e))
    except Exception as e:
        print(f"[ERROR] {wanted}: {e}", file=sys.stderr)
        sys.exit(3)


def main() -> None:
    args = sys.argv[1:]
    lang = _lang()
    tmap = _tool_map()

    if not args or args[0] in ("-h", "--help", "--all", "--gears"):
        print(listing(show_all="--all" in args, show_gears="--gears" in args))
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
            print(_unknown_cmd_error(args[1], tmap, lang), file=sys.stderr)
            sys.exit(2)
        print(_format_cmd_help(target, lang))
        return

    v2 = commands_v2.dispatch_v2(args)
    if v2 is not None:
        print(v2[0])
        sys.exit(v2[1])

    wanted = args[0]
    tool = tmap.get(wanted)
    if not tool:
        print(_unknown_cmd_error(wanted, tmap, lang), file=sys.stderr)
        sys.exit(2)

    given = args[1:]
    if given and given[0] in ("-h", "--help"):
        print(_format_cmd_help(tool, lang))
        return
    _invoke_tool(wanted, tool, given, lang)


if __name__ == "__main__":
    main()
