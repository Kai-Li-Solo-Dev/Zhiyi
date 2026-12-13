"""zhiyi/models.py: `zhiyi models`, see and switch which model each pipeline role uses.

Every role (architect, auditor, builder, and the optional gate) is a `[models.<role>]` table in zhiyi.toml.
Writing those by hand is the part people get wrong, so this module offers named presets:

    zhiyi models                                   # what each role uses now, and whether it is ready
    zhiyi models use claude-cli                    # all roles -> `claude -p` (no API key)
    zhiyi models use openai --model <name>         # all roles -> an OpenAI-compatible API
    zhiyi models use ollama --model qwen3 --slot builder   # only the Builder -> a local model

The file is edited in place: only the `[models.<role>]` tables being switched are replaced, everything
else (comments included) is kept, and the old file is kept as zhiyi.toml.bak.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import tomllib
from pathlib import Path
from typing import Any

from zhiyi import command_backend
from zhiyi import config as zhiyi_config

# The roles the pipeline actually reads. `gate` (the Overall Auditor) is optional and only switched when asked.
ROLES = ("architect", "auditor", "builder")
OPTIONAL_ROLES = ("gate",)
ALL_ROLES = ROLES + OPTIONAL_ROLES

# kind "command": a subscription CLI run with stdin -> stdout in an empty temp dir, tools off.
# kind "api": an OpenAI-compatible /chat/completions endpoint. model None = the user must pass --model.
PRESETS: dict[str, dict[str, Any]] = {
    "claude-cli": {"kind": "command", "command": ["claude", "-p", "--tools", "", "--setting-sources", "project"],
                   "about": ("Claude Code CLI (`claude -p`), no API key", "Claude Code CLI（`claude -p`），不需 API Key")},
    "codex-cli": {"kind": "command", "command": ["codex", "exec", "--sandbox", "read-only", "-a", "never", "-"],
                  "about": ("OpenAI Codex CLI, no API key", "OpenAI Codex CLI，不需 API Key")},
    "gemini-cli": {"kind": "command", "command": ["gemini", "-p", "", "--approval-mode", "plan"],
                   "about": ("Google Gemini CLI, no API key", "Google Gemini CLI，不需 API Key")},
    "deepseek": {"kind": "api", "url": "https://api.deepseek.com/v1/chat/completions", "model": "deepseek-chat",
                 "key_env": "DEEPSEEK_API_KEY", "about": ("DeepSeek API", "DeepSeek API")},
    "openai": {"kind": "api", "url": "https://api.openai.com/v1/chat/completions", "model": None,
               "key_env": "OPENAI_API_KEY", "about": ("OpenAI API (needs --model)", "OpenAI API（需加 --model）")},
    "gemini": {"kind": "api", "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               "model": None, "key_env": "GEMINI_API_KEY",
               "about": ("Google Gemini API (needs --model)", "Google Gemini API（需加 --model）")},
    "xai": {"kind": "api", "url": "https://api.x.ai/v1/chat/completions", "model": None, "key_env": "XAI_API_KEY",
            "about": ("xAI Grok API (needs --model)", "xAI Grok API（需加 --model）")},
    "openrouter": {"kind": "api", "url": "https://openrouter.ai/api/v1/chat/completions", "model": None,
                   "key_env": "OPENROUTER_API_KEY",
                   "about": ("OpenRouter, any hosted model (needs --model)", "OpenRouter，可選各家模型（需加 --model）")},
    "ollama": {"kind": "api", "url": "http://127.0.0.1:11434/v1/chat/completions", "model": None, "key_env": "",
               "about": ("Local Ollama (needs --model)", "本機 Ollama（需加 --model）")},
    "custom": {"kind": "api", "url": None, "model": None, "key_env": "",
               "about": ("Any OpenAI-compatible endpoint (needs --url and --model)",
                         "任何 OpenAI 相容端點（需加 --url 與 --model）")},
}

COMMAND_TIMEOUT_S = 300   # an Architect call through a CLI can take minutes; 180 cut some off
_HEADER_RE = re.compile(r"^\s*\[")
_SLOT_HEADER_RE = re.compile(r"^\s*\[\s*models\s*\.\s*([A-Za-z0-9_]+)\s*\]\s*(#.*)?$")


def _m(en: str, zh: str) -> str:
    return zhiyi_config.msg(en, zh)


# ---------------------------------------------------------------- building a slot from a preset

def parse_use_args(parts: list[str]) -> dict[str, Any]:
    """`use <preset> [--model M] [--url U] [--key-env VAR] [--slot a,b] [--timeout S]` -> options dict."""
    if not parts:
        raise ValueError(_m("Which preset? e.g. `zhiyi models use claude-cli` (run `zhiyi models` for the list)",
                            "要用哪個預設？例如 `zhiyi models use claude-cli`（執行 `zhiyi models` 看清單）"))
    opts: dict[str, Any] = {"preset": parts[0].strip().lower()}
    flags = {"--model": "model", "--url": "url", "--key-env": "key_env", "--slot": "slot", "--timeout": "timeout"}
    rest = parts[1:]
    for i in range(0, len(rest), 2):
        key = flags.get(rest[i])
        if key is None or i + 1 >= len(rest):
            raise ValueError(_m(f"Unknown or incomplete option: {rest[i]} (options: {', '.join(flags)})",
                                f"看不懂的選項或缺值：{rest[i]}（可用：{', '.join(flags)}）"))
        opts[key] = rest[i + 1]
    return opts


def pick_roles(raw: str | None) -> list[str]:
    """`--slot architect,builder` -> those roles; `all` -> all four including gate; empty -> the three pipeline roles."""
    if not raw:
        return list(ROLES)
    if raw.strip().lower() == "all":
        return list(ALL_ROLES)
    names = [s.strip().lower() for s in raw.split(",") if s.strip()]
    bad = [n for n in names if n not in ALL_ROLES]
    if bad or not names:
        raise ValueError(_m(f"Unknown role: {', '.join(bad) or raw!r} (choose from: {', '.join(ALL_ROLES)}, all)",
                            f"沒有這個角色：{', '.join(bad) or raw!r}（可選：{', '.join(ALL_ROLES)}、all）"))
    return names


def _command_slot(preset: dict[str, Any], opts: dict[str, Any]) -> dict[str, Any]:
    timeout = opts.get("timeout") or COMMAND_TIMEOUT_S
    if not str(timeout).isdigit() or int(timeout) <= 0:
        raise ValueError(_m(f"--timeout must be a positive number of seconds, got {timeout!r}",
                            f"--timeout 必須是正整數秒數，收到 {timeout!r}"))
    return {"mode": "command", "command": list(preset["command"]), "timeout": int(timeout)}


def _api_slot(name: str, preset: dict[str, Any], opts: dict[str, Any]) -> dict[str, Any]:
    url = opts.get("url") or preset["url"]
    model = opts.get("model") or preset["model"]
    if not url or not model:
        need = " and ".join(f for f, v in (("--url", url), ("--model", model)) if not v)
        raise ValueError(_m(f"Preset {name} needs {need}, e.g. zhiyi models use {name} --model <model-name>",
                            f"預設 {name} 需要 {need}，例如 zhiyi models use {name} --model <模型名>"))
    slot: dict[str, Any] = {"mode": "cloud", "url": zhiyi_config.validate_http_url(url, "--url"), "model": model}
    key_env = opts.get("key_env", preset["key_env"])
    if key_env:
        slot["api_key_env"] = key_env
    return slot


def build_slot(opts: dict[str, Any]) -> dict[str, Any]:
    """The `[models.<role>]` table for a preset plus the user's options. Fail-closed on unknown presets."""
    name = opts["preset"]
    preset = PRESETS.get(name)
    if preset is None:
        raise ValueError(_m(f"Unknown preset: {name} (choose from: {', '.join(PRESETS)})",
                            f"沒有這個預設：{name}（可選：{', '.join(PRESETS)}）"))
    if preset["kind"] == "command":
        return _command_slot(preset, opts)
    return _api_slot(name, preset, opts)


