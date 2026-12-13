"""zhiyi_init.py：一鍵建立標準產品與單元骨架（`zhiyi init-product` / `zhiyi init-unit`）。

設計原則：
1. 冪等安全（Idempotent）：已存在的檔案絕不覆蓋，重跑只補齊缺漏項目。
2. 開箱即過 KP1：init-product + init-unit 建出的骨架直接符合 kp_prep.check_prep 檢查規範。
3. 自動安裝 product_guard Git hook，讓 zhiyi doctor 與看板即時呈現綠燈。
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
GUARD_PY = HERE / "guard" / "guard.py"


def _write_if_missing(path: Path, content: str, created: list[str], skipped: list[str]) -> None:
    if path.exists():
        skipped.append(path.name)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    created.append(path.name)


def _install_guard_hook(repo: Path) -> str:
    """安裝跨 Git 版本的 .git/hooks/reference-transaction product_guard hook。"""
    if not (repo / ".git").exists():
        try:
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True, capture_output=True, text=True)
        except Exception as exc:
            return f"git init failed ({exc})"
    hook_path = repo / ".git" / "hooks" / "reference-transaction"
    try:
        hook_path.parent.mkdir(parents=True, exist_ok=True)
        py_q = shlex.quote(sys.executable)
        guard_q = shlex.quote(str(GUARD_PY))
        script = f"#!/bin/sh\n# Zhiyi product_guard hook\nexec {py_q} {guard_q} hook \"$@\"\n"
        note = "installed (.git/hooks/reference-transaction)"
        if hook_path.exists():
            existing = hook_path.read_text(encoding="utf-8", errors="ignore")
            from zhiyi import status_io
            old_guard = status_io.hook_guard_path(existing)
            if old_guard is not None and old_guard.is_file() and old_guard.resolve() == GUARD_PY.resolve():
                os.chmod(hook_path, 0o755)
                return note
            if old_guard is not None:
                # an older Zhiyi hook: its guard.py moved or is gone (#15), so point it at the current one
                note = f"updated (.git/hooks/reference-transaction; was {old_guard})"
        hook_path.write_text(script, encoding="utf-8")
        os.chmod(hook_path, 0o755)
        return note
    except Exception as exc:
        return f"hook setup failed ({exc})"


def init_product(folder_str: str) -> dict[str, Any]:
    """初始化一個 Zhiyi 標準產品資料夾（依語系建立英文或中文骨架 + AGENTS.md + product_guard）。"""
    from zhiyi import config as zhiyi_config  # noqa: E402
    lang = zhiyi_config.get_lang()
    repo = Path(folder_str).expanduser().resolve()
    repo.mkdir(parents=True, exist_ok=True)

    created: list[str] = []
    skipped: list[str] = []

    if lang == "zh-TW":
        (repo / "py工作").mkdir(exist_ok=True)
        (repo / "舊摘要").mkdir(exist_ok=True)
        smap_name, accept_name, units_dir_name = "結構圖.md", "產品驗收.json", "py工作"
        smap_tpl = f"""# {repo.name} 結構圖

## 0. Usage
- **誰用／何時用**：<誰會跑這個工具、在什麼情境下用>
- **用什麼跑**：<指令／入口、輸入與輸出格式>
- **規模與上限**：<常見規模與最大輸入範圍>
- **重視順序**：1. <最重要> 2. <次要>
- **不做什麼（Out of scope）**：<刻意不處理的範圍>

## 1. 好的參考結構
- 參考對象：請填寫一個成熟同類產品的結構拆法（可用 `zhiyi skill structure-map` 產出；範本見 `zhiyi skill`）。

## 2. 現在的結構
- 新產品初始化，尚未建立實作程式碼。

## 3. 合我們需要的結構
- 核心純函式（放在 py工作/ 經 Zhiyi 管線產出）與薄 I/O 外殼分離。

