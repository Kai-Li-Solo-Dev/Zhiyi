"""Read-only HTML status board generator for .zhiyi/events.jsonl (Layer 2 — System Glue)."""

import html
import json
from pathlib import Path
from typing import Any

from zhiyi.core import cli_registry_core
from zhiyi.runner import cost_log

_BOARD_CSS = (
    "body{font-family:system-ui,-apple-system,sans-serif;margin:2rem;background:#f8fafc;color:#0f172a;}"
    "h1{margin:0 0 1rem;font-size:1.5rem;}"
    ".stats{display:flex;gap:1rem;flex-wrap:wrap;margin-bottom:1.5rem;}"
    ".card{background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:.75rem 1rem;min-width:140px;}"
    ".label{font-size:.75rem;color:#64748b;text-transform:uppercase;letter-spacing:.04em;}"
    ".value{font-size:1.25rem;font-weight:600;margin-top:.25rem;}"
    "table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e2e8f0;border-radius:8px;}"
    "th,td{text-align:left;padding:.6rem .75rem;border-bottom:1px solid #e2e8f0;vertical-align:top;}"
    "th{background:#f1f5f9;font-size:.8rem;text-transform:uppercase;color:#475569;}"
    "pre{margin:0;white-space:pre-wrap;word-break:break-word;font-size:.82rem;}"
    ".empty{padding:1.5rem;background:#fff;border:1px solid #e2e8f0;border-radius:8px;color:#64748b;}"
)


def _escape(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _format_payload(event: dict[str, Any]) -> str:
    if "payload" in event:
        raw = event["payload"]
    else:
        raw = {k: v for k, v in event.items() if k not in {"timestamp", "unit", "event_type"}}
    text = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False, sort_keys=True)
    return _escape(text)


def _render_stats_html(events: list[dict[str, Any]]) -> str:
    units = {str(ev.get("unit", "")) for ev in events if ev.get("unit")}
    types = {str(ev.get("event_type", "")) for ev in events if ev.get("event_type")}
    cards = [
        ("Total Events", len(events)),
        ("Units", len(units)),
        ("Event Types", len(types)),
    ]
    parts = [
        f'<div class="card"><div class="label">{_escape(label)}</div>'
        f'<div class="value">{_escape(val)}</div></div>'
        for label, val in cards
    ]
    return f'<div class="stats">{"".join(parts)}</div>'


def _render_rows_html(events: list[dict[str, Any]]) -> str:
    if not events:
        return '<div class="empty">No events recorded in .zhiyi/events.jsonl.</div>'
    rows: list[str] = []
    for idx, event in enumerate(reversed(events), start=1):
        ts = _escape(event.get("timestamp", ""))
        unit = _escape(event.get("unit", "-"))
        ev_type = _escape(event.get("event_type", "unknown"))
        details = _format_payload(event)
        rows.append(
            f"<tr><td>{idx}</td><td>{ts}</td><td>{unit}</td>"
            f"<td>{ev_type}</td><td><pre>{details}</pre></td></tr>"
        )
    header = "<tr><th>#</th><th>Timestamp</th><th>Unit</th><th>Event Type</th><th>Details</th></tr>"
    return f"<table><thead>{header}</thead><tbody>{''.join(rows)}</tbody></table>"


def render_board_html(
    events: list[dict[str, Any]],
    title: str = "Zhiyi vNext Status Board",
) -> str:
    """Render a pure, read-only, HTML-escaped standalone status board."""
    safe_title = _escape(title)
    stats_html = _render_stats_html(events)
    body_html = _render_rows_html(events)
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        f"<title>{safe_title}</title>\n"
        f"<style>{_BOARD_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        f"<h1>{safe_title}</h1>\n"
        f"{stats_html}\n"
        f"{body_html}\n"
        "</body>\n"
        "</html>\n"
    )


def generate_board_file(
    repo_root: str,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Read .zhiyi/events.jsonl and write a standalone HTML status board."""
    root = Path(repo_root)
    events_path = root / ".zhiyi" / "events.jsonl"
    target = Path(output_path) if output_path else root / ".zhiyi" / "board.html"
    try:
        events = cost_log.read_jsonl_events(str(events_path))
        rendered = render_board_html(events)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered, encoding="utf-8")
    except (OSError, ValueError) as exc:
        return {
            "ok": False,
            "exit_code": cli_registry_core.EXIT_SYSTEM_ERROR,
            "command": "board",
            "summary": str(exc),
            "data": {"error": str(exc)},
        }
    return {
        "ok": True,
        "exit_code": cli_registry_core.EXIT_OK,
        "command": "board",
        "summary": f"Generated status board ({len(events)} events) at {target}",
        "data": {"output_path": str(target), "event_count": len(events)},
    }