# ---------------------------------------------------------------- writing zhiyi.toml

def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_slot(role: str, slot: dict[str, Any]) -> list[str]:
    """One `[models.<role>]` table as TOML lines, ending with a blank line."""
    return [f"[models.{role}]"] + [f"{k} = {_toml_value(v)}" for k, v in slot.items()] + [""]


def replace_slots(text: str, blocks: dict[str, list[str]]) -> str:
    """Put each new `[models.<role>]` table where the old one was (or at the end); keep every other line."""
    out: list[str] = []
    skipping = False
    done: set[str] = set()
    for line in text.splitlines():
        header = _SLOT_HEADER_RE.match(line)
        if header and header.group(1) in blocks:
            out.extend(blocks[header.group(1)])
            done.add(header.group(1))
            skipping = True
            continue
        if skipping and _HEADER_RE.match(line):
            skipping = False
        if not skipping or line.lstrip().startswith("#"):   # comments in a replaced table stay, values go
            out.append(line)
    for role, block in blocks.items():
        if role not in done:
            out.extend(([""] if out and out[-1].strip() else []) + block)
    return "\n".join(out).rstrip("\n") + "\n"


def target_config_path() -> Path:
    """The zhiyi.toml zhiyi reads now, or ~/.config/zhiyi/zhiyi.toml for a first setup."""
    return Path(zhiyi_config.find_config_path() or zhiyi_config.DEFAULT_USER_CONFIG).expanduser()


