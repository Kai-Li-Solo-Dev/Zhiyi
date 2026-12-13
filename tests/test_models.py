"""`zhiyi models`: show each role's model, switch with a preset, keep the rest of zhiyi.toml."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from zhiyi import models as M

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    path = tmp_path / "zhiyi.toml"
    shutil.copyfile(REPO / "zhiyi.toml.example", path)
    monkeypatch.setenv("ZHIYI_CONFIG", str(path))
    monkeypatch.setenv("ZHIYI_LANG", "en")
    for var in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "XAI_API_KEY",
                "ZHIYI_ARCHITECT_API_KEY", "ZHIYI_AUDITOR_API_KEY", "ZHIYI_BUILDER_API_KEY", "ZHIYI_GATE_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))   # no ~/.config/openrouter/key fallback
    return path


def _models(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))["models"]


def test_use_cli_preset_switches_the_three_roles_and_keeps_the_rest(cfg):
    out = M.run("use claude-cli")
    assert "architect, auditor, builder -> claude-cli" in out
    models = _models(cfg)
    for role in M.ROLES:
        assert models[role]["mode"] == "command"
        assert models[role]["command"][:2] == ["claude", "-p"]
        assert "url" not in models[role]
    assert models["scout"]["url"].startswith("https://api.deepseek.com")   # untouched
    assert "gate" not in models
    text = cfg.read_text(encoding="utf-8")
    assert "# Subscription CLI Mode" in text and 'lang = "en"' in text   # comments and other tables kept
    assert cfg.with_name("zhiyi.toml.bak").read_text(encoding="utf-8") == (REPO / "zhiyi.toml.example").read_text(encoding="utf-8")


def test_use_api_preset_with_model_slot_and_key_hint(cfg):
    out = M.run("use openai --model some-model --slot builder,gate")
    assert "Still to do: export OPENAI_API_KEY" in out
    models = _models(cfg)
    for role in ("builder", "gate"):
        assert models[role] == {"mode": "cloud", "url": "https://api.openai.com/v1/chat/completions",
                                "model": "some-model", "api_key_env": "OPENAI_API_KEY"}
    assert models["architect"]["model"] == "deepseek-chat"


def test_xai_gemini_presets_and_slot_all(cfg):
    out = M.run("use xai --model grok-3 --slot all")
    assert "architect, auditor, builder, gate -> xai" in out
    assert "Still to do: export XAI_API_KEY" in out
    models = _models(cfg)
    for role in M.ALL_ROLES:
        assert models[role] == {"mode": "cloud", "url": "https://api.x.ai/v1/chat/completions",
                                "model": "grok-3", "api_key_env": "XAI_API_KEY"}
    out = M.run("use gemini --model gemini-2.5-pro")
    assert "Still to do: export GEMINI_API_KEY" in out
    models = _models(cfg)
    for role in M.ROLES:
        assert models[role] == {"mode": "cloud",
                                "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                                "model": "gemini-2.5-pro", "api_key_env": "GEMINI_API_KEY"}
    assert models["gate"]["api_key_env"] == "XAI_API_KEY"   # untouched without --slot all
    with pytest.raises(ValueError, match="One role per item"):
        M.run("use all=claude-cli")


def test_custom_and_ollama_need_their_values_and_fail_closed(cfg):
    before = cfg.read_text(encoding="utf-8")
    for bad, match in [
        ("use openai", "needs --model"),
        ("use custom --model m", "needs --url"),
        ("use custom --url file:///x --model m", "http:// or https://"),
        ("use nosuch", "Unknown preset"),
        ("use claude-cli --slot scoutx", "Unknown role"),
        ("use claude-cli --timeout 0", "positive number"),
        ("use claude-cli --model", "incomplete option"),
        ("frobnicate", "Unknown subcommand"),
    ]:
        with pytest.raises(ValueError, match=match):
            M.run(bad)
    assert cfg.read_text(encoding="utf-8") == before   # nothing written on a refusal
    M.run("use ollama --model qwen3 --slot builder")
    assert _models(cfg)["builder"] == {"mode": "cloud", "url": "http://127.0.0.1:11434/v1/chat/completions", "model": "qwen3"}


def test_show_reports_each_role_state(cfg, monkeypatch):
    text = M.run("")
    assert "architect  [needs key]" in text and "export DEEPSEEK_API_KEY" in text
    assert "gate       [not set]" in text and "claude-cli" in text
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    assert "architect  [ready]" in M.run("")
    M.run("use custom --url http://127.0.0.1:9/v1/chat/completions --model m --slot auditor")
    M.write_slots(cfg, {"builder": {"mode": "command", "command": ["no-such-cli-xyz"], "timeout": 5}})
    shown = M.run("show")
    assert "auditor    [ready] m @ http://127.0.0.1:9" in shown
    assert "builder    [CLI missing]" in shown and "install `no-such-cli-xyz`" in shown


def test_replace_slots_appends_new_tables_and_quotes_values():
    text = '[zhiyi]\nlang = "en"\n'
    out = M.replace_slots(text, {"gate": M.render_slot("gate", {"command": ["a\"b", ""], "timeout": 5})})
    assert tomllib.loads(out)["models"]["gate"] == {"command": ['a"b', ""], "timeout": 5}
    assert out.startswith('[zhiyi]\nlang = "en"\n\n[models.gate]')


def test_first_setup_creates_the_file(tmp_path, monkeypatch):
    target = tmp_path / "new" / "zhiyi.toml"
    monkeypatch.delenv("ZHIYI_CONFIG", raising=False)
    monkeypatch.setattr(M, "target_config_path", lambda: target)
    monkeypatch.setenv("ZHIYI_LANG", "en")
    out = M.run("use claude-cli")
    assert str(target) in out and "kept as" not in out
    data = tomllib.loads(target.read_text(encoding="utf-8"))
    assert data["zhiyi"]["mode"] == "cloud" and data["models"]["builder"]["mode"] == "command"


def test_cli_entry_point(cfg):
    done = subprocess.run([sys.executable, "-m", "zhiyi", "models", "use", "codex-cli", "--slot", "auditor"],
                          capture_output=True, text=True, cwd=REPO)
    assert done.returncode == 0, done.stderr
    assert _models(cfg)["auditor"]["command"][0] == "codex"
    listing = subprocess.run([sys.executable, "-m", "zhiyi", "--help"], capture_output=True, text=True, cwd=REPO).stdout
    assert "  models " in listing


# ---------------------------------------------------------------- no silent fallback to the author's proxy

def test_no_slot_stops_with_a_pointer_instead_of_calling_a_local_proxy(cfg, monkeypatch):
    from zhiyi.pipeline import architect_direct, builder_direct
    cfg.write_text('[zhiyi]\nmode = "cloud"\n', encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")   # a key alone is not a model
    for var in ("JUDGE1_ARCH_BACKEND", "JUDGE1_DIRECT_BACKEND"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(ValueError, match=r"No architect model is set.*zhiyi models use <preset> --slot architect"):
        architect_direct._backend_cfg()
    with pytest.raises(ValueError, match=r"No builder model is set.*--slot builder"):
        builder_direct._endpoint("deepseek", {}, "")
    # explicit built-in backends and local presets still work as before
    monkeypatch.setenv("JUDGE1_ARCH_BACKEND", "deepseek")
    assert architect_direct._backend_cfg()[0].startswith("http://127.0.0.1:8789")
    assert builder_direct._endpoint("deepseek", {}, "deepseek")[0].startswith("http://127.0.0.1:8789")
    assert builder_direct._endpoint("gemma4", {}, "")[0].startswith("http://127.0.0.1:8019")
    # a configured slot wins
    slot = {"url": "https://api.example.com/v1/chat/completions", "model": "m", "api_key_env": "DEEPSEEK_API_KEY"}
    assert builder_direct._endpoint("deepseek", slot, "") == ("https://api.example.com/v1/chat/completions", "m", "sk-test")


def test_doctor_and_board_need_a_model_not_just_a_key(cfg, monkeypatch, tmp_path):
    from zhiyi import doctor, status_io
    cfg.write_text(f'[zhiyi]\nmode = "cloud"\ndata_dir = "{tmp_path}"\n', encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    checks = {c["name"]: c for c in doctor.run_doctor([])["checks"]}
    for role in ("architect", "builder"):
        assert checks[f"slot:{role}"]["status"] == "FAIL" and "zhiyi models use" in checks[f"slot:{role}"]["fix"]
    assert len(status_io._model_issues()) == 2
    M.write_slots(cfg, {r: {"mode": "command", "command": [sys.executable], "timeout": 5} for r in ("architect", "builder")})
    checks = {c["name"]: c for c in doctor.run_doctor([])["checks"]}
    assert checks["slot:architect"]["status"] == "OK" and checks["slot:builder"]["status"] == "OK"
    assert status_io._model_issues() == []   # a CLI slot needs no API key


def test_zh_init_unit_uses_the_configured_builder(tmp_path, monkeypatch):
    from zhiyi import init_product
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    unit = tmp_path / "prod" / "py工作" / "core_unit"
    init_product.init_unit(str(unit))
    mode = next(p for p in (unit / "模式.txt", unit / "mode.txt") if p.exists()).read_text(encoding="utf-8")
    assert "writer: deepseek" in mode and "gemma4" not in mode


# ---------------------------------------------------------------- a different provider per role in one line

def test_per_role_form_sets_each_role_in_one_write(cfg, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    out = M.run("use architect=deepseek builder=ollama:qwen3:8b auditor=gemini-cli gate=openai:some-model")
    assert "architect  -> deepseek" in out and "builder    -> ollama (qwen3:8b)" in out
    assert "Still to do: export OPENAI_API_KEY" in out and "DEEPSEEK" not in out.split("Still to do")[1]
    models = _models(cfg)
    assert models["architect"]["url"].startswith("https://api.deepseek.com")
    assert models["builder"]["model"] == "qwen3:8b" and models["builder"]["url"].startswith("http://127.0.0.1:11434")
    assert models["auditor"]["command"][0] == "gemini"
    assert models["gate"]["model"] == "some-model"
    assert "# Subscription CLI Mode" in cfg.read_text(encoding="utf-8")


def test_per_role_form_checks_everything_before_writing(cfg):
    before = cfg.read_text(encoding="utf-8")
    for bad, match in [
        ("use architect=claude-cli builder=openai", "needs --model"),     # one bad role -> nothing written
        ("use architect=claude-cli architect=deepseek", "given twice"),
        ("use planner=claude-cli", "Unknown role"),
        ("use architect,builder=claude-cli", "One role per item"),
        ("use =claude-cli", "role=preset"),
        ("use architect=", "role=preset"),
        ("use architect=claude-cli --slot gate", "role=preset"),
        ("use architect=nosuch", "Unknown preset"),
    ]:
        with pytest.raises(ValueError, match=match):
            M.run(bad)
    assert cfg.read_text(encoding="utf-8") == before


def test_a_slot_that_names_its_key_never_gets_another_providers_key(monkeypatch, tmp_path):
    from zhiyi import config
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-deepseek")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ZHIYI_GATE_API_KEY", raising=False)
    assert config.resolve_api_key({"api_key_env": "OPENAI_API_KEY"}, "gate") == ""
    assert config.resolve_api_key({}, "gate") == "sk-deepseek"            # no key named: old shared fallback
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
    assert config.resolve_api_key({"api_key_env": "OPENAI_API_KEY"}, "gate") == "sk-openai"


# ---------------------------------------------------------------- doctor checks what the pipeline reads

def test_doctor_checks_gate_not_scout_and_gate_is_optional(cfg, monkeypatch, tmp_path):
    from zhiyi import doctor
    from zhiyi.sandbox import backend as sandbox_backend
    monkeypatch.setattr(sandbox_backend, "probe", lambda **_kw: sandbox_backend.SandboxStatus(backend="bwrap", supported_platform=True, available=True, doctor_status="OK", capabilities={"network_deny": True, "write_lock": True, "home_hide": True, "pid_isolation": True, "memory_limit": True}, binary="/usr/bin/bwrap", reason=None, detail_en="bwrap (/usr/bin/bwrap)", detail_zh="bwrap (/usr/bin/bwrap)", fix_en="", fix_zh=""))
    cfg.write_text(f'[zhiyi]\nmode = "cloud"\ndata_dir = "{tmp_path}"\n', encoding="utf-8")
    M.write_slots(cfg, {r: {"mode": "command", "command": [sys.executable], "timeout": 5} for r in M.ROLES})
    report = doctor.run_doctor([])
    checks = {c["name"]: c for c in report["checks"]}
    assert "slot:scout" not in checks
    assert checks["slot:gate"]["status"] == "INFO" and "--slot gate" in checks["slot:gate"]["fix"]   # optional, and a valid hint
    assert M.pick_roles("gate") == ["gate"]                                                         # the hint works
    assert report["ok"] is True


def test_doctor_warns_when_node_is_too_old_for_typescript(monkeypatch):
    from zhiyi import doctor
    monkeypatch.setenv("ZHIYI_LANG", "en")
    monkeypatch.setattr(doctor.shutil, "which", lambda tool: f"/usr/bin/{tool}")   # every tool present
    monkeypatch.setattr(doctor, "_node_major", lambda: 22)
    check = doctor._language_tools_check("en")
    assert check["status"] == "WARN" and "Node 24+ for TypeScript (found v22)" in check["detail"]
    monkeypatch.setattr(doctor, "_node_major", lambda: 24)
    assert doctor._language_tools_check("en")["status"] == "OK"
    monkeypatch.setattr(doctor, "_node_major", lambda: None)   # no node: reported as missing by the tool list instead
    assert doctor._language_tools_check("en")["status"] == "OK"


def test_doctor_fails_when_bwrap_cannot_start_a_sandbox(monkeypatch):
    from zhiyi import doctor
    from zhiyi.sandbox import backend as sandbox_backend
    monkeypatch.setattr(sandbox_backend.sys, "platform", "linux")
    monkeypatch.setattr(sandbox_backend.shutil, "which", lambda tool: "/usr/bin/bwrap")
    monkeypatch.setattr(sandbox_backend, "_probe_binary", lambda _cmd: "bwrap: setting up uid map: Permission denied")
    try:
        check = doctor._sandbox_check("en")
        assert check["status"] == "FAIL" and "Permission denied" in check["detail"]
        assert "--cap-add=SYS_ADMIN" in doctor._sandbox_check("zh")["fix"]   # both languages name the container fix
        monkeypatch.setattr(sandbox_backend, "_probe_binary", lambda _cmd: None)
        assert doctor._sandbox_check("en")["status"] == "OK"
    finally:
        sandbox_backend.reset_probe_cache()
