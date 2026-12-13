"""A first run in English without zhiyi.toml: every setup problem says what is wrong and what to set,
instead of a raw connection error, a developer's local paths, or a design failure that is not one."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest

from zhiyi import config as zhiyi_config
from zhiyi import harness_status

HAN = re.compile(r"[一-鿿]")
REPO = Path(__file__).resolve().parents[1]


def test_model_call_failed_says_what_to_set(monkeypatch):
    monkeypatch.setenv("ZHIYI_LANG", "en")
    refused = zhiyi_config.model_call_failed("architect", "http://127.0.0.1:8789/x",
                                             urllib.error.URLError(ConnectionRefusedError(111, "Connection refused")))
    assert refused.startswith("[ENV] Cannot reach the architect model at http://127.0.0.1:8789/x")
    assert "[models.architect]" in refused and "zhiyi doctor" in refused and not HAN.search(refused)
    denied = zhiyi_config.model_call_failed("auditor", "https://api.example/v1",
                                            urllib.error.HTTPError("https://api.example/v1", 401, "Unauthorized", {}, None))
    assert "HTTP 401" in denied and "API key" in denied and "DEEPSEEK_API_KEY" in denied
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    assert "連不到 architect 模型" in zhiyi_config.model_call_failed("architect", "http://x", urllib.error.URLError("down"))


def test_architect_unreachable_endpoint_is_explained(monkeypatch):
    from zhiyi.pipeline import architect_direct
    monkeypatch.setenv("ZHIYI_LANG", "en")
    with pytest.raises(ValueError, match=r"Cannot reach the architect model at http://127\.0\.0\.1:9/"):
        architect_direct._chat_text("http://127.0.0.1:9/v1/chat/completions", "m", "none", "s", "u")


def test_local_auditor_zone_missing_parts_is_explained(monkeypatch, tmp_path):
    from zhiyi.pipeline import gemma12b_zone as Z
    monkeypatch.setenv("ZHIYI_LANG", "en")
    monkeypatch.setattr(Z, "_health_ok", lambda: False)
    monkeypatch.setattr(Z, "TOUCH_FILE", tmp_path / "touch")
    monkeypatch.setattr(Z, "HARNESS_ZONE", str(tmp_path / "no-harness-zone"))
    with pytest.raises(ValueError) as e:
        Z.ensure_server()
    text = str(e.value)
    assert text.startswith("[ENV] No auditor model is set up") and "[tools] harness_zone" in text
    assert "[models.auditor]" in text and "zhiyi doctor" in text


def test_doctor_warns_auditor_when_local_zone_is_absent(monkeypatch, tmp_path):
    from zhiyi import doctor
    from zhiyi.pipeline import gemma12b_zone as Z
    monkeypatch.setenv("ZHIYI_LANG", "en")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("ZHIYI_MODE", "hybrid")
    monkeypatch.delenv("ZHIYI_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Z, "missing_parts", lambda: ["harness_zone (/nowhere)"])
    checks = {c["name"]: c for c in doctor.run_doctor([])["checks"]}
    aud = checks["slot:auditor"]
    assert aud["status"] == "WARN" and "not installed here" in aud["detail"] and "[models.auditor]" in aud["fix"]
    monkeypatch.setattr(Z, "missing_parts", lambda: [])
    checks = {c["name"]: c for c in doctor.run_doctor([])["checks"]}
    assert checks["slot:auditor"]["status"] == "INFO"


def test_status_next_actions_are_zhiyi_commands():
    actions = [a for _, _, a in harness_status.ERROR_TABLE.values()] + [harness_status.DEFAULT_ERROR[2]]
    assert all(a.startswith("zhiyi ") for a in actions), actions


from zhiyi.sandbox import backend as _sandbox_backend


@pytest.mark.skipif(not _sandbox_backend.is_available(), reason="check-design runs the precheck in a sandbox")
def test_build_unit_without_builder_is_a_setup_problem(tmp_path):
    """No [models.builder]: build-unit says it is setup (zhiyi doctor), and does not send the
    function back to the Architect as if its design had failed."""
    work = tmp_path / "dog"
    shutil.copytree(REPO / "examples" / "dogfood-precheck", work)
    unit = work / "units" / "python_param_types"
    home = tmp_path / "home"
    home.mkdir()
    (tmp_path / "data").mkdir()
    env = {**os.environ, "ZHIYI_LANG": "en", "HOME": str(home), "ZHIYI_DATA_DIR": str(tmp_path / "data"),
           "ZHIYI_NO_NOTIFY": "1"}
    env.pop("ZHIYI_CONFIG", None)
    done = subprocess.run([sys.executable, "-m", "zhiyi", "build-unit", str(unit)], cwd=tmp_path,
                          capture_output=True, text=True, env=env)
    out = done.stdout + done.stderr
    assert done.returncode != 0
    assert "SETUP annotation_blocked: writer: config, but zhiyi.toml has no [models.builder]" in out, out
    assert "fix the Builder setup (zhiyi doctor)" in out
    assert "back to the **Architect**" not in out and "Code Builder checkpoint diagnosis" not in out
    assert out.count("has no [models.builder]") == 1
    assert not HAN.search(out), out


def test_precheck_load_failure_detail_in_english(monkeypatch):
    from zhiyi.pipeline import kp_precheck
    problem = {"file": "cases_f.json", "case": None, "name": None, "reason": "load_failed",
               "detail": "node 載入／語法失敗：\nSyntaxError: Unexpected token"}
    monkeypatch.setenv("ZHIYI_LANG", "en")
    assert kp_precheck._problem_text(problem).endswith(": node failed to load it / syntax error:\nSyntaxError: Unexpected token")
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    assert kp_precheck._problem_text(problem).endswith("：node 載入／語法失敗：\nSyntaxError: Unexpected token")


def test_server_errors_and_compare_in_english(monkeypatch, tmp_path):
    """zhiyi compare / try / build and the board's file reader speak English in en mode."""
    import re
    from zhiyi.cli import server
    from zhiyi.board import server as board
    monkeypatch.setenv("ZHIYI_LANG", "en")
    han = re.compile("[\u4e00-\u9fff]")
    code = tmp_path / "a.py"
    code.write_text("def f(x):\n    if x:\n        return 1\n    return 2\n", encoding="utf-8")
    text = server.run_compare({"a": str(code), "b": str(code)})
    assert "| within limits" in text and "== Comparison ==" in text
    assert not han.search(text), text
    for call, args in ((server.run_compare, {}), (server.run_try, {}), (server.run_build, {}),
                       (server.run_design, {}), (server.run_architect, {}), (server.run_audit, {})):
        try:
            call(args)
        except ValueError as e:
            assert not han.search(str(e)), str(e)
        else:
            raise AssertionError(call.__name__)
    assert not han.search(server.called({"name": "nope"})["content"][0]["text"])
    assert board._read_ref("x", "../etc", None) == "(invalid file reference)"
    monkeypatch.setenv("ZHIYI_DATA_DIR", str(tmp_path / "missing"))
    from zhiyi import data_dir
    try:
        data_dir.where()
    except ValueError as e:
        assert not han.search(str(e)), str(e)


