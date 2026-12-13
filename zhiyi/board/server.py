"""薄 HTTP 外殼：本機跨平台 Harness Board 伺服器（預設 127.0.0.1，加 --lan 開放區網／Tailscale 手機連線並自動啟用隨機 Token 驗證）。"""
from __future__ import annotations

import argparse
import hmac
import http.cookies
import json
import os
import secrets
import subprocess
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOARD_HTML = HERE / "board.html"

from zhiyi import status_io  # noqa: E402

_SENSITIVE_NAMES = frozenset({".env", "id_rsa", "id_ed25519", ".npmrc", ".pypirc", ".netrc"})
_SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".kdbx")


def _is_sensitive_path(rel: Path) -> bool:
    parts = [p.lower() for p in rel.parts]
    if ".git" in parts:
        return True
    name = rel.name.lower()
    if name in _SENSITIVE_NAMES or name.startswith(".env."):
        return True
    if any(name.endswith(sfx) for sfx in _SENSITIVE_SUFFIXES):
        return True
    return False


def _msg(en: str, zh: str) -> str:
    from zhiyi.config import msg
    return msg(en, zh)


def _read_ref(repo_id: str, ref: str, repos: list[str] | None) -> str:
    rel_file = ref.split("#", 1)[0].strip()
    if not rel_file:
        return _msg("(invalid file reference)", "（無效的檔案參考）")
    rel_path = Path(rel_file)
    if rel_path.is_absolute() or ".." in rel_path.parts:
        return _msg("(invalid file reference)", "（無效的檔案參考）")
    if _is_sensitive_path(rel_path):
        return _msg("(for safety, the Board does not open settings or key files)", "（基於安全考量，禁止透過 Board 讀取敏感設定或金鑰檔案）")
    for r in status_io.discover_repos(repos):
        if r.name == repo_id:
            repo_root = r.resolve()
            target = (repo_root / rel_path).resolve()
            if not target.is_relative_to(repo_root) or not target.is_file():
                return _msg("(file not found: {})", "（找不到檔案：{}）").format(rel_file)
            txt = target.read_text(encoding="utf-8", errors="ignore")
            return txt[:8000] + ("\n...(truncated)" if len(txt) > 8000 else "")
    return _msg("(product not found: {})", "（找不到產品：{}）").format(repo_id)


def _local_ips() -> list[tuple[str, str]]:
    out = []
    try:
        raw = subprocess.check_output(["ip", "-4", "-o", "addr", "show"], text=True, timeout=3)
        for line in raw.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[1] != "lo":
                out.append((parts[1], parts[3].split("/")[0]))
    except Exception:
        pass
    return out


def _extract_token(headers, query: dict[str, list[str]]) -> str:
    auth = (headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    hdr = (headers.get("X-Zhiyi-Token") or "").strip()
    if hdr:
        return hdr
    qtok = (query.get("token") or [""])[0].strip()
    if qtok:
        return qtok
    raw_cookie = headers.get("Cookie") or ""
    if raw_cookie:
        jar = http.cookies.SimpleCookie()
        try:
            jar.load(raw_cookie)
            if "zhiyi_board_token" in jar:
                return jar["zhiyi_board_token"].value.strip()
        except Exception:
            pass
    return ""


def make_handler(repos: list[str] | None = None, auth_token: str | None = None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _send(self, code: int, ctype: str, body: bytes, extra_headers: dict[str, str] | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _is_authorized(self, query: dict[str, list[str]]) -> bool:
            if not auth_token:
                return True
            supplied = _extract_token(self.headers, query)
            return bool(supplied) and hmac.compare_digest(supplied, auth_token)

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            if u.path in ("/", "/index.html"):
                if auth_token and not self._is_authorized(q):
                    self._send(401, "text/plain; charset=utf-8", b"Unauthorized: missing or invalid board token. Open the URL with ?token=<token> printed on startup.")
                    return
                extra = {}
                qtok = (q.get("token") or [""])[0].strip()
                if auth_token and qtok and hmac.compare_digest(qtok, auth_token):
                    extra["Set-Cookie"] = f"zhiyi_board_token={auth_token}; HttpOnly; SameSite=Strict; Path=/"
                self._send(200, "text/html; charset=utf-8", BOARD_HTML.read_bytes(), extra)
            elif u.path == "/api/status":
                if not self._is_authorized(q):
                    self._send(401, "application/json; charset=utf-8", b'{"error":"unauthorized"}')
                    return
                data = status_io.collect_status(repos)
                self._send(200, "application/json; charset=utf-8", json.dumps(data, ensure_ascii=False).encode("utf-8"))
            elif u.path == "/api/file":
                if not self._is_authorized(q):
                    self._send(401, "text/plain; charset=utf-8", b"Unauthorized")
                    return
                txt = _read_ref((q.get("repo") or [""])[0], (q.get("ref") or [""])[0], repos)
                self._send(200, "text/plain; charset=utf-8", txt.encode("utf-8"))
            else:
                self._send(404, "text/plain; charset=utf-8", b"Not Found")

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765, repos: list[str] | None = None, token: str | None = None) -> None:
    effective_token = (token or os.environ.get("ZHIYI_BOARD_TOKEN", "")).strip() or None
    if host != "127.0.0.1" and not effective_token:
        effective_token = secrets.token_urlsafe(24)

    httpd = ThreadingHTTPServer((host, port), make_handler(repos=repos, auth_token=effective_token))
    qs = f"/?token={effective_token}" if effective_token else ""
    print(f"Harness Board running on http://{host}:{port}{qs}", flush=True)
    if host == "0.0.0.0":
        for iface, ip in _local_ips():
            print(f"  [{iface}] http://{ip}:{port}{qs}", flush=True)
        print("  (LAN auth token enabled; keep the URL private)", flush=True)
    httpd.serve_forever()


def main():
    p = argparse.ArgumentParser(description="Harness Board local web server")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--lan", action="store_true", help="Bind 0.0.0.0 for LAN / Tailscale phone access (auto-enables token auth)")
    p.add_argument("--token", default=None, help="Optional auth token (auto-generated when --lan is set)")
    p.add_argument("repos", nargs="*", help="Optional product repo paths")
    args = p.parse_args()
    serve("0.0.0.0" if args.lan else "127.0.0.1", args.port, args.repos or None, token=args.token)


if __name__ == "__main__":
    main()
