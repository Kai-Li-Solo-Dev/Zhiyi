"""cost_log.py: Verifiable per-unit token & cost ledger (`usage.jsonl`) and `zhiyi cost` aggregator."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

USAGE_FILE = "usage.jsonl"


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Estimate USD cost for known API models; returns 0.0 for local/command/unknown models."""
    low = str(model or "").lower()
    if "deepseek" in low:
        return round((prompt_tokens * 0.27 + completion_tokens * 1.10) / 1_000_000, 6)
    return 0.0


def record_usage(
    folder: Path | str,
    role: str,
    model: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    cost_usd: float | None = None,
    elapsed_s: float = 0.0,
    detail: str = "",
) -> dict[str, Any]:
    """Append one factual usage record to `<folder>/usage.jsonl`."""
    p = Path(folder).expanduser().resolve()
    p.mkdir(parents=True, exist_ok=True)
    in_tok = int(prompt_tokens or 0)
    out_tok = int(completion_tokens or 0)
    usd = round(float(cost_usd), 6) if cost_usd is not None else estimate_cost_usd(model, in_tok, out_tok)
    row: dict[str, Any] = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "role": str(role),
        "model": str(model),
        "prompt_tokens": in_tok,
        "completion_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "cost_usd": usd,
        "elapsed_s": round(float(elapsed_s or 0.0), 2),
    }
    if detail:
        row["detail"] = str(detail)
    with (p / USAGE_FILE).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def summarize_cost(target: Path | str) -> dict[str, Any]:
    """Aggregate all `usage.jsonl` records under a unit or product folder."""
    root = Path(target).expanduser().resolve()
    if not root.exists():
        raise ValueError(f"Path not found: {root}")
    files = [root / USAGE_FILE] if (root / USAGE_FILE).is_file() else sorted(root.rglob(USAGE_FILE))
    by_role: dict[str, dict[str, Any]] = {}
    totals = {
        "calls": 0,
        "command_calls": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "cost_usd": 0.0,
        "elapsed_s": 0.0,
    }
    for uf in files:
        for line in uf.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s:
                continue
            try:
                rec = json.loads(s)
            except Exception:
                continue
            role = str(rec.get("role") or "unknown")
            bucket = by_role.setdefault(
                role,
                {
                    "calls": 0,
                    "command_calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "cost_usd": 0.0,
                    "elapsed_s": 0.0,
                },
            )
            in_t = int(rec.get("prompt_tokens") or 0)
            out_t = int(rec.get("completion_tokens") or 0)
            tot_t = int(rec.get("total_tokens") or (in_t + out_t))
            usd = float(rec.get("cost_usd") or 0.0)
            sec = float(rec.get("elapsed_s") or 0.0)
            is_cmd = str(rec.get("model") or "").startswith("command:")
            for b in (bucket, totals):
                b["calls"] += 1
                if is_cmd:
                    b["command_calls"] += 1
                b["prompt_tokens"] += in_t
                b["completion_tokens"] += out_t
                b["total_tokens"] += tot_t
                b["cost_usd"] = round(b["cost_usd"] + usd, 6)
                b["elapsed_s"] = round(b["elapsed_s"] + sec, 2)
    return {"path": str(root), "files": len(files), "by_role": by_role, "total": totals}


def format_cost_report(summary: dict[str, Any]) -> str:
    """Format a human-readable factual cost summary from `summarize_cost()`."""
    tot = summary["total"]
    if tot["calls"] == 0:
        return f"No usage.jsonl records found under {summary['path']}"
    lines = [
        f"Zhiyi Pipeline Cost Summary ({summary['path']} | {summary['files']} usage.jsonl file(s))",
        "Role       | Calls |  Prompt Tok |  Output Tok |   Total Tok |  Elapsed |  Est. USD",
        "-----------+-------+-------------+-------------+-------------+----------+----------",
    ]
    for role in sorted(summary["by_role"]):
        b = summary["by_role"][role]
        cmd_only = b.get("command_calls", 0) == b["calls"] and b["total_tokens"] == 0
        if cmd_only:
            lines.append(
                f"{role:<10} | {b['calls']:>5} | {'n/a':>11} | {'n/a':>11} | "
                f"{'n/a':>11} | {b['elapsed_s']:>7.1f}s | {'sub (n/a)':>9}"
            )
        else:
            lines.append(
                f"{role:<10} | {b['calls']:>5} | {b['prompt_tokens']:>11,} | {b['completion_tokens']:>11,} | "
                f"{b['total_tokens']:>11,} | {b['elapsed_s']:>7.1f}s | ${b['cost_usd']:>8.4f}"
            )
    lines.append("-----------+-------+-------------+-------------+-------------+----------+----------")
    tot_cmd_only = tot.get("command_calls", 0) == tot["calls"] and tot["total_tokens"] == 0
    if tot_cmd_only:
        lines.append(
            f"{'TOTAL':<10} | {tot['calls']:>5} | {'n/a':>11} | {'n/a':>11} | "
            f"{'n/a':>11} | {tot['elapsed_s']:>7.1f}s | {'sub (n/a)':>9}"
        )
    else:
        lines.append(
            f"{'TOTAL':<10} | {tot['calls']:>5} | {tot['prompt_tokens']:>11,} | {tot['completion_tokens']:>11,} | "
            f"{tot['total_tokens']:>11,} | {tot['elapsed_s']:>7.1f}s | ${tot['cost_usd']:>8.4f}"
        )
    if tot.get("command_calls", 0) > 0:
        lines.append(
            f"Note: {tot['command_calls']} call(s) ran via Subscription CLI (`mode = \"command\"`); "
            "CLI tokens/billing are metered under your CLI subscription and not reported in HTTP usage."
        )
    return "\n".join(lines)