## 3a. Deliberately accepted（刻意接受的邊界）
- <考慮過且在 Usage 內可被使用者看見、刻意不額外加規則的案例>

## 4. 拆成的單元
1. core_unit（語言：python｜依賴：無）：核心純函式單元（零外部 I/O）
"""
        accept_tpl = json.dumps(
            {"案例": f"{repo.name} 基本端到端驗收", "方式": "紙上", "預期": {"ok": True}, "交付": {"ok": True}},
            ensure_ascii=False, indent=2,
        ) + "\n"
        agents_tpl = f"""# AGENTS.md — {repo.name}

- **Maintainer 第一關（必讀 structure-map skill：執行 `zhiyi skill structure-map`，即 `skills/structure-map/SKILL.md`）**：在呼叫 `zhiyi architect` 前，必須先完成三件事並寫入 `結構圖.md`：(1) 實際研究一個成熟同類產品的分層結構與來源、(2) 列出目前結構、(3) 並排整理目標結構，並拿一筆真實輸入乾跑到每個入口函式顆粒度（確認自然落在 `<=25 行 / <=6 路數` 內）。保留範本佔位字將被 `zhiyi architect` 直接擋下。
- **Spec 只寫需要（WHAT），禁抄舊實作（HOW）**：`原話.md` 必須從真實需求與目標語言本身規則出發，禁止把舊程式的實作細節抄進規格。改寫既有行為時，改完 `原話.md` 先給 Human Owner 確認再跑 `zhiyi architect`。
- 本產品遵循 Zhiyi 工程紀律：所有 `py工作/<單元>/` 必須經由 `check-prep` → `architect` → `check-design` → `audit` → `build-unit` → `build` 產出，禁止直接手寫單元實作檔（即使你自己會寫也不能跳過產線，否則會繞過盲工人與複雜度門禁）。
- **FLAG 就是停（含重試上限）**：若 `zhiyi audit` 回傳 `FLAG`，必須立刻停下。標示 `[HUMAN_DECISION]` 或涉及規格範圍／矛盾的 FLAG **必須先問 Human Owner 拍板**；標示 `[AUTO_FIX]` 的設計／測資遺漏可用 `zhiyi architect <單元> --only <fn> "說明"` 局部修正後重跑 `zhiyi audit`。任何單一關卡連續重試 **最多 2 次**，超過必須停下來回報 Human Owner，禁止原地打轉或自行放行 `FLAG`。
- **Maintainer 逐條核對**：跑完 `zhiyi architect` 後，親自核對 `原話.md` 的每條編號需求（特別是迴圈終止條件、跨函式呼叫、邊界與四捨五入）是否都明確寫進 `設計.md` 與 `cases_*.json`。
- **規格模糊就問人**：遇到 `原話.md` 未定義清楚的邊界行為（例如月底日期夾緊、四捨五入、平手排序），停下來問 Human Owner，禁止自行猜測。
- 進度與環境檢查請執行 `zhiyi doctor` 與 `zhiyi status .`。
"""
    else:
        (repo / "units").mkdir(exist_ok=True)
        smap_name, accept_name, units_dir_name = "structure_map.md", "acceptance.json", "units"
        smap_tpl = f"""# {repo.name} Structure Map

## 0. Usage
- **Who / when**: <who uses this and in what situation>
- **With what**: <entry point, input/output format, environment>
- **Scale and bounds**: <typical and maximum input sizes / ranges>
- **What they value (ranked)**: 1. <top priority> 2. <second>
- **Out of scope**: <what this deliberately does not handle>

## 1. Reference Structure
- Reference: Describe a well-built peer product's layering (templates: `zhiyi skill`).

## 2. Current Structure
- Fresh project initialized; no implementation code yet.

## 3. Target Structure
- Separate pure core logic (under `units/`, produced via Zhiyi KP1-KP4) from thin I/O shell adapters.

## 3a. Deliberately accepted (wide on purpose)
- <Cases considered and accepted as-is because they stay visible within Usage and do not warrant extra rules>

