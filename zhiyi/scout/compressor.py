#!/usr/bin/env python3
"""Compressor（狀態壓縮員）：確定性 AST 骨架抽取 ＋ 本機 Gemma 4 12B QAT 壓縮成 <= 3KB 開工狀態交接卡。"""

from __future__ import annotations

import argparse
import ast
import datetime
import json
import re
from pathlib import Path
from typing import Any


from zhiyi.scout.run_bench import call_chat  # noqa: E402
from zhiyi.scout.scout import CHAT_URL, _ensure_server, _touch  # noqa: E402
from zhiyi.config import msg   # noqa: E402

COMPRESSOR_SYSTEM_PROMPT = """You are Compressor, a lossless technical State Card writer for a senior Maintainer.
Given deterministic AST symbol inventories, cross-file call sites, config keys, recent summary, and pending steps, produce a concise Traditional Chinese Markdown State Card (開工狀態交接卡) that lets a brand-new Maintainer start work immediately WITHOUT reading 15 files.

STRICT RULES:
1. Length: Keep total output compact (around 1.5KB - 3.0KB, <= 85 lines).
2. ZERO HALLUCINATION: ONLY cite file paths, line numbers, function/class names, and JSON keys that explicitly appear in the provided input. NEVER invent line numbers or symbols.
3. NO DROPPING CONTRACTS OR SIDE EFFECTS: Keep all cross-file callers, mock compatibility constraints, test commands, and known boundaries/pitfalls.
4. REQUIRED SECTIONS (Markdown):
   - `# 開工狀態交接卡（<product>）` + 產生時間與來源說明
   - `## 1. 目前狀態與待辦`（列出 status=now / todo 與對應檔案位置）
   - `## 2. 核心模組與介面索引`（表格：檔案｜行數｜關鍵符號與精確行號｜職責）
   - `## 3. 跨檔接線與呼叫熱點`（列出核心類別／函式被誰在哪幾行呼叫，改介面時必看）
   - `## 4. 設定檔鍵名與測試入口`（列出設定檔頂層鍵名、測試指令與靜態檢查行號）
   - `## 5. 契約紅線與避坑提醒`（列出不可破壞的相容性、常駐服務與獨立待清點）
Output ONLY the Markdown document, no extra commentary.
"""


def _extract_py_inventory(py_path: Path, rel: str) -> dict[str, Any]:
    src = py_path.read_text(encoding="utf-8", errors="replace")
    lines = src.splitlines()
    info: dict[str, Any] = {
        "file": rel,
        "lines": len(lines),
        "constants": [],
        "classes": [],
        "functions": [],
        "imports": [],
    }
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return info

    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id.isupper() and not t.id.startswith("_"):
                    info["constants"].append(f"{t.id}:L{node.lineno}-{getattr(node, 'end_lineno', node.lineno)}")
        elif isinstance(node, ast.ClassDef):
            methods = [
                f"{n.name}:L{n.lineno}"
                for n in node.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("__") or (isinstance(n, ast.FunctionDef) and n.name == "__init__")
            ]
            info["classes"].append(f"{node.name}:L{node.lineno}({', '.join(methods[:8])})")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_") or node.name in ("_make_runner_fn", "_pack", "_global_buttons", "_auto_or_add"):
                args = [a.arg for a in node.args.args[:6]]
                info["functions"].append(f"{node.name}({', '.join(args)}):L{node.lineno}")
        elif isinstance(node, ast.ImportFrom) and node.module:
            info["imports"].append(node.module)
    return info


def _find_symbol_refs(py_files: list[tuple[Path, str]], symbols: list[str]) -> dict[str, list[str]]:
    refs: dict[str, list[str]] = {s: [] for s in symbols}
    patterns = {s: re.compile(rf"\b{re.escape(s)}\b") for s in symbols}
    for path, rel in py_files:
        per_file_cnt = {s: 0 for s in symbols}
        for idx, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", "import ", "from ")):
                continue
            for s, pat in patterns.items():
                if per_file_cnt[s] < 2 and len(refs[s]) < 30 and pat.search(line):
                    refs[s].append(f"{rel}:L{idx}: {stripped[:90]}")
                    per_file_cnt[s] += 1
    return {k: v for k, v in refs.items() if v}


SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", "target", ".venv", "venv",
    "old_shadow", "舊摘要", "紀錄", "run2", "rust_core",
    "送出的", ".c_build", "對照", "套件", "外面",
}

_RUST_SYM_RE = re.compile(r"^\s*(?:pub\s+)?(?:struct|enum|fn)\s+([A-Za-z_][A-Za-z0-9_]*)")
_C_EXTERN_RE = re.compile(r'^\s*(?:extern\s+"C"\s+)?(?:int|size_t|const\s+char\s*\*|void)\s+(ik_[A-Za-z0-9_]+)\s*\(')


def _discover_code_roots(product_dir: Path, extra_code_dirs: list[Path] | None = None) -> list[tuple[Path, str]]:
    """找出所有要掃描的程式碼根目錄：(目錄路徑, 顯示前綴)。支援 compressor.json 與 步驟.txt 的 unit: 自動追蹤。"""
    roots: list[tuple[Path, str]] = [(product_dir, "")]
    seen: set[Path] = {product_dir.resolve()}

    def _add(p: Path, prefix: str | None = None) -> None:
        rp = p.expanduser().resolve()
        if rp.is_dir() and rp not in seen:
            seen.add(rp)
            roots.append((rp, prefix if prefix is not None else rp.name))

    for d in extra_code_dirs or []:
        _add(d)

    cfg_file = product_dir / "compressor.json"
    if cfg_file.is_file():
        try:
            cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
            for raw in cfg.get("code_dirs", []) if isinstance(cfg, dict) else []:
                _add(Path(str(raw)))
        except Exception:
            pass

    steps_file = product_dir / "步驟.txt"
    py_work_base = Path.home() / "history" / "harness" / "py工作"
    if steps_file.is_file() and py_work_base.is_dir():
        for line in steps_file.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^\s*unit:\s*([A-Za-z0-9_.-]+)", line)
            if m:
                _add(py_work_base / m.group(1))

    return roots


def _extract_rust_inventory(rs_path: Path, rel: str) -> dict[str, Any]:
    lines = rs_path.read_text(encoding="utf-8", errors="replace").splitlines()
    structs: list[str] = []
    funcs: list[str] = []
    for idx, line in enumerate(lines, start=1):
        m = _RUST_SYM_RE.match(line)
        if not m:
            continue
        sym = m.group(1)
        if "struct " in line or "enum " in line:
            structs.append(f"{sym}:L{idx}")
        elif "fn " in line:
            funcs.append(f"{sym}:L{idx}")
    return {"file": rel, "lines": len(lines), "structs": structs, "funcs": funcs}


def _extract_c_inventory(c_path: Path, rel: str) -> dict[str, Any]:
    lines = c_path.read_text(encoding="utf-8", errors="replace").splitlines()
    funcs: list[str] = []
    for idx, line in enumerate(lines, start=1):
        m = _C_EXTERN_RE.match(line)
        if m:
            funcs.append(f"{m.group(1)}:L{idx}")
    return {"file": rel, "lines": len(lines), "structs": [], "funcs": funcs}


def _collect_native_files(roots: list[tuple[Path, str]]) -> list[tuple[Path, str]]:
    """收集活躍的 Rust / C / CUDA 主檔（排除自動生成報告與單元散檔，保留根層主檔與 card/cpu 實作）。"""
    found: list[tuple[Path, str]] = []
    for root, prefix in roots:
        for ext in ("*.rs", "*.cu", "*.c", "*.h"):
            for p in sorted(root.rglob(ext)):
                rel_parts = p.relative_to(root).parts
                if any(part in SKIP_DIRS or part.startswith(".") for part in rel_parts[:-1]):
                    continue
                if len(rel_parts) > 2:
                    continue
                if p.name.startswith("考_") or p.name.endswith("_空殼.c"):
                    continue
                rel = f"{prefix}/{p.relative_to(root)}" if prefix else str(p.relative_to(root))
                found.append((p, rel))
    return found