def write_slots(cfg_path: Path, slots: dict[str, dict[str, Any]]) -> Path | None:
    """Write the tables, check the result still parses, keep a .bak. Returns the backup path (None if new)."""
    old = cfg_path.read_text(encoding="utf-8") if cfg_path.is_file() else '[zhiyi]\nmode = "cloud"\n'
    new = replace_slots(old, {role: render_slot(role, slot) for role, slot in slots.items()})
    try:
        tomllib.loads(new)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(_m(f"[ENV] Not written: the result would not be valid TOML ({exc}). {cfg_path} is unchanged.",
                            f"[ENV] 沒有寫入：改完會變成無效的 TOML（{exc}）。{cfg_path} 未變動。")) from exc
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if cfg_path.is_file():
        backup = cfg_path.with_name(cfg_path.name + ".bak")
        shutil.copyfile(cfg_path, backup)
    tmp = cfg_path.with_name(cfg_path.name + ".tmp")
    tmp.write_text(new, encoding="utf-8")
    os.replace(tmp, cfg_path)
    return backup


# ---------------------------------------------------------------- telling the person where they stand

def slot_status(role: str, slot: dict[str, Any]) -> tuple[str, str, str]:
    """(state, what it uses, what to do). state: ready / needs-key / missing-cli / not-set."""
    if command_backend.is_command_slot(slot):
        cmd = slot.get("command") if isinstance(slot.get("command"), list) else []
        exe = cmd[0] if cmd else ""
        shown = "command: " + shlex.join(cmd)
        if exe and shutil.which(exe):
            return "ready", shown, ""
        return "missing-cli", shown, _m(f"install `{exe}` or pick another preset", f"請安裝 `{exe}` 或改用其他預設")
    url = str(slot.get("url") or "").strip()
    if not url:
        return "not-set", "-", _m("zhiyi models use <preset>", "zhiyi models use <預設>")
    shown = f"{slot.get('model') or '?'} @ {url}"
    if zhiyi_config.resolve_api_key(slot, role) or not slot.get("api_key_env"):
        return "ready", shown, ""
    key_env = slot["api_key_env"]
    return "needs-key", shown, _m(f"export {key_env}=<your key>", f"export {key_env}=<你的 key>")


def _state_label(state: str) -> str:
    labels = {"ready": ("ready", "可用"), "needs-key": ("needs key", "缺 key"),
              "missing-cli": ("CLI missing", "缺 CLI"), "not-set": ("not set", "未設定")}
    en, zh = labels[state]
    return _m(en, zh)


def show() -> str:
    """`zhiyi models` with no arguments: each role, the presets, and how to switch."""
    cfg_path = zhiyi_config.find_config_path()
    lines = [_m(f"Config: {cfg_path or 'none yet (will be created at ' + str(target_config_path()) + ')'}",
                f"設定檔：{cfg_path or '尚未建立（會建在 ' + str(target_config_path()) + '）'}"), ""]
    lines.append(_m("Roles:", "角色："))
    for role in ALL_ROLES:
        state, shown, todo = slot_status(role, zhiyi_config.get_slot(role))
        optional = _m(" (optional)", "（選用）") if role in OPTIONAL_ROLES else ""
        lines.append(f"  {role:<10} [{_state_label(state)}] {shown}{optional}" + (f"  -> {todo}" if todo else ""))
    lines += ["", _m("Presets:", "可用預設：")]
    for name, preset in PRESETS.items():
        lines.append(f"  {name:<11} {_m(*preset['about'])}")
    lines += ["", _m("Switch all pipeline roles (architect, auditor, builder; add --slot all to include gate):",
                     "一次切換全部產線角色（architect、auditor、builder；加 --slot all 連 gate 一起設）："),
              "  zhiyi models use claude-cli                                  # all Claude (subscription CLI)",
              "  zhiyi models use gemini-cli                                  # all Gemini (subscription CLI)",
              "  zhiyi models use xai --model <grok-model>                    # all Grok (XAI_API_KEY)",
              "  zhiyi models use gemini --model <gemini-model>               # all Gemini API (GEMINI_API_KEY)",
              "  zhiyi models use openrouter --model <provider/model>         # any cloud model via OpenRouter",
              "  zhiyi models use openai --model <model-name>                 # all OpenAI (OPENAI_API_KEY)",
              "  zhiyi models use custom --url <https://.../v1/chat/completions> --model <name> --key-env MY_KEY",
              "",
              _m("Switch one role or mix providers:", "切換單一角色或各角色混搭："),
              "  zhiyi models use ollama --model <model-name> --slot builder",
              "  zhiyi models use architect=deepseek builder=ollama:<model> auditor=gemini-cli gate=claude-cli"]
    return "\n".join(lines)