def test_mcp_tool_list_in_english(monkeypatch):
    """tools/list in en: every description and parameter description is English (file names on disk aside)."""
    import json
    import re
    from zhiyi.cli import server
    from zhiyi.cli.mcp_en import MCP_EN
    monkeypatch.setenv("ZHIYI_LANG", "en")
    text = json.dumps(server.listed(), ensure_ascii=False)
    for word in ("原話.md", "場.jsonl", "報告.txt", "假的.py", "外面/", "模式.txt", "審查報告.md", "現況卡.md", "py工作"):
        text = text.replace(word, "")
    assert not re.search("[一-鿿]", text), re.findall(".{20}[一-鿿]+.{5}", text)
    names = {t["name"] for t in server.TOOLS}
    assert set(MCP_EN) <= names
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    zh = server.listed()["tools"]
    assert [t["description"] for t in zh] == [t["description"] for t in server.TOOLS]


def test_layer_d_messages_in_english(monkeypatch):
    """Structure-map errors, case-contract errors, the function-list law and send's argument error in English."""
    import re
    from zhiyi.cli import server
    from zhiyi.pipeline import case_contract_check, function_list, structure_map_parser as smp
    monkeypatch.setenv("ZHIYI_LANG", "en")
    han = re.compile("[一-鿿]")
    text = "## Reference Structure\nx\n## Units\n1. a (lang: python | deps: b): x\n1. a (lang: python | deps: a): y\n"
    result = smp.parse_structure_map(text)
    errors = result["errors"] if isinstance(result, dict) else result
    assert errors and not any(han.search(e) for e in errors), errors
    unit_errors = smp.validate_unit_deps([{"name": "a", "deps": ["b"]}, {"name": "a", "deps": ["a"]}])
    assert unit_errors and not any(han.search(e) for e in unit_errors), unit_errors
    said = case_contract_check.check_exception_format("f", [{"預期": "ValueError: bad"}, {"預期": {"丟出": ""}}])
    assert len(said) == 2 and not any(han.search(s.replace("丟出", "").replace("訊息", "")) for s in said), said
    assert function_list.law().startswith("The Law:")
    try:
        server.run_send({})
    except ValueError as e:
        assert str(e) == "send needs two files: prompt, cases"


def test_scout_status_messages_in_english(monkeypatch, tmp_path):
    """scout's own STATUS lines (scope too big, GPU busy, start failed, bad JSON) are English in English mode."""
    import types
    from zhiyi.scout import scout
    monkeypatch.setenv("ZHIYI_LANG", "en")
    han = re.compile("[一-鿿]")
    big = tmp_path / "big.py"
    big.write_text("x" * (scout.MAX_TOTAL_BYTES + 10))
    said = [scout.run_scout("q", [str(big)])]
    monkeypatch.setattr(scout, "_health_ok", lambda: False)
    monkeypatch.setattr(scout, "_gpu0_free_mib", lambda: 100)
    said.append(scout._ensure_server()[1])
    monkeypatch.setattr(scout, "_gpu0_free_mib", lambda: 99999)
    monkeypatch.setattr(scout, "MODEL_PATH", str(big))
    monkeypatch.setattr(scout, "LLAMA_BIN", str(big))
    monkeypatch.setattr(scout, "HARNESS_ZONE", str(big))
    monkeypatch.setattr(scout.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=3, stderr="boom", stdout=""))
    said.append(scout._ensure_server()[1])
    small = tmp_path / "s.py"
    small.write_text("x = 1\n")
    monkeypatch.setattr(scout, "_ensure_server", lambda *a, **k: (True, "warm"))
    monkeypatch.setattr(scout, "call_chat", lambda *a, **k: {"content": "not json", "elapsed_s": 1})
    said.append(scout.run_scout("q", [str(small)]))
    assert [s.split("\n")[0] for s in said] == ["STATUS: STOP_SCOPE_EXCEEDED", "STATUS: GPU_BUSY", "STATUS: ERROR", "STATUS: ERROR"]
    assert not any(han.search(s) for s in said), said
    assert "over the safety limit" in said[0] and "has only 100 MiB free" in said[1]
    assert "Could not start" in said[2] and "did not return valid JSON" in said[3]