def _collect_py_files(product_dir: Path, code_subdir: str | None = None) -> list[tuple[Path, str]]:
    """收集產品內活躍的 .py 檔（排除舊留存與快取目錄），確保跨目錄相依（如 agent/）不漏抓。"""
    if code_subdir:
        root = product_dir / code_subdir
        if root.is_dir():
            return [(p, str(p.relative_to(product_dir))) for p in sorted(root.glob("*.py")) if p.is_file()]
    found: list[tuple[Path, str]] = []
    for p in sorted(product_dir.rglob("*.py")):
        rel_parts = p.relative_to(product_dir).parts
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel_parts[:-1]):
            continue
        found.append((p, str(p.relative_to(product_dir))))
    return found


def build_product_facts(
    product_dir: Path,
    code_subdir: str | None = None,
    extra_code_dirs: list[Path] | None = None,
) -> str:
    parts: list[str] = [f"PRODUCT_DIR: {product_dir}"]
    code_roots = _discover_code_roots(product_dir, extra_code_dirs=extra_code_dirs)
    if len(code_roots) > 1:
        parts.append("EXTERNAL_CODE_DIRS: " + ", ".join(str(r) for r, _ in code_roots[1:]))

    # 1. 最新摘要
    summaries = sorted(product_dir.glob("摘要_*.md"), reverse=True)
    if summaries:
        latest = summaries[0]
        parts.append(f"\n=== LATEST SUMMARY: {latest.name} ===\n" + latest.read_text(encoding="utf-8")[:2500])

    # 2. 步驟.txt（只留 now / todo）
    steps_file = product_dir / "步驟.txt"
    if steps_file.is_file():
        parts.append(f"\n=== STEPS ({steps_file.name}, tail) ===\n" + steps_file.read_text(encoding="utf-8")[-1500:])

    # 3. 掃描全產品活躍程式碼（主程式優先放前面，外圍實驗／考試腳本放後面但全數參與跨檔呼叫掃描）
    py_files = _collect_py_files(product_dir, code_subdir=code_subdir)
    primary_py = [(p, rel) for p, rel in py_files if not rel.startswith("agent/")]
    aux_py = [(p, rel) for p, rel in py_files if rel.startswith("agent/")]
    inventories = [_extract_py_inventory(p, rel) for p, rel in primary_py]
    if inventories:
        parts.append("\n=== PYTHON MODULE INVENTORY (AST) ===")
        for inv in inventories:
            line = f"- {inv['file']} ({inv['lines']} lines)"
            if inv["constants"]:
                line += f"\n    CONST: {', '.join(inv['constants'][:12])}"
            if inv["classes"]:
                line += f"\n    CLASS: {', '.join(inv['classes'][:6])}"
            if inv["functions"]:
                line += f"\n    FUNCS: {', '.join(inv['functions'][:12])}"
            parts.append(line)
    if aux_py:
        parts.append(f"\n=== AUXILIARY SCRIPTS ({len(aux_py)} files in agent/) ===")
        parts.append(", ".join(rel for _, rel in aux_py[:20]))

    # 3b. Rust / C / CUDA 模組骨架（含外部 unit 源碼目錄）
    native_files = _collect_native_files(code_roots)
    if native_files:
        parts.append("\n=== RUST / C / CUDA MODULE INVENTORY ===")
        for nf, rel in native_files[:20]:
            inv = _extract_rust_inventory(nf, rel) if nf.suffix == ".rs" else _extract_c_inventory(nf, rel)
            line = f"- {inv['file']} ({inv['lines']} lines)"
            if inv["structs"]:
                line += f"\n    TYPES: {', '.join(inv['structs'][:15])}"
            if inv["funcs"]:
                line += f"\n    FUNCS: {', '.join(inv['funcs'][:18])}"
            parts.append(line)

    # 4. 跨檔呼叫熱點（全產品含 agent/ 一起掃描，避免漏掉外部考試腳本相依）
    key_syms: list[str] = []
    for inv in inventories:
        for c in inv["classes"]:
            name = c.split(":")[0]
            if not name.endswith("Error") and name not in key_syms:
                key_syms.append(name)
    for extra in ("load_shop_config", "_make_runner_fn", "SITUATION", "WORDS", "MOM_TITLES", "GUIDE_REPLY"):
        if extra not in key_syms:
            key_syms.append(extra)
    refs = _find_symbol_refs(py_files, key_syms[:12])
    parts.append("\n=== CROSS-FILE SYMBOL REFERENCES (ALL DIRS) ===")
    for sym, hits in refs.items():
        parts.append(f"[{sym}]")
        for h in hits:
            parts.append(f"  - {h}")

    # 5. JSON 設定檔頂層鍵名（主程式目錄與根目錄）
    parts.append("\n=== JSON CONFIG KEYS ===")
    for jf in sorted(product_dir.rglob("*.json")):
        rel_parts = jf.relative_to(product_dir).parts
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel_parts[:-1]):
            continue
        if len(rel_parts) > 3:
            continue
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                parts.append(f"- {jf.relative_to(product_dir)}: keys={list(data.keys())[:15]}")
        except Exception:
            pass

    return "\n".join(parts)