## 4. Units
1. core_unit (lang: python | deps: none): Pure core logic unit (zero external I/O)
"""
        accept_tpl = json.dumps(
            {"case": f"{repo.name} baseline acceptance", "method": "dry_run", "expected": {"ok": True}, "actual": {"ok": True}},
            ensure_ascii=False, indent=2,
        ) + "\n"
        agents_tpl = f"""# AGENTS.md — {repo.name}

- **Maintainer Gate 0 (REQUIRED — read the structure-map skill: run `zhiyi skill structure-map`, i.e. `skills/structure-map/SKILL.md`)**: Before running `zhiyi architect`, complete all 3 steps in `structure_map.md`: (1) study a real, well-built peer product's layering and cite its source, (2) document the current structure, (3) align the target structure side-by-side and dry-run one real input down to entry-function granularity (confirming each function fits naturally under `<=25 lines, <=6 branches`). Unedited template placeholders are fail-closed blocked by `zhiyi architect`.
- **Spec = WHAT, Never Legacy HOW**: `spec.md` must state what is needed and the target language's real rules — NEVER copy legacy implementation steps into `spec.md`. When rewriting existing behavior, confirm `spec.md` with the Human Owner before running `zhiyi architect`.
- This repository follows Zhiyi engineering discipline: all `units/<unit>/` modules must go through `check-prep` -> `architect` -> `check-design` -> `audit` -> `build-unit` -> `build`. Never hand-write unit implementation files (even if you know how — hand-writing bypasses the blind Code Builder and AST simplicity gate).
- **FLAG Means Stop (with Retry Cap)**: If `zhiyi audit` returns `FLAG`, STOP immediately. Any `[HUMAN_DECISION]` FLAG (spec contradiction, ambiguity, or scope/policy change) **must be escalated to the Human Owner first**; `[AUTO_FIX]` omissions may be patched with `zhiyi architect <unit> --only <fn> "reason"` followed by `zhiyi audit`. **Hard retry cap: at most 2 automatic retries per gate** before stopping and escalating to the Human Owner. Never self-waive a `FLAG`.
- **Spec-to-Design Check**: After `zhiyi architect`, verify every numbered requirement in `spec.md` (especially loop termination conditions, helper reuse, rounding, and boundary rules) is explicitly written in `design.md` and exercised in `cases_*.json`.
- **Ask on Ambiguity**: If any requirement in `spec.md` is ambiguous (e.g., month-end clamping, rounding, tie-breakers), stop and ask the Human Owner instead of guessing.
- Check environment & progress with `zhiyi doctor` and `zhiyi status .`.
"""

    _write_if_missing(repo / smap_name, smap_tpl, created, skipped)
    _write_if_missing(repo / accept_name, accept_tpl, created, skipped)
    _write_if_missing(repo / "AGENTS.md", agents_tpl, created, skipped)

    hook_status = _install_guard_hook(repo)
    return {
        "ok": True,
        "repo": str(repo),
        "lang": lang,
        "smap_file": smap_name,
        "units_dir": units_dir_name,
        "created": created,
        "skipped": skipped,
        "guard_hook": hook_status,
    }


def init_unit(folder_str: str, language: str = "python") -> dict[str, Any]:
    """初始化一個標準單元資料夾（英文或中文骨架），開箱即過 KP1。"""
    from zhiyi import config as zhiyi_config  # noqa: E402
    lang = zhiyi_config.get_lang()
    unit = Path(folder_str).expanduser().resolve()
    unit.mkdir(parents=True, exist_ok=True)

    created: list[str] = []
    skipped: list[str] = []

    if lang == "zh-TW":
        (unit / "外面").mkdir(exist_ok=True)
        spec_name, mode_name = "原話.md", "模式.txt"
        words_tpl = f"""# {unit.name} 原話

## 原話與終點
- 請以白話描述本單元要解決的核心問題、目標與完成條件，無 外面/ 依賴。

