"""zhiyi_doctor.py：Zhiyi / Harness 環境一鍵健檢（`zhiyi doctor [--json] [repo...]`）。

檢查項目：
- Python (>=3.11)、git、ruff
- zhiyi.toml 設定檔與執行模式（cloud / hybrid）
- 資料目錄（ZHIYI_DATA_DIR / zhiyi.toml / 外面.json）
- 4 個模型槽（architect / auditor / builder / scout）的 URL 合法性與 API Key 狀態（絕不印出金鑰明文）
- 產品 repo 的 product_guard Git hook（與 Board 共用檢查）
- 選配：GPU / harness_core（在 cloud 模式僅顯示資訊，不報錯）
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from zhiyi import command_backend  # noqa: E402
from zhiyi import status_io  # noqa: E402
from zhiyi import config as zhiyi_config  # noqa: E402
from zhiyi import data_dir  # noqa: E402


def _check(name: str, status: str, detail: str, fix: str = "") -> dict[str, str]:
    item = {"name": name, "status": status, "detail": detail}
    if fix:
        item["fix"] = fix
    return item


def _t(lang: str, en: str, zh: str) -> str:
    return zh if lang == "zh-TW" else en


NODE_MIN_MAJOR = 24   # Node 22 cannot strip TypeScript types under the sandbox's 2 GB memory limit (WebAssembly OOM)


def _node_major() -> int | None:
    """Major version of `node` on PATH, or None when it is missing or does not answer."""
    import subprocess
    node = shutil.which("node")
    if node is None:
        return None
    try:
        out = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=10).stdout
        return int(out.strip().lstrip("v").split(".")[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _old_node() -> list[str]:
    """['Node 24+ for TypeScript (found v22)'] when the node on PATH is too old, else []."""
    major = _node_major()
    return [] if major is None or major >= NODE_MIN_MAJOR else [f"Node {NODE_MIN_MAJOR}+ for TypeScript (found v{major})"]


def _language_tools_check(lang: str) -> dict[str, str]:
    from zhiyi.pipeline import kp_precheck
    missing = [f"{entry['label']} ({tool})" for entry in kp_precheck.LANGUAGES.values() for tool in entry["tools"] if shutil.which(tool) is None]
    missing += _old_node()
    if not missing:
        return _check("language_tools", "OK", _t(lang, "rustc, gcc, node, tsc, go found", "rustc、gcc、node、tsc、go 都找得到"))
    return _check(
        "language_tools", "WARN",
        _t(lang, f"Missing for units in these languages: {', '.join(missing)}", f"這些語言的單元會無法預檢與考試：{', '.join(missing)}"),
        _t(lang, f"Install only what your units use (TypeScript: Node {NODE_MIN_MAJOR}+, then `npm install -g typescript`; older Node runs out of memory under the sandbox limit)",
           f"只需安裝你的單元用到的（TypeScript：Node {NODE_MIN_MAJOR} 以上，再 `npm install -g typescript`；舊版 Node 在沙盒記憶體限制下會不夠用）"),
    )


_USERNS_FIX = (
    "Allow unprivileged user namespaces (Ubuntu 24.04+: add a bwrap AppArmor profile or set "
    "kernel.apparmor_restrict_unprivileged_userns=0); inside a container run it with --cap-add=SYS_ADMIN, "
    "or run Zhiyi on host Linux/WSL2",
    "允許一般使用者建立 user namespace（Ubuntu 24.04+：加 bwrap 的 AppArmor profile，或設 "
    "kernel.apparmor_restrict_unprivileged_userns=0）；在容器裡請加 --cap-add=SYS_ADMIN 啟動，"
    "或改在主機 Linux/WSL2 上跑 Zhiyi",
)


def _bwrap_probe(bwrap_bin: str) -> str | None:
    """Start the smallest possible sandbox. None if it ran, else the reason it did not."""
    try:
        probe = subprocess.run([bwrap_bin, "--ro-bind", "/", "/", "--unshare-all", "--", "/bin/true"],
                               capture_output=True, text=True, timeout=3)
    except Exception as exc:  # any failure to start means no sandbox
        return str(exc)
    if probe.returncode == 0:
        return None
    return (probe.stderr or probe.stdout or f"exit {probe.returncode}").strip().splitlines()[-1]


def _sandbox_check(lang: str) -> dict[str, str]:
    """KP2a/KP3/KP4 run every case inside bwrap and never outside it, so a bwrap that cannot start is a FAIL."""
    if not sys.platform.startswith("linux"):
        return _check(
            "bwrap_sandbox", "INFO",
            _t(lang, f"Platform {sys.platform}: bwrap sandbox is Linux-only (KP1/KP2/Board work cross-platform; KP3 sandbox requires Linux)", f"平台 {sys.platform}：bwrap 沙盒僅支援 Linux（KP1/KP2/Board 跨平台可用，KP3 沙盒需 Linux）"),
        )
    bwrap_bin = shutil.which("bwrap")
    if not bwrap_bin:
        return _check(
            "bwrap_sandbox", "FAIL",
            _t(lang, "bwrap (bubblewrap) not found — required for sandboxed KP2a/KP3/KP4 execution on Linux", "找不到 bwrap（bubblewrap）— Linux 執行 KP2a/KP3/KP4 沙盒測試需要此工具"),
            _t(lang, "Install bubblewrap (e.g. `sudo apt install bubblewrap` or `sudo pacman -S bubblewrap`)", "請安裝 bubblewrap（如 `sudo apt install bubblewrap` 或 `sudo pacman -S bubblewrap`）"),
        )
    reason = _bwrap_probe(bwrap_bin)
    if reason is None:
        return _check("bwrap_sandbox", "OK", bwrap_bin)
    return _check(
        "bwrap_sandbox", "FAIL",
        _t(lang, f"{bwrap_bin} found, but it cannot start a sandbox ({reason}); KP2a/KP3/KP4 will stop",
           f"找到 {bwrap_bin}，但開不了沙盒（{reason}）；KP2a/KP3/KP4 會停下"),
        _t(lang, *_USERNS_FIX),
    )


def run_doctor(paths: list[str] | None = None) -> dict[str, Any]:
    lang = zhiyi_config.get_lang()
    checks: list[dict[str, str]] = []

    # 1. Python
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info >= (3, 11):
        checks.append(_check("python", "OK", f"Python {py_ver}"))
    else:
        checks.append(_check("python", "FAIL", f"Python {py_ver} < 3.11", _t(lang, "Upgrade to Python 3.11+", "請升級至 Python 3.11 以上")))

    # 2. git
    git_bin = shutil.which("git")
    if git_bin:
        checks.append(_check("git", "OK", git_bin))
    else:
        checks.append(_check("git", "FAIL", _t(lang, "git not found in PATH", "找不到 git 指令"), _t(lang, "Install git and add it to PATH", "請安裝 git 並加入 PATH")))

    # 3. ruff
    ruff_bin = zhiyi_config.find_ruff()
    if Path(ruff_bin).is_file() or shutil.which(ruff_bin):
        checks.append(_check("ruff", "OK", ruff_bin))
    else:
        checks.append(_check("ruff", "FAIL", _t(lang, f"ruff not found ({ruff_bin})", f"找不到 ruff（{ruff_bin}）"), _t(lang, "Run `pip install ruff` or set [tools].ruff in zhiyi.toml", "請執行 pip install ruff 或於 zhiyi.toml [tools].ruff 指定路徑")))

    # 4. zhiyi.toml
    try:
        _, cfg_path = zhiyi_config.load_config()
        mode = zhiyi_config.get_runtime_mode()
        if cfg_path:
            checks.append(_check("config", "OK", f"{cfg_path} (mode={mode}, lang={lang})"))
        else:
            checks.append(_check(
                "config", "INFO",
                _t(lang, f"No zhiyi.toml found; using built-in defaults (mode={mode}, lang={lang})", f"未建立 zhiyi.toml，使用向下相容預設值 (mode={mode}, lang={lang})"),
                _t(lang, "Copy zhiyi.toml.example to ~/.config/zhiyi/zhiyi.toml", "可複製 zhiyi.toml.example 到 ~/.config/zhiyi/zhiyi.toml"),
            ))
    except ValueError as exc:
        mode = "hybrid"
        checks.append(_check("config", "FAIL", str(exc), _t(lang, "Fix zhiyi.toml syntax or ZHIYI_CONFIG path", "請修正 zhiyi.toml 語法或 ZHIYI_CONFIG 路徑")))

    # 5. data_dir (外面)
    try:
        data_path = data_dir.where()
        checks.append(_check("data_dir", "OK", str(data_path)))
    except Exception as exc:
        checks.append(_check("data_dir", "FAIL", str(exc), _t(lang, "Create a directory and set ZHIYI_DATA_DIR or [zhiyi].data_dir", "請建立目錄並設定 ZHIYI_DATA_DIR 或 zhiyi.toml [zhiyi].data_dir")))

    # 6. Model slots
    for slot_name in ("architect", "auditor", "builder", "gate"):   # the roles the pipeline reads; Scout runs its own local helper
        slot = zhiyi_config.get_slot(slot_name)
        if command_backend.is_command_slot(slot):
            try:
                cmd, timeout_s = command_backend.validate_command_slot(slot, label=slot_name)
            except ValueError as exc:
                checks.append(_check(f"slot:{slot_name}", "FAIL", str(exc), _t(lang, f"Fix [models.{slot_name}].command", f"請修正 [models.{slot_name}].command")))
                continue
            exe = command_backend.resolve_executable(cmd[0])
            if exe:
                checks.append(_check(f"slot:{slot_name}", "OK", f"command: {cmd[0]} ({exe}, timeout={timeout_s}s)"))
            else:
                checks.append(_check(
                    f"slot:{slot_name}", "FAIL",
                    _t(lang, f"command executable not found: {cmd[0]!r}", f"找不到指令執行檔：{cmd[0]!r}"),
                    _t(lang, f"Install {cmd[0]} or fix [models.{slot_name}].command", f"請安裝 {cmd[0]} 或修正 [models.{slot_name}].command"),
                ))
            continue
        url = str(slot.get("url") or "").strip()
        slot_mode = str(slot.get("mode") or "").strip().lower()
        key_present = bool(zhiyi_config.resolve_api_key(slot, slot_name))
        if url:
            try:
                zhiyi_config.validate_http_url(url, f"models.{slot_name}.url")
            except ValueError as exc:
                checks.append(_check(f"slot:{slot_name}", "FAIL", str(exc), _t(lang, f"Fix [models.{slot_name}].url", f"請修正 [models.{slot_name}].url")))
                continue
            is_local = url.startswith(("http://127.0.0.1", "http://localhost"))
            if is_local or key_present:
                checks.append(_check(f"slot:{slot_name}", "OK", f"{slot.get('model') or '(default)'} @ {url}"))
            else:
                key_var = slot.get("api_key_env") or "DEEPSEEK_API_KEY"
                checks.append(_check(f"slot:{slot_name}", "WARN", _t(lang, f"{url} missing API key", f"{url} 未偵測到 API Key"), _t(lang, f"Set {key_var}, or switch models: zhiyi models", f"請設定 {key_var}，或換模型：zhiyi models")))
        else:
            if slot_name == "auditor" and slot_mode != "cloud" and mode == "hybrid":
                from zhiyi.pipeline import gemma12b_zone
                missing = gemma12b_zone.missing_parts()
                if not missing:
                    checks.append(_check(f"slot:{slot_name}", "INFO", _t(lang, "Not set in zhiyi.toml (hybrid mode defaults to local_zone 12B)", "未於 zhiyi.toml 指定（hybrid 模式預設使用 local_zone 12B）")))
                else:
                    checks.append(_check(
                        f"slot:{slot_name}", "WARN",
                        _t(lang, "Not set in zhiyi.toml, and the local_zone 12B it would fall back to is not installed here (missing: " + ", ".join(missing) + ")",
                           "未於 zhiyi.toml 指定，且預設改用的本機 local_zone 12B 不在這台機器上（缺少：" + "、".join(missing) + "）"),
                        _t(lang, "Set [models.auditor]: zhiyi models use <preset> --slot auditor (see: zhiyi models)",
                           "請設定 [models.auditor]：zhiyi models use <預設> --slot auditor（清單：zhiyi models）")))
            else:
                sev = {"architect": "FAIL", "builder": "FAIL", "gate": "INFO"}.get(slot_name, "WARN")   # gate (Overall Auditor) is optional
                checks.append(_check(f"slot:{slot_name}", sev, _t(lang, f"Not set: [models.{slot_name}] is missing in zhiyi.toml", f"未設定：zhiyi.toml 裡沒有 [models.{slot_name}]"), _t(lang, f"Pick a model: zhiyi models use <preset> --slot {slot_name} (see: zhiyi models)", f"請選模型：zhiyi models use <預設> --slot {slot_name}（清單：zhiyi models）")))

    # 7. Product repos guard hooks
    repos = status_io.discover_repos(paths)
    missing_guards = [r.name for r in repos if (r / ".git").is_dir() and r.parent.name == "products" and not status_io._has_guard_hook(r)]
    if missing_guards:
        checks.append(_check("product_guard", "WARN", _t(lang, f"Missing or broken product_guard hook (not installed, or its guard.py no longer exists): {', '.join(missing_guards)}. Fix: zhiyi init-product <repo>", f"缺少 product_guard hook：{', '.join(missing_guards)}"), _t(lang, "Run `zhiyi init-product <repo>` to install product_guard", "請在產品 repo 執行 zhiyi init-product 或安裝 product_guard")))
    else:
        checks.append(_check("product_guard", "OK", _t(lang, f"Checked {len(repos)} product repo(s), all guarded", f"已檢查 {len(repos)} 個產品庫，無缺漏")))

    # 7b. Language tools: KP2a precheck and KP3 exams compile every case with the language's own tool
    #     (one source: kp_precheck.LANGUAGES). A missing tool only matters for units in that language.
    checks.append(_language_tools_check(lang))

    # 8. Sandbox (bwrap, Linux only)
    checks.append(_sandbox_check(lang))

    # 9. Optional local acceleration (GPU)
    gpu_info = _t(lang, "No NVIDIA GPU detected (not required in cloud mode)", "無 NVIDIA GPU（全雲端模式不受影響）")
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.free", "--format=csv,noheader"],
            text=True, timeout=3,
        ).strip()
        if out:
            gpu_info = " | ".join(line.strip() for line in out.splitlines())
    except Exception:
        pass
    checks.append(_check("gpu_optional", "INFO", gpu_info))

    has_fail = any(c["status"] == "FAIL" for c in checks)
    has_warn = any(c["status"] == "WARN" for c in checks)
    return {
        "ok": not has_fail,
        "mode": mode,
        "lang": lang,
        "has_warnings": has_warn,
        "checks": checks,
    }


def format_doctor(report: dict[str, Any]) -> str:
    lang = report.get("lang") or zhiyi_config.get_lang()
    header = "Zhiyi Doctor — " + ("PASS" if report["ok"] else "FAIL") + f" (mode={report['mode']})"
    lines = [header, "=" * len(header)]
    for c in report["checks"]:
        lines.append(f"[{c['status']:<4}] {c['name']:<15} {c['detail']}")
        if c.get("fix"):
            lines.append(f"       -> fix: {c['fix']}")
    if report["ok"]:
        lines.append(_t(lang, "Next: zhiyi init-product <dir>  |  zhiyi board", "下一步：zhiyi init-product <dir>  |  zhiyi board"))
    else:
        lines.append(_t(lang, "Next: Fix the [FAIL] item(s) above, then re-run: zhiyi doctor", "下一步：請先修補上方 [FAIL] 項目，再重跑：zhiyi doctor"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in args
    paths = [a for a in args if a != "--json"]
    report = run_doctor(paths or None)
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_doctor(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