def compress_product(
    product_dir: Path,
    code_subdir: str | None,
    out_file: Path,
    extra_code_dirs: list[Path] | None = None,
) -> str:
    facts = build_product_facts(product_dir, code_subdir=code_subdir, extra_code_dirs=extra_code_dirs)
    ok, mode_or_err = _ensure_server()
    if not ok:
        raise RuntimeError(mode_or_err)

    user_prompt = (
        f"Generated at: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        f"Compress the following deterministic facts into a compact State Card (<= 3KB Markdown):\n\n"
        f"{facts}"
    )
    try:
        resp = call_chat(
            url=CHAT_URL,
            system_prompt=COMPRESSOR_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.0,
            max_tokens=1600,
            timeout=120,
            json_mode=False,
        )
    finally:
        _touch()

    card = (resp["content"] or "").strip()
    if card.startswith("```"):
        card = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", card, flags=re.S).strip()

    out_file.write_text(card + "\n", encoding="utf-8")
    in_kb = len(facts.encode("utf-8")) / 1024
    out_kb = len(card.encode("utf-8")) / 1024
    return (
        f"[compressor:{mode_or_err}] " + msg("wrote {}\nskeleton {:.1f}KB → status card {:.1f}KB | {}s | ",
                                             "寫入 {}\n骨架 {:.1f}KB → 交接卡 {:.1f}KB｜{}s｜").format(out_file, in_kb, out_kb, resp['elapsed_s'])
        + 
        f"in={resp['usage'].get('prompt_tokens')} out={resp['usage'].get('completion_tokens')}"
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("product_dir", help="產品資料夾，例 ~/products/my-app")
    ap.add_argument("--code-subdir", default="", help="可選：只掃指定子目錄；留空則掃全產品活躍目錄")
    ap.add_argument("--code-dir", action="append", default=[], help="可選：額外掃描的外部源碼目錄（可重複指定）")
    ap.add_argument("--out", default="", help="輸出路徑，預設 <product_dir>/現況卡.md")
    args = ap.parse_args()
    pdir = Path(args.product_dir).expanduser().resolve()
    out = Path(args.out).expanduser().resolve() if args.out else (pdir / "現況卡.md")
    extra = [Path(d) for d in args.code_dir if d]
    print(compress_product(pdir, args.code_subdir or None, out, extra_code_dirs=extra))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