## 要求
1. 合法輸入回傳標準化結構。
2. 無效輸入必須明確丟出 ValueError（Fail-Closed）。

## 範圍與邊界
- 只負責本單元純邏輯，不直接讀寫磁碟檔案或發送網路請求（I/O 留在外殼層）。
"""
        mode_tpl = (
            f"語言: {language}\n"
            "寫法: direct\n"
            "writer: deepseek\n"
            "結構圖: ../../結構圖.md\n"
        )
    else:
        (unit / "external").mkdir(exist_ok=True)
        spec_name, mode_name = "spec.md", "mode.txt"
        words_tpl = f"""# {unit.name} Specification

## Goal
- Describe the core problem, expected outputs, and completion criteria for this unit.

## Requirements
1. Valid inputs return a normalized data structure.
2. Invalid inputs must raise an explicit ValueError (Fail-Closed).

## Scope & Boundaries
- Pure logic only: no direct disk I/O or network calls (keep I/O in the thin shell).
"""
        mode_tpl = (
            f"language: {language}\n"
            "mode: direct\n"
            "writer: deepseek\n"
            "structure_map: ../../structure_map.md\n"
        )

    _write_if_missing(unit / spec_name, words_tpl, created, skipped)
    _write_if_missing(unit / mode_name, mode_tpl, created, skipped)

    if language == "python":
        _write_if_missing(unit / "import.txt", "from __future__ import annotations\n", created, skipped)
    elif language in ("typescript", "ts"):
        _write_if_missing(unit / "types.ts", "// Shared TypeScript types and constants (no function definitions).\n", created, skipped)
    elif language == "go":
        _write_if_missing(unit / "types.go", f"package {unit.name}\n\n// Shared Go types and imports (no function definitions).\n", created, skipped)

    return {
        "ok": True,
        "unit": str(unit),
        "lang": lang,
        "spec_file": spec_name,
        "language": language,
        "created": created,
        "skipped": skipped,
    }


def format_result(title: str, res: dict[str, Any]) -> str:
    from zhiyi import config as zhiyi_config  # noqa: E402
    lang = res.get("lang") or zhiyi_config.get_lang()
    target = res.get("repo") or res.get("unit") or ""
    lines = [f"{title}: {target}"]
    if res.get("created"):
        lines.append("  created : " + ", ".join(res["created"]))
    if res.get("skipped"):
        lines.append("  skipped : " + ", ".join(res["skipped"]))
    if res.get("guard_hook"):
        lines.append("  guard   : " + str(res["guard_hook"]))
    if res.get("repo"):
        units_dir = res.get("units_dir") or ("py工作" if lang == "zh-TW" else "units")
        smap_file = res.get("smap_file") or ("結構圖.md" if lang == "zh-TW" else "structure_map.md")
        sample_unit = str(Path(target) / units_dir / "core_unit")
        if lang == "zh-TW":
            lines.extend([
                "下一步：",
                f"  1. 編輯 {Path(target) / smap_file}（或用 structure-map 產出）",
                f"  2. zhiyi init-unit {sample_unit}",
            ])
        else:
            lines.extend([
                "Next:",
                f"  1. Edit {Path(target) / smap_file} (templates: `zhiyi skill template/cli-tool`)",
                f"  2. zhiyi init-unit {sample_unit}",
            ])
    elif res.get("unit"):
        spec_file = res.get("spec_file") or ("原話.md" if lang == "zh-TW" else "spec.md")
        if lang == "zh-TW":
            lines.extend([
                "下一步：",
                f"  1. 編輯 {Path(target) / spec_file} 寫下需求與邊界",
                f"  2. zhiyi check-prep {target}",
            ])
        else:
            lines.extend([
                "Next:",
                f"  1. Edit {Path(target) / spec_file} with your requirements",
                f"  2. zhiyi check-prep {target}",
            ])
    return "\n".join(lines)
