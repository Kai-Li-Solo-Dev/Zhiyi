#!/usr/bin/env python3
"""focus-log: thin zero-dependency local web shell over Zhiyi-verified core/timeline_core.py."""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from core import timeline_core as TC

DEFAULT_DATA = Path.home() / ".focus-log.json"
INDEX_HTML = Path(__file__).resolve().parent / "static" / "index.html"


def _load_db(path: Path) -> list[dict]:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    day = datetime.now().strftime("%Y-%m-%d")
    ivs = TC.start_interval([], f"{day}T09:00", ["deepwork", "zhiyi"], "Design gates")
    return TC.stop_interval(ivs, f"{day}T10:30")


def _save_db(path: Path, intervals: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(intervals, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_state(intervals: list[dict], day_str: str | None = None) -> dict:
    day = day_str or datetime.now().strftime("%Y-%m-%d")
    active = intervals[-1] if intervals and intervals[-1].get("end") is None else None
    return {
        "day": day,
        "active": active,
        "by_tag": TC.summarize_by_tag(intervals),
        "daily_log": TC.format_daily_log(intervals, day),
    }


def make_handler(data_path: Path):
    class Handler(BaseHTTPRequestHandler):
        def _json(self, code: int, payload: dict) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                raw = INDEX_HTML.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            elif path == "/api/state":
                self._json(200, build_state(_load_db(data_path)))
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"{}")
            ivs = _load_db(data_path)
            path = urlparse(self.path).path
            now_ts = datetime.now().strftime("%Y-%m-%dT%H:%M")
            try:
                if path == "/api/start":
                    ts = str(body.get("start_ts") or now_ts)
                    updated = TC.start_interval(ivs, ts, body.get("tags"), str(body.get("note") or ""))
                    _save_db(data_path, updated)
                    self._json(200, {"ok": True})
                elif path == "/api/stop":
                    ts = str(body.get("end_ts") or now_ts)
                    updated = TC.stop_interval(ivs, ts)
                    _save_db(data_path, updated)
                    self._json(200, {"ok": True})
                else:
                    self._json(404, {"error": "not found"})
            except ValueError as exc:
                self._json(400, {"error": str(exc)})

        def log_message(self, fmt: str, *args) -> None:
            return

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="focus-log local developer focus timer")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.data))
    print(f"focus-log running at http://{args.host}:{args.port} (data: {args.data})")
    server.serve_forever()


if __name__ == "__main__":
    main()
