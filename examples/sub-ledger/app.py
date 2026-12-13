#!/usr/bin/env python3
"""sub-ledger: thin zero-dependency local web shell over Zhiyi-verified core/ledger_core.py."""
from __future__ import annotations

import argparse
import json
import re
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from core import ledger_core as LC

DEFAULT_DATA = Path.home() / ".sub-ledger.json"
INDEX_HTML = Path(__file__).resolve().parent / "static" / "index.html"


def _load_db(path: Path) -> list[dict]:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    today = date.today()
    return [
        LC.validate_subscription({
            "id": "vps-box",
            "name": "VPS Box",
            "amount_cents": 1200,
            "cycle": "monthly",
            "next_due": (today + timedelta(days=5)).isoformat(),
            "category": "infra",
            "active": True,
        }),
        LC.validate_subscription({
            "id": "domain-dev",
            "name": "Personal Domain",
            "amount_cents": 1440,
            "cycle": "yearly",
            "next_due": (today + timedelta(days=18)).isoformat(),
            "category": "infra",
            "active": True,
        }),
    ]


def _save_db(path: Path, subs: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(subs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_state(subs: list[dict], today_str: str | None = None) -> dict:
    as_of = today_str or date.today().isoformat()
    norm = [LC.validate_subscription(s) for s in subs]
    return {
        "as_of": as_of,
        "subs": norm,
        "upcoming": LC.upcoming_renewals(norm, as_of, 30),
        "summary": LC.summarize_ledger(norm),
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
            subs = _load_db(data_path)
            path = urlparse(self.path).path
            try:
                if path == "/api/subs":
                    name = str(body.get("name", "")).strip()
                    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "sub"
                    item = LC.validate_subscription({
                        "id": slug,
                        "name": name,
                        "amount_cents": int(body["amount_cents"]),
                        "cycle": str(body["cycle"]),
                        "next_due": str(body["next_due"]),
                        "category": str(body.get("category", "general")),
                        "active": True,
                    })
                    subs = [s for s in subs if s["id"] != item["id"]] + [item]
                    _save_db(data_path, subs)
                    self._json(200, {"ok": True, "sub": item})
                elif path == "/api/rollover":
                    sid = str(body.get("id", ""))
                    tomorrow = (date.today() + timedelta(days=1)).isoformat()
                    updated = []
                    for s in subs:
                        if s["id"] == sid:
                            anchor = max(tomorrow, (date.fromisoformat(s["next_due"]) + timedelta(days=1)).isoformat())
                            s = {**s, "next_due": LC.advance_next_due(s["next_due"], s["cycle"], anchor)}
                        updated.append(s)
                    _save_db(data_path, updated)
                    self._json(200, {"ok": True})
                elif path == "/api/toggle":
                    sid = str(body.get("id", ""))
                    updated = [{**s, "active": not s["active"]} if s["id"] == sid else s for s in subs]
                    _save_db(data_path, updated)
                    self._json(200, {"ok": True})
                else:
                    self._json(404, {"error": "not found"})
            except (ValueError, KeyError) as exc:
                self._json(400, {"error": str(exc)})

        def log_message(self, fmt: str, *args) -> None:
            return

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="sub-ledger local subscription tracker")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.data))
    print(f"sub-ledger running at http://{args.host}:{args.port} (data: {args.data})")
    server.serve_forever()


if __name__ == "__main__":
    main()
