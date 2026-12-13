"""zhiyi_rules.py：專案紀律規則管理（`zhiyi rules` / `zhiyi rules set` / `zhiyi rules reset`）。

設計原則：
1. 規則寫在專案根目錄 `<repo>/zhiyi.toml` 的 `[guard]` 區塊，進 Git 版本控制，透明可審計。
2. 三層通用嚴格度：
   - strict        (零寬限：動第 1 次就必驗，對應 Core)
   - guarded_limit (熔斷門檻：未驗證修改超過 N 次即 [BLOCK]，原廠預設 3，對應 Add-on)
   - shell         (薄 I/O 外殼路徑)
   - sandbox       (自由區：Prototype / 一次性腳本，不管，但 zhiyi.toml 永不被忽略)
3. 一鍵回復原廠設定（`zhiyi rules reset`）：把 `[guard]` 還原為 Factory 預設值，不動其他區塊。
"""
from __future__ import annotations

import json
import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any


from zhiyi import config as zhiyi_config  # noqa: E402

FACTORY_GUARD = {
    "strict": [],
    "shell": [],
    "sandbox": [],
    "guarded_limit": 3,
}

VALID_KEYS = ("strict", "shell", "sandbox", "guarded_limit")


def _t(lang: str, en: str, zh: str) -> str:
    return zh if lang == "zh-TW" else en


