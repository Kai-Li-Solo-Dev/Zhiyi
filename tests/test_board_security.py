"""Security & i18n tests for Zhiyi Board server and HTML UI."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent

from zhiyi.board import server as BS  # noqa: E402
from zhiyi import status_io  # noqa: E402
from zhiyi import init_product as zhiyi_init  # noqa: E402


def test_board_read_ref_blocks_sibling_prefix_traversal_and_sensitive_files(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    (app / "README.md").write_text("hello world\n", encoding="utf-8")
    (app / ".env").write_text("SECRET_KEY=topsecret\n", encoding="utf-8")
    (app / ".env.local").write_text("API_KEY=123\n", encoding="utf-8")
    (app / "private.key").write_text("PRIVATE KEY\n", encoding="utf-8")

    # Sibling directory whose path starts with str(app) (".../app-secrets")
    sibling = tmp_path / "app-secrets"
    sibling.mkdir()
    (sibling / "key.txt").write_text("LEAKED\n", encoding="utf-8")

    repos = [str(app)]
    assert "hello world" in BS._read_ref("app", "README.md", repos)
    # Absolute path to sibling dir must be blocked
    assert "LEAKED" not in BS._read_ref("app", str(sibling / "key.txt"), repos)
    # Parent traversal must be blocked
    assert "LEAKED" not in BS._read_ref("app", "../app-secrets/key.txt", repos)
    # Sensitive files must be blocked
    assert "topsecret" not in BS._read_ref("app", ".env", repos)
    assert "123" not in BS._read_ref("app", ".env.local", repos)
    assert "PRIVATE KEY" not in BS._read_ref("app", "private.key", repos)


def test_board_lan_token_authentication_and_cookie(tmp_path):
    app = tmp_path / "demo_app"
    app.mkdir()
    (app / "README.md").write_text("ok\n", encoding="utf-8")

    token = "test-secret-token-xyz"
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), BS.make_handler(repos=[str(app)], auth_token=token))
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        # 1. Without token -> 401 on /, /api/status, /api/file
        for path in ("/", "/api/status", "/api/file?repo=demo_app&ref=README.md"):
            try:
                urllib.request.urlopen(base + path, timeout=3)
                assert False, f"expected 401 for {path}"
            except urllib.error.HTTPError as e:
                assert e.code == 401

        # 2. With ?token= on / -> 200 and sets HttpOnly cookie
        with urllib.request.urlopen(f"{base}/?token={token}", timeout=3) as resp:
            assert resp.status == 200
            set_cookie = resp.headers.get("Set-Cookie", "")
            assert f"zhiyi_board_token={token}" in set_cookie
            assert "HttpOnly" in set_cookie

        # 3. With X-Zhiyi-Token header on /api/status -> 200 valid JSON
        req = urllib.request.Request(f"{base}/api/status", headers={"X-Zhiyi-Token": token})
        with urllib.request.urlopen(req, timeout=3) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert isinstance(data.get("products"), list)

        # 4. With Bearer token on /api/file -> 200
        req2 = urllib.request.Request(
            f"{base}/api/file?repo=demo_app&ref=README.md",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req2, timeout=3) as resp:
            assert resp.status == 200
            assert "ok" in resp.read().decode("utf-8")
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_board_html_escapes_dynamic_fields():
    html = (HERE.parent / "zhiyi" / "board" / "board.html").read_text(encoding="utf-8")
    assert "function escHtml(" in html
    assert "escHtml(err.next_action)" in html
    assert "escHtml(err.evidence)" in html
    assert "escHtml(st.summary" in html
    # No raw unescaped err.next_action or err.evidence interpolation
    assert "${err.next_action}" not in html
    assert "${err.evidence}" not in html
    assert "${err.headline}" not in html


def test_status_io_exposes_english_filenames_for_board(tmp_path, monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    repo = tmp_path / "en_app"
    zhiyi_init.init_product(str(repo))
    summary = status_io._scan_product(repo)
    assert summary["files"] == {
        "structure_map": "structure_map.md",
        "acceptance": "acceptance.json",
        "units_dir": "units",
        "design_name": "design.md",
    }
