"""Tests for Architect cost accounting and fail-closed safety guards."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from zhiyi.pipeline import architect_direct


def _make_unit(tmp_path: Path, lang: str = "python") -> Path:
    root = tmp_path / "prod"
    unit = root / "units" / "demo"
    unit.mkdir(parents=True)
    (root / "structure_map.md").write_text(
        "# Demo\n\n## 1. Reference Structure\nReal peer analysis.\n\n"
        "## 2. Current Structure\nInitial prototype.\n\n"
        "## 3. Target Structure\nLayered design.\n\n"
        "## 4. Units\n1. demo (lang: python | deps: none): Demo unit\n",
        encoding="utf-8",
    )
    (root / "acceptance.json").write_text(
        json.dumps({"case": "demo", "method": "real_run", "expected": {"ok": True}, "actual": {"ok": True}}),
        encoding="utf-8",
    )
    (unit / "spec.md").write_text(
        "# Demo\n\n## Goal\nAdd one.\n\n## Requirements\n1. Return x + 1.\n\n## Scope\nPure Python.\n",
        encoding="utf-8",
    )
    (unit / "mode.txt").write_text(f"language: {lang}\nmode: direct\nwriter: config\nstructure_map: ../../structure_map.md\n", encoding="utf-8")
    return unit


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _configure_cloud_slot(monkeypatch):
    monkeypatch.delenv("JUDGE1_ARCH_BACKEND", raising=False)
    monkeypatch.setattr(
        architect_direct.zhiyi_config,
        "get_slot",
        lambda role, folder=None: {
            "mode": "cloud",
            "url": "http://127.0.0.1:8789/api/v1/chat/completions",
            "model": "deepseek/deepseek-v4.1-flash-1017",
            "api_key": "test-key",
        },
    )


def test_only_flag_preflight_blocks_before_llm_when_design_missing(tmp_path, monkeypatch):
    unit = _make_unit(tmp_path)
    _configure_cloud_slot(monkeypatch)
    called = []
    monkeypatch.setattr(
        architect_direct.urllib.request,
        "urlopen",
        lambda *a, **kw: called.append(1),
    )
    with pytest.raises(ValueError, match="--only"):
        architect_direct.run_direct(str(unit), feedback="fix foo", only_fns=["foo"])
    assert called == [], "Pre-flight --only check must fail before any LLM call"


def test_usage_logged_immediately_even_when_parse_fails(tmp_path, monkeypatch):
    unit = _make_unit(tmp_path)
    _configure_cloud_slot(monkeypatch)
    body = json.dumps({
        "choices": [{"message": {"content": "no file markers here"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1200, "completion_tokens": 800},
    }).encode("utf-8")
    monkeypatch.setattr(architect_direct.urllib.request, "urlopen", lambda req, timeout=300: _FakeResp(body))

    with pytest.raises(ValueError, match="===FILE:"):
        architect_direct.run_direct(str(unit))

    usage_path = unit / "usage.jsonl"
    assert usage_path.is_file(), "Failed architect call must still write usage.jsonl"
    rows = [json.loads(line) for line in usage_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 1
    assert rows[0]["role"] == "architect"
    assert rows[0]["prompt_tokens"] == 1200
    assert rows[0]["completion_tokens"] == 800
    assert "stage=design" in rows[0]["detail"]


def test_truncated_design_output_fails_fast_and_logs_usage(tmp_path, monkeypatch):
    unit = _make_unit(tmp_path)
    _configure_cloud_slot(monkeypatch)
    calls = []

    def _fake_open(req, timeout=300):
        calls.append(1)
        body = json.dumps({
            "choices": [{
                "message": {"content": "===FILE: import.txt===\n\n===FILE: design.md===\n# Demo\n### add_one\n"},
                "finish_reason": "length",
            }],
            "usage": {"prompt_tokens": 2500, "completion_tokens": 32768},
        }).encode("utf-8")
        return _FakeResp(body)

    monkeypatch.setattr(architect_direct.urllib.request, "urlopen", _fake_open)

    with pytest.raises(ValueError, match="finish_reason=length"):
        architect_direct.run_direct(str(unit))

    assert len(calls) == 1, "Must fail fast on truncated Step 1 without calling Step 2 or repair"
    rows = [json.loads(line) for line in (unit / "usage.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 1
    assert rows[0]["completion_tokens"] == 32768
    assert "finish=length" in rows[0]["detail"]


def test_missing_design_file_after_step1_raises_clear_value_error(tmp_path, monkeypatch):
    unit = _make_unit(tmp_path)
    _configure_cloud_slot(monkeypatch)
    body = json.dumps({
        "choices": [{
            "message": {"content": "===FILE: import.txt===\nimport math\n===END===\n"},
            "finish_reason": "stop",
        }],
        "usage": {"prompt_tokens": 500, "completion_tokens": 100},
    }).encode("utf-8")
    monkeypatch.setattr(architect_direct.urllib.request, "urlopen", lambda req, timeout=300: _FakeResp(body))

    with pytest.raises(ValueError, match="did not produce design.md"):
        architect_direct.run_direct(str(unit))

    rows = [json.loads(line) for line in (unit / "usage.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 1 and rows[0]["prompt_tokens"] == 500


def test_chat_text_logs_every_retry_attempt_usage(monkeypatch):
    monkeypatch.setattr(architect_direct.time, "sleep", lambda s: None)
    seen = []
    responses = [
        {"choices": [{"message": {"content": ""}, "finish_reason": "length"}], "usage": {"prompt_tokens": 100, "completion_tokens": 200}},
        {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 110, "completion_tokens": 50}},
    ]
    idx = {"n": 0}

    def _fake_open(req, timeout=300):
        r = responses[idx["n"]]
        idx["n"] += 1
        return _FakeResp(json.dumps(r).encode("utf-8"))

    monkeypatch.setattr(architect_direct.urllib.request, "urlopen", _fake_open)
    txt, u = architect_direct._chat_text(
        "http://127.0.0.1:8789/v1/chat/completions", "m", "k", "sys", "usr",
        on_usage=lambda i, o, dt, fin: seen.append((i, o, fin)),
    )
    assert txt == "ok"
    assert u["prompt_tokens"] == 210
    assert u["completion_tokens"] == 250
    assert u["_finish_reason"] == "stop"
    assert seen == [(100, 200, "length"), (110, 50, "stop")]


def test_only_partial_update_uses_low_effort(tmp_path, monkeypatch):
    unit = _make_unit(tmp_path)
    (unit / "design.md").write_text("# Demo\n\n### add_one\n- 拿到：x: int\n- 交出：int\n- 要做的事：return x + 1\n- 例子：1 -> 2\n\n## Requirement Coverage\n- 1: add_one\n", encoding="utf-8")
    _configure_cloud_slot(monkeypatch)
    efforts = []

    def _fake_open(req, timeout=300):
        payload = json.loads(req.data.decode("utf-8"))
        efforts.append(payload.get("reasoning", {}).get("effort"))
        body = json.dumps({
            "choices": [{"message": {"content": "no blocks"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10},
        }).encode("utf-8")
        return _FakeResp(body)

    monkeypatch.setattr(architect_direct.urllib.request, "urlopen", _fake_open)
    with pytest.raises(ValueError, match="===FILE:"):
        architect_direct.run_direct(str(unit), feedback="tweak", only_fns=["add_one"])
    assert efforts == ["low"], "Partial --only update should use low reasoning effort"