def parse_assignments(parts: list[str]) -> dict[str, dict[str, Any]]:
    """`architect=deepseek builder=ollama:qwen3 ...` -> {role: options}. The model goes after the first colon
    (preset names have none, so `ollama:qwen3:8b` is preset ollama, model qwen3:8b)."""
    plan: dict[str, dict[str, Any]] = {}
    for item in parts:
        role, sep, value = item.partition("=")
        preset, _, model = value.partition(":")
        if not sep or not role.strip() or not preset.strip() or item.startswith("--"):
            raise ValueError(_m(f"Expected role=preset[:model], got {item!r}. For --url / --key-env use the one-role form: "
                                f"zhiyi models use <preset> --url ... --slot <role>",
                                f"格式應為 角色=預設[:模型]，收到 {item!r}。要用 --url / --key-env 請用單一角色寫法："
                                f"zhiyi models use <預設> --url ... --slot <角色>"))
        roles = pick_roles(role)   # validates the name
        if len(roles) != 1:
            raise ValueError(_m(f"One role per item: {item!r}", f"每一項只能一個角色：{item!r}"))
        role = roles[0]
        if role in plan:
            raise ValueError(_m(f"{role} is given twice", f"{role} 重複指定了兩次"))
        plan[role] = {"preset": preset.strip().lower(), **({"model": model} if model else {})}
    return plan


def _plan(parts: list[str]) -> dict[str, dict[str, Any]]:
    """Which roles get which options: the per-role form, or one preset for --slot (default: the three roles)."""
    if parts and "=" in parts[0]:
        return parse_assignments(parts)
    opts = parse_use_args(parts)
    return {role: opts for role in pick_roles(opts.get("slot"))}


def _report(plan: dict[str, dict[str, Any]], slots: dict[str, dict[str, Any]]) -> list[str]:
    presets = {o["preset"] for o in plan.values()}
    if len(presets) == 1:
        name = presets.pop()
        lines = [_m(f"Set {', '.join(plan)} -> {name}.", f"已將 {', '.join(plan)} 設為 {name}。")]
    else:
        lines = [_m("Set:", "已設定：")] + [f"  {role:<10} -> {o['preset']}" + (f" ({o['model']})" if o.get("model") else "")
                                             for role, o in plan.items()]
    todos = []
    for role, slot in slots.items():
        state, _, todo = slot_status(role, slot)
        if state != "ready" and todo not in todos:
            todos.append(todo)
    lines += [_m(f"Still to do: {t}", f"還差一步：{t}") for t in todos]
    if "builder" in plan:
        lines.append(_m("Units whose mode.txt says `writer: deepseek` or `writer: config` use this Builder.",
                        "mode.txt 寫 `writer: deepseek` 或 `writer: config` 的單元會用這個 Builder。"))
    return lines


def use(parts: list[str]) -> str:
    """`zhiyi models use ...`: check every role's preset first, then write them all at once."""
    plan = _plan(parts)
    slots = {role: build_slot(opts) for role, opts in plan.items()}
    cfg_path = target_config_path()
    backup = write_slots(cfg_path, slots)
    lines = _report(plan, slots)
    lines.append(_m(f"Saved to: {cfg_path}", f"已寫入：{cfg_path}"))
    if backup:
        lines.append(_m(f"Previous file kept as: {backup}", f"舊檔保留為：{backup}"))
    lines.append(_m("Check with: zhiyi doctor", "檢查：zhiyi doctor"))
    return "\n".join(lines)


def run(raw: str) -> str:
    """Entry for the CLI / MCP tool: '' -> show, 'use ...' -> use."""
    parts = shlex.split(raw or "")
    if not parts or parts[0] in ("list", "show"):
        return show()
    if parts[0] == "use":
        return use(parts[1:])
    raise ValueError(_m(f"Unknown subcommand: {parts[0]} (use: `zhiyi models` or `zhiyi models use <preset>`)",
                        f"看不懂的子指令：{parts[0]}（用法：`zhiyi models` 或 `zhiyi models use <預設>`）"))
