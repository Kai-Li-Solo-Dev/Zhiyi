"""test_cli_functional.py：Zhiyi CLI 契約測試（clig.dev）＋全指令黑盒功能測試（含本機 Mock OpenAI HTTP）。

設計原則：
- 全部透過真實 subprocess 執行 `python -m zhiyi`（不靠內部 import 偷跑）。
- 每個測試都在完全隔離的乾淨 `HOME`、`ZHIYI_DATA_DIR`、`ZHIYI_CONFIG` 下執行，保證不依賴開發者本機環境。
"""
from __future__ import annotations

import http.server
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, "-m", "zhiyi"]   # the `zhiyi` command, without depending on PATH

from zhiyi.cli import server as mcp_server  # noqa: E402


def _clean_env(tmp_path: Path, lang: str = "en", extra: dict[str, str] | None = None) -> dict[str, str]:
    home = tmp_path / "clean_home"
    home.mkdir(exist_ok=True)
    data_dir = tmp_path / "clean_data"
    data_dir.mkdir(exist_ok=True)
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(home),
        "ZHIYI_DATA_DIR": str(data_dir),
        "ZHIYI_LANG": lang,
        "LANG": "C.UTF-8",
    }
    if extra:
        env.update(extra)
    return env


def _run_cli(args: list[str], env: dict[str, str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [*CLI, *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        timeout=20,
    )


# ---------------------------------------------------------------------------
# 1. CLI Contract Tests (clig.dev: --help, --version, streams, zero traceback)
# ---------------------------------------------------------------------------

def test_cli_contract_top_level_and_every_subcommand_help(tmp_path):
    env = _clean_env(tmp_path, lang="en")

    # --version
    ver = _run_cli(["--version"], env)
    from zhiyi.cli import main as cli_main
    assert ver.returncode == 0 and f"zhiyi {cli_main.VERSION}" in ver.stdout and ver.stderr == ""

    # default help hides low-level; --all shows all
    h_default = _run_cli(["--help"], env)
    h_all = _run_cli(["--all"], env)
    assert h_default.returncode == 0 and h_all.returncode == 0
    assert "Daily (Start & Status):" in h_default.stdout and "Pipeline:" in h_default.stdout
    assert "Advanced / Legacy:" not in h_default.stdout
    assert "Advanced / Legacy:" in h_all.stdout

    # every single registered subcommand supports `--help` with exit 0 & zero traceback
    for tool in mcp_server.TOOLS:
        res = _run_cli([tool["name"], "--help"], env)
        assert res.returncode == 0, f"{tool['name']} --help failed: {res.stderr}"
        assert "Traceback" not in res.stdout + res.stderr
        assert f"Usage: zhiyi {tool['name']}" in res.stdout


def test_cli_contract_errors_go_to_stderr_and_never_leak_chinese_in_en(tmp_path):
    env = _clean_env(tmp_path, lang="en")

    # Unknown command -> stderr + suggestion + no Chinese
    bad = _run_cli(["doctr"], env)
    assert bad.returncode != 0 and bad.stdout == ""
    assert "Did you mean: doctor" in bad.stderr
    assert "錯誤" not in bad.stderr and "Traceback" not in bad.stderr

    # Missing required arg -> stderr + concise Usage + no Chinese
    miss = _run_cli(["init-product"], env)
    assert miss.returncode != 0 and miss.stdout == ""
    assert "Usage: zhiyi init-product <folder>" in miss.stderr
    assert "錯誤" not in miss.stderr


# ---------------------------------------------------------------------------
# 2. Functional E2E Tests: lang, init-product, init-unit, check-prep, doctor, status, compare
# ---------------------------------------------------------------------------

def test_functional_lang_persistence_and_switch(tmp_path):
    env = _clean_env(tmp_path, lang="en")
    env.pop("ZHIYI_LANG")  # 讓它真的從 ~/.config/zhiyi/zhiyi.toml 讀

    # 預設英文（LANG=C.UTF-8）
    r0 = _run_cli(["lang"], env)
    assert r0.returncode == 0 and "[*] en" in r0.stdout

    # 切換繁中並持久化
    r1 = _run_cli(["lang", "zh-TW"], env)
    assert r1.returncode == 0 and "zh-TW" in r1.stdout
    cfg_file = tmp_path / "clean_home" / ".config" / "zhiyi" / "zhiyi.toml"
    assert cfg_file.is_file() and 'lang = "zh-TW"' in cfg_file.read_text(encoding="utf-8")

    # 下次不帶 env 直接跑 zhiyi，真的變成中文
    r2 = _run_cli(["--help"], env)
    assert r2.returncode == 0 and "核心管線：" in r2.stdout

    # 切回英文
    r3 = _run_cli(["lang", "en"], env)
    assert r3.returncode == 0 and "English" in r3.stdout
    r4 = _run_cli(["--help"], env)
    assert r4.returncode == 0 and "Pipeline:" in r4.stdout

    # 無效語系 → Fail-Closed
    r5 = _run_cli(["lang", "xx-YY"], env)
    assert r5.returncode != 0 and "Unsupported language" in r5.stderr


def test_functional_init_prep_doctor_status_and_spaces_in_path(tmp_path):
    env = _clean_env(tmp_path, lang="en", extra={"DEEPSEEK_API_KEY": "sk-functional-test", "ZHIYI_ARCHITECT_URL": "https://api.example.com/v1/chat/completions", "ZHIYI_ARCHITECT_MODEL": "m", "ZHIYI_BUILDER_URL": "https://api.example.com/v1/chat/completions", "ZHIYI_BUILDER_MODEL": "m"})
    # 刻意包含空白＋中文路徑，驗證跨平台路徑安全
    prod = tmp_path / "my app"
    unit = prod / "py工作" / "core_unit"

    # 1. init-product (lang=en -> creates English filenames: structure_map.md, acceptance.json, units/)
    r_prod = _run_cli(["init-product", str(prod)], env)
    assert r_prod.returncode == 0, r_prod.stderr
    assert "Next:" in r_prod.stdout and "zhiyi init-unit" in r_prod.stdout
    assert (prod / "structure_map.md").is_file() and (prod / "acceptance.json").is_file() and (prod / "AGENTS.md").is_file()

    # 2. init-unit (lang=en -> creates spec.md, mode.txt, import.txt)
    unit = prod / "units" / "core_unit"
    r_unit = _run_cli(["init-unit", str(unit)], env)
    assert r_unit.returncode == 0, r_unit.stderr
    assert "Next:" in r_unit.stdout and "zhiyi check-prep" in r_unit.stdout
    assert (unit / "spec.md").is_file() and (unit / "mode.txt").is_file() and (unit / "import.txt").is_file()

    # 3. KP1 check-prep 直接通過
    r_prep = _run_cli(["check-prep", str(unit)], env)
    assert r_prep.returncode == 0 and "PASS check-prep" in r_prep.stdout

    # 4. doctor（人類模式帶 Next: 引導；--json 模式為純合法 JSON）
    from zhiyi.sandbox import backend as sandbox_backend
    sb_status = sandbox_backend.probe()
    r_doc_txt = _run_cli(["doctor", str(prod)], env)
    r_doc = _run_cli(["doctor", "--json", str(prod)], env)
    raw_json = r_doc.stdout if r_doc.stdout.strip() else r_doc.stderr
    doc_data = json.loads(raw_json)
    assert doc_data["lang"] == "en"
    assert "sk-functional-test" not in raw_json  # 絕不外洩 API Key 明文
    if sb_status.available or not sb_status.supported_platform:
        assert r_doc_txt.returncode == 0 and "Next:" in r_doc_txt.stdout
        assert r_doc.returncode == 0, r_doc.stderr
        assert doc_data["ok"] is True
    else:
        assert r_doc.returncode != 0 and doc_data["ok"] is False
        non_sb_fails = [c for c in doc_data["checks"] if c["name"] != "sandbox" and c["status"] == "FAIL"]
        assert non_sb_fails == [], non_sb_fails

    # 5. 拿掉 API Key → doctor 必紅燈（exit != 0）
    env_no_key = _clean_env(tmp_path, lang="en")
    r_doc_fail = _run_cli(["doctor", "--json", str(prod)], env_no_key)
    assert r_doc_fail.returncode != 0

    # 6. status：預設短摘要，加 --json 輸出合法 3 層 JSON
    r_st_human = _run_cli(["status", str(prod)], env)
    assert r_st_human.returncode == 0 and "[PASS] status" in r_st_human.stdout
    r_st = _run_cli(["status", str(prod), "--json"], env)
    assert r_st.returncode == 0, r_st.stderr
    st_data = json.loads(r_st.stdout)
    assert st_data["schema_version"] == "1.1" and st_data["lang"] == "en"
    assert len(st_data["products"]) == 1 and st_data["products"][0]["name"] == "my app"

    # 7. product-status：能正常讀出新產品 repo
    r_ps = _run_cli(["product-status", str(prod)], env)
    assert r_ps.returncode == 0, r_ps.stderr

    # 8. 故意破壞 spec.md → check-prep 必須 Fail-Closed
    (unit / "spec.md").write_text("# empty\n", encoding="utf-8")
    r_prep_fail = _run_cli(["check-prep", str(unit)], env)
    assert r_prep_fail.returncode != 0


def test_functional_compare_and_py_report(tmp_path):
    env = _clean_env(tmp_path, lang="en")
    a = tmp_path / "a.py"
    b = tmp_path / "b.py"
    a.write_text("def f(x):\n    if x == 1:\n        return 1\n    if x == 2:\n        return 2\n    return 0\n", encoding="utf-8")
    b.write_text("def f(x):\n    return {1: 1, 2: 2}.get(x, 0)\n", encoding="utf-8")

    r_cmp = _run_cli(["compare", str(a), str(b)], env)
    assert r_cmp.returncode == 0, r_cmp.stderr
    assert "a.py" in r_cmp.stdout and "b.py" in r_cmp.stdout

    empty_unit = tmp_path / "empty_unit"
    empty_unit.mkdir()
    r_py = _run_cli(["py", str(empty_unit)], env)
    assert r_py.returncode == 0, r_py.stderr


# ---------------------------------------------------------------------------
# 3. Functional E2E with Local Mock OpenAI HTTP Server (`zhiyi audit` cloud mode)
# ---------------------------------------------------------------------------

def test_functional_audit_cli_against_mock_http_server(tmp_path):
    received_headers = {}
    verdict_holder = {"reply": "REQ-1: PASS - covered\nREQ-2: PASS - covered\nVERDICT: PASS"}

    class _MockHandler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            received_headers["auth"] = self.headers.get("Authorization", "")
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            body = json.dumps({"choices": [{"message": {"content": verdict_holder["reply"]}}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    httpd = http.server.HTTPServer(("127.0.0.1", 0), _MockHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        cfg = tmp_path / "zhiyi.toml"
        cfg.write_text(
            '[zhiyi]\nmode = "cloud"\nlang = "en"\n\n'
            f'[models.auditor]\nmode = "cloud"\nurl = "http://127.0.0.1:{port}/v1/chat/completions"\n'
            'model = "mock-auditor"\napi_key_env = "MOCK_AUDIT_KEY"\n',
            encoding="utf-8",
        )
        env = _clean_env(tmp_path, lang="en", extra={"ZHIYI_CONFIG": str(cfg), "MOCK_AUDIT_KEY": "sk-mock-audit"})

        prod = tmp_path / "audit_prod"
        unit = prod / "units" / "core_unit"
        assert _run_cli(["init-product", str(prod)], env).returncode == 0
        assert _run_cli(["init-unit", str(unit)], env).returncode == 0
        (unit / "design.md").write_text("# Design\n\nadd_one\n- 拿到：x\n- 交出：x + 1\n", encoding="utf-8")

        # 1. Mock 回 PASS → CLI exit 0 + 寫出 audit_report.md + 正確帶上 Bearer token
        r_pass = _run_cli(["audit", str(unit)], env)
        assert r_pass.returncode == 0, r_pass.stderr
        assert "[PASS]" in r_pass.stdout and (unit / "audit_report.md").is_file()
        assert received_headers.get("auth") == "Bearer sk-mock-audit"

        # 2. Mock 回 FLAG → CLI exit != 0（Fail-Closed）
        verdict_holder["reply"] = "Missing error case.\nVERDICT: FLAG"
        r_flag = _run_cli(["audit", str(unit)], env)
        assert r_flag.returncode != 0 and "[FLAG]" in r_flag.stdout + r_flag.stderr
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_functional_rules_customize_guard_enforcement_and_factory_reset(tmp_path):
    env = _clean_env(tmp_path, lang="en", extra={"DEEPSEEK_API_KEY": "sk-test"})
    prod = tmp_path / "rules_prod"
    assert _run_cli(["init-product", str(prod)], env).returncode == 0

    # 先放一個 [zhiyi] 區塊，驗證 rules set/reset 不會洗掉其他區塊
    (prod / "zhiyi.toml").write_text('[zhiyi]\nmode = "cloud"\n', encoding="utf-8")

    # 1. 初始為 FACTORY
    r0 = _run_cli(["rules", "--json", str(prod)], env)
    assert r0.returncode == 0, r0.stderr
    d0 = json.loads(r0.stdout)
    assert d0["profile"] == "factory" and d0["guarded_limit"] == 3

    # 2. 自訂 strict / guarded_limit / sandbox
    assert _run_cli(["rules", "set", "strict", "core/*.py", str(prod)], env).returncode == 0
    assert _run_cli(["rules", "set", "guarded_limit", "1", str(prod)], env).returncode == 0
    assert _run_cli(["rules", "set", "sandbox", "scratch/*", str(prod)], env).returncode == 0

    r1 = _run_cli(["rules", "--json", str(prod)], env)
    d1 = json.loads(r1.stdout)
    assert d1["profile"] == "custom" and d1["guarded_limit"] == 1
    assert d1["strict"] == ["core/*.py"] and d1["sandbox"] == ["scratch/*"]
    assert 'mode = "cloud"' in (prod / "zhiyi.toml").read_text(encoding="utf-8")

    # status --json 同步呈現 custom
    st = json.loads(_run_cli(["status", str(prod), "--json"], env).stdout)
    assert st["products"][0]["rules_profile"] == "custom"

    # 3. Fail-Closed：拒絕 guarded_limit=0 與把 zhiyi.toml 放進 sandbox
    assert _run_cli(["rules", "set", "guarded_limit", "0", str(prod)], env).returncode != 0
    assert _run_cli(["rules", "set", "sandbox", "zhiyi.toml", str(prod)], env).returncode != 0

    # 4. 驗證 guard.py 真的吃到 zhiyi.toml 的 guarded_limit=1（直接呼叫 guard.py 檢查）
    from zhiyi.guard import guard as PG  # noqa: E402
    assert PG.guarded_limit(prod) == 1
    assert "core/*.py" in PG.core_patterns(prod)
    assert "scratch/*" in PG.ignore_patterns(prod)
    assert PG.is_ignored("scratch/tmp.py", PG.ignore_patterns(prod)) is True
    assert PG.is_ignored("zhiyi.toml", PG.ignore_patterns(prod)) is False

    # 5. 一鍵回復原廠預設（Factory Reset），保留 [zhiyi] 區塊
    r_reset = _run_cli(["rules", "reset", "--json", str(prod)], env)
    assert r_reset.returncode == 0, r_reset.stderr
    d_reset = json.loads(r_reset.stdout)
    assert d_reset["profile"] == "factory" and d_reset["guarded_limit"] == 3 and d_reset["strict"] == []
    assert 'mode = "cloud"' in (prod / "zhiyi.toml").read_text(encoding="utf-8")


def test_architect_notes_with_an_apostrophe_reach_the_architect(monkeypatch, tmp_path):
    """`zhiyi architect <unit> --only f "the audit's note"` used to die with "No closing quotation"."""
    import shlex
    import subprocess as sp
    from zhiyi.cli import main as cli_main, server

    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return sp.CompletedProcess(cmd, 0, "ok", "")

    monkeypatch.setattr(sp, "run", fake_run)
    monkeypatch.setattr(sys, "argv", ["zhiyi", "architect", str(tmp_path), "--only", "f", "the audit's note"])
    cli_main.main()
    assert seen["cmd"][-3:] == ["--only", "f", "the audit's note"]
    # an MCP client sends free text: an unmatched apostrophe falls back to plain words instead of failing
    server.run_architect({"folder": str(tmp_path), "options": "--only f the audit's note"})
    assert seen["cmd"][-5:] == ["--only", "f", "the", "audit's", "note"]
    assert shlex.split(shlex.join(["a", "it's"])) == ["a", "it's"]