def _git_config_all(repo: Path, key: str) -> list[str]:
    if not (repo / ".git").exists():
        return []
    res = subprocess.run(
        ["git", "-C", str(repo), "config", "--get-all", key],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        return []
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def _dedup(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        if item and item not in out:
            out.append(item)
    return out


def _read_repo_guard(repo: Path) -> dict[str, Any]:
    cfg_path = repo / "zhiyi.toml"
    if not cfg_path.is_file():
        return {}
    try:
        raw = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception as exc:
        lang = zhiyi_config.get_lang()
        raise ValueError(_t(lang, f"[GUARD] Failed to parse {cfg_path}: {exc}", f"[GUARD] 無法解析 {cfg_path}：{exc}")) from exc
    sec = raw.get("guard")
    return sec if isinstance(sec, dict) else {}


def inspect_rules(repo_str: str | None = None) -> dict[str, Any]:
    """讀取專案生效的紀律層級規則，並判斷是否為 Factory（原廠預設）或 Custom（已自訂）。"""
    repo = Path(repo_str).expanduser().resolve() if repo_str else Path.cwd().resolve()
    sec = _read_repo_guard(repo)
    strict = _dedup(_git_config_all(repo, "productGuard.core") + [str(x).strip() for x in (sec.get("strict") or [])])
    shell = _dedup(_git_config_all(repo, "productGuard.shell") + [str(x).strip() for x in (sec.get("shell") or [])])
    sandbox = _dedup(_git_config_all(repo, "productGuard.ignore") + [str(x).strip() for x in (sec.get("sandbox") or [])])
    limit = sec.get("guarded_limit", FACTORY_GUARD["guarded_limit"])
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        lang = zhiyi_config.get_lang()
        raise ValueError(_t(lang, f"[GUARD] guarded_limit must be an integer >= 1, got: {limit!r}", f"[GUARD] guarded_limit 必須是 >= 1 的整數：{limit!r}"))

    is_factory = (
        strict == FACTORY_GUARD["strict"]
        and shell == FACTORY_GUARD["shell"]
        and sandbox == FACTORY_GUARD["sandbox"]
        and limit == FACTORY_GUARD["guarded_limit"]
    )
    return {
        "repo": str(repo),
        "config_path": str(repo / "zhiyi.toml"),
        "profile": "factory" if is_factory else "custom",
        "strict": strict,
        "guarded_limit": limit,
        "shell": shell,
        "sandbox": sandbox,
    }


def _render_guard_block(strict: list[str], shell: list[str], sandbox: list[str], guarded_limit: int) -> str:
    def _arr(items: list[str]) -> str:
        return "[" + ", ".join(json.dumps(x, ensure_ascii=False) for x in items) + "]"

    return (
        "[guard]\n"
        f"strict = {_arr(strict)}\n"
        f"guarded_limit = {int(guarded_limit)}\n"
        f"shell = {_arr(shell)}\n"
        f"sandbox = {_arr(sandbox)}\n"
    )


def _write_guard_block(repo: Path, strict: list[str], shell: list[str], sandbox: list[str], guarded_limit: int) -> Path:
    cfg_path = repo / "zhiyi.toml"
    block = _render_guard_block(strict, shell, sandbox, guarded_limit)
    if cfg_path.is_file():
        text = cfg_path.read_text(encoding="utf-8")
        # 替換既有 [guard] 區段（到下一個 [section] 或檔尾），保留其他區段原樣
        pat = re.compile(r"(?ms)^\[guard\]\s*\n.*?(?=^\[|\Z)")
        if pat.search(text):
            new_text = pat.sub(block + "\n", text, count=1).rstrip() + "\n"
        else:
            new_text = text.rstrip() + "\n\n" + block
    else:
        new_text = block
    cfg_path.write_text(new_text, encoding="utf-8")
    return cfg_path


def set_rule(key: str, value: str, repo_str: str | None = None) -> dict[str, Any]:
    """設定單一規則（strict / shell / sandbox / guarded_limit）並寫入 <repo>/zhiyi.toml。"""
    lang = zhiyi_config.get_lang()
    k = key.strip().lower()
    if k not in VALID_KEYS:
        raise ValueError(_t(
            lang,
            f"[GUARD] Unknown rule key: {key!r}. Valid keys: {', '.join(VALID_KEYS)}",
            f"[GUARD] 不支援的規則欄位：{key!r}（可選：{', '.join(VALID_KEYS)}）",
        ))
    repo = Path(repo_str).expanduser().resolve() if repo_str else Path.cwd().resolve()
    sec = _read_repo_guard(repo)
    strict = [str(x).strip() for x in (sec.get("strict") or []) if str(x).strip()]
    shell = [str(x).strip() for x in (sec.get("shell") or []) if str(x).strip()]
    sandbox = [str(x).strip() for x in (sec.get("sandbox") or []) if str(x).strip()]
    limit = int(sec.get("guarded_limit", FACTORY_GUARD["guarded_limit"]))

    if k == "guarded_limit":
        try:
            parsed = int(value.strip())
        except ValueError as exc:
            raise ValueError(_t(lang, f"[GUARD] guarded_limit must be an integer >= 1: {value!r}", f"[GUARD] guarded_limit 必須是 >= 1 的整數：{value!r}")) from exc
        if parsed < 1:
            raise ValueError(_t(lang, f"[GUARD] guarded_limit must be >= 1: {parsed}", f"[GUARD] guarded_limit 必須 >= 1：{parsed}"))
        limit = parsed
    else:
        items = _dedup([x.strip() for x in value.split(",") if x.strip()]) if value.strip() else []
        if k == "sandbox" and any(x == "zhiyi.toml" for x in items):
            raise ValueError(_t(lang, "[GUARD] zhiyi.toml cannot be placed in sandbox", "[GUARD] zhiyi.toml 不可放進 sandbox 忽略清單"))
        if k == "strict":
            strict = items
        elif k == "shell":
            shell = items
        elif k == "sandbox":
            sandbox = items

    _write_guard_block(repo, strict, shell, sandbox, limit)
    return inspect_rules(str(repo))


def reset_rules(repo_str: str | None = None) -> dict[str, Any]:
    """一鍵回復原廠預設（Factory Reset）：重設 [guard] 並清除 repo 本機 productGuard.* git config。"""
    repo = Path(repo_str).expanduser().resolve() if repo_str else Path.cwd().resolve()
    _write_guard_block(
        repo,
        list(FACTORY_GUARD["strict"]),
        list(FACTORY_GUARD["shell"]),
        list(FACTORY_GUARD["sandbox"]),
        int(FACTORY_GUARD["guarded_limit"]),
    )
    if (repo / ".git").exists():
        for gkey in ("productGuard.core", "productGuard.shell", "productGuard.ignore"):
            subprocess.run(["git", "-C", str(repo), "config", "--local", "--unset-all", gkey], capture_output=True)
    return inspect_rules(str(repo))


def format_rules(data: dict[str, Any]) -> str:
    lang = zhiyi_config.get_lang()
    profile_badge = "FACTORY" if data["profile"] == "factory" else "CUSTOM"
    if lang == "zh-TW":
        lines = [
            f"Zhiyi 紀律規則 — {Path(data['repo']).name} [{profile_badge}]",
            f"  設定檔          : {data['config_path']}",
            f"  strict  (零寬限): {', '.join(data['strict']) or '(無)'}",
            f"  guarded (熔斷)  : 未驗證修改超過 {data['guarded_limit']} 次即 [BLOCK]",
            f"  shell   (薄外殼): {', '.join(data['shell']) or '(無)'}",
            f"  sandbox (自由區): {', '.join(data['sandbox']) or '(僅內建摘要忽略)'}",
            "  調整範例        : zhiyi rules set strict 'core/*.py' | zhiyi rules set guarded_limit 2",
            "  回復原廠預設    : zhiyi rules reset",
        ]
    else:
        lines = [
            f"Zhiyi Guard Rules — {Path(data['repo']).name} [{profile_badge}]",
            f"  config          : {data['config_path']}",
            f"  strict  (0-tol) : {', '.join(data['strict']) or '(none)'}",
            f"  guarded (limit) : [BLOCK] after > {data['guarded_limit']} unverified edit(s)",
            f"  shell   (thin)  : {', '.join(data['shell']) or '(none)'}",
            f"  sandbox (free)  : {', '.join(data['sandbox']) or '(built-in notes only)'}",
            "  customize       : zhiyi rules set strict 'core/*.py' | zhiyi rules set guarded_limit 2",
            "  factory reset   : zhiyi rules reset",
        ]
    return "\n".join(lines)
