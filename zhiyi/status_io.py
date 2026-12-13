"""薄 I/O 外殼：讀取真實產品與單元檔案，交由 harness_status 純核心計算標準 3 層 JSON。"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent   # the harness repo root (zhiyi/ -> repo root)
GUARD_PY = HERE / "guard" / "guard.py"
from zhiyi import harness_status as HS  # noqa: E402
from zhiyi.pipeline import kp_prep  # noqa: E402
from zhiyi import config as zhiyi_config  # noqa: E402
from zhiyi import paths as zhiyi_paths  # noqa: E402
from zhiyi import rules as zhiyi_rules  # noqa: E402
from zhiyi.guard import scope as guard_scope  # noqa: E402
from zhiyi.pipeline import passed_functions  # noqa: E402
from zhiyi.cli import cli_status_core  # noqa: E402
from zhiyi.cli import cli_verify_core  # noqa: E402


UNIT_ROOT_NAMES = ("units", "rust_units", "py工作")


def find_unit_dir(repo: Path, unit_name: str) -> Path:
    """Locate a unit directory across single- or mixed-language roots (units/, rust_units/, py工作/)."""
    default_root = zhiyi_paths.find_units_dir(repo)
    candidates = [default_root] + [repo / name for name in UNIT_ROOT_NAMES]
    for root in candidates:
        cand = root / unit_name
        if cand.is_dir():
            return cand
    return default_root / unit_name


def read_unit_runs(udir: Path) -> dict[str, dict]:
    """Read-only parse of 場.jsonl via cli_status_core (never writes 報告.txt)."""
    log_p = udir / "場.jsonl"
    if not log_p.is_file():
        return {}
    lines = log_p.read_text(encoding="utf-8", errors="ignore").splitlines()
    return cli_status_core.parse_run_log_lines(lines)


def _reconcile_manifest(udir: Path, stages: dict[str, dict]) -> dict[str, dict]:
    manifest_p = udir / ".build_manifest.json"
    mdata = _read_json(manifest_p) if manifest_p.is_file() else None
    if not mdata or not mdata.get("sha256"):
        return stages
    manifest_mtime = manifest_p.stat().st_mtime
    log_p = udir / "場.jsonl"
    log_mtime = log_p.stat().st_mtime if log_p.is_file() else 0.0
    stage_list = [{"key": k, **stages.get(k, {"status": "pending"})} for k in HS.STAGE_KEYS]
    reconciled = cli_status_core.reconcile_unit_stages(stage_list, str(mdata["sha256"]), manifest_mtime, log_mtime)
    out = dict(stages)
    for item in reconciled:
        key = item["key"]
        if key in ("kp2a", "kp3") and item.get("status") == "pass" and out.get(key, {}).get("status") != "pass":
            out[key] = {"status": "pass", "summary": item.get("summary", ""), "model_slot": "Manifest"}
    return out


def _read_json(path: Path) -> dict | None:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _guard_info(repo: Path) -> tuple[str, int, list[dict]]:
    if not (repo / ".git").exists():
        return "OK", 0, []
    addons: list[dict] = []
    status = "OK"
    try:
        res = subprocess.run(
            [sys.executable, str(GUARD_PY), "status"],
            cwd=repo, capture_output=True, text=True, timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip().startswith("{"):
            data = json.loads(res.stdout)
            for item in data.get("未驗證外掛") or []:
                cnt_str = str(item.get("修改次數") or "0/3")
                n = int(cnt_str.split("/")[0]) if cnt_str.split("/")[0].isdigit() else 0
                st = "BLOCK" if n >= 3 else "FLAG"
                if st == "BLOCK":
                    status = "BLOCK"
                elif status == "OK":
                    status = "FLAG"
                files = item.get("檔案") or [item.get("外掛", "")]
                addons.append({"file": ", ".join(files[:2]), "count": n, "limit": 3, "state": st})
    except Exception:
        pass
    for ev in guard_scope.recent_alerts(repo):
        lv = ev.get("level", "FLAG")
        if lv == "BLOCK":
            status = "BLOCK"
        elif status == "OK":
            status = "FLAG"
        ev_paths = ev.get("paths") or [ev.get("action", "scope")]
        addons.append({"file": ", ".join(ev_paths[:2]), "count": 1, "limit": 1, "state": lv, "message": ev.get("message", "")})
    return status, len(addons), addons


def _scan_unit(repo: Path, unit_name: str, report: dict | None) -> dict:
    udir = find_unit_dir(repo, unit_name)
    units_root = udir.parent
    mode = kp_prep.parse_mode(udir) if udir.is_dir() else {"language": "python", "writer": "gemma4"}
    lang = mode.get("language", "python")
    writer = mode.get("writer", "gemma4")
    stages: dict[str, dict] = {}

    if not udir.is_dir():
        return {"name": unit_name, "lang": lang, "stages": stages}

    # KP1
    spec_p = zhiyi_paths.find_spec(udir)
    has_words = spec_p.is_file()
    pending_key = "pending_decision" if (report and "pending_decision" in report) else ("待決結果" if (report and "待決結果" in report) else None)
    if pending_key:
        choices = " / ".join(str(x) for x in report.get(pending_key) or [])
        stages["kp1"] = {"status": "wait", "summary": f"Pending: {choices}", "model_slot": "Maintainer", "raw_error": f"待決結果：{choices}", "source_ref": zhiyi_paths.find_acceptance(repo).name}
    elif has_words:
        stages["kp1"] = {"status": "pass", "summary": f"{spec_p.name} & mode ready", "model_slot": "Maintainer"}

    # Architect
    design_p = zhiyi_paths.find_design(udir)
    has_design = design_p.is_file()
    case_files = sorted(udir.glob("cases_*.json"))
    if has_design and case_files:
        stages["arch"] = {"status": "pass", "summary": f"{design_p.name} + {len(case_files)} cases", "model_slot": "Architect"}
    elif has_design:
        stages["arch"] = {"status": "run", "summary": f"{design_p.name} ready, pending cases", "model_slot": "Architect"}

    # KP2a
    prompt_files = sorted(udir.glob("prompt_*.txt"))
    if prompt_files:
        stages["kp2a"] = {"status": "pass", "summary": f"{len(prompt_files)} prompt cards ready", "model_slot": "Deterministic"}

    # KP2b
    audit_p = zhiyi_paths.find_audit_report(udir)
    if audit_p.is_file():
        audit_text = audit_p.read_text(encoding="utf-8", errors="ignore")
        first = audit_text.splitlines()[0:1]
        head = first[0].strip() if first else ""
        if cli_verify_core.is_audit_pass(audit_text):
            stages["kp2b"] = {"status": "pass", "summary": head or "VERDICT: PASS", "model_slot": "Auditor"}
        else:
            stages["kp2b"] = {"status": "wait", "summary": head or "KP2b FLAG", "model_slot": "Auditor", "raw_error": head or "KP2b FLAG", "source_ref": f"{units_root.name}/{unit_name}/{audit_p.name}"}

    # KP3
    if (udir / "場.jsonl").is_file():
        runs = passed_functions.last_runs(udir, None)
        passed = [fn for fn, tag in runs.items() if passed_functions.passed(tag)]
        failed = [fn for fn, tag in runs.items() if not passed_functions.passed(tag)]
        if failed:
            stages["kp3"] = {"status": "fail",
                             "summary": zhiyi_config.msg(f"{len(passed)}/{len(runs)} passed | failed: {', '.join(failed)}",
                                                         f"{len(passed)}/{len(runs)} 過｜失敗：{', '.join(failed)}"),
                             "model_slot": writer,
                             "raw_error": zhiyi_config.msg(f"Stopped at the first failure: {', '.join(failed)}", f"失敗即停：{', '.join(failed)}"),
                             "source_ref": f"{units_root.name}/{unit_name}/報告.txt"}
        elif runs:
            stages["kp3"] = {"status": "pass", "summary": zhiyi_config.msg(f"{len(passed)}/{len(runs)} functions all passed", f"{len(passed)}/{len(runs)} 函式全過"), "model_slot": writer}

    # KP4
    if (udir / ".build_manifest.json").is_file():
        stages["kp4"] = {"status": "pass", "summary": zhiyi_config.msg("Assembled; .build_manifest.json hash ready", "已組裝＋.build_manifest.json 雜湊就緒"), "model_slot": "Assemble"}
        stages = _reconcile_manifest(udir, stages)

    return {"name": unit_name, "lang": lang, "stages": stages}


def _scan_product(repo: Path) -> dict:
    smap_p = zhiyi_paths.find_structure_map(repo)
    accept_p = zhiyi_paths.find_acceptance(repo)
    report = _read_json(accept_p)
    unit_names: list[str] = []
    if smap_p.is_file():
        parsed = kp_prep.parse_structure_map(smap_p.read_text(encoding="utf-8", errors="ignore"))
        unit_names = [u["name"] for u in parsed.get("units") or []]
    units_root = zhiyi_paths.find_units_dir(repo)
    if not unit_names and units_root.is_dir():
        unit_names = sorted(d.name for d in units_root.iterdir() if d.is_dir())

    guard_status, guard_alerts, addons = _guard_info(repo)
    raw_units = [_scan_unit(repo, uname, report) for uname in unit_names]
    summary = HS.summarize_product({
        "id": repo.name,
        "name": repo.name,
        "guard_status": guard_status,
        "guard_alerts": guard_alerts,
        "units": raw_units,
    })
    summary["path"] = str(repo)
    summary["addons"] = addons
    summary["files"] = {
        "structure_map": smap_p.name,
        "acceptance": accept_p.name,
        "units_dir": units_root.name,
        "design_name": "design.md" if units_root.name == "units" else "設計.md",
    }
    try:
        summary["rules_profile"] = zhiyi_rules.inspect_rules(str(repo))["profile"]
    except Exception:
        summary["rules_profile"] = "custom"
    return summary


def hook_guard_path(text: str) -> Path | None:
    """The guard.py a product_guard hook command runs, or None if the text is not one."""
    if " hook" not in text:
        return None
    for line in text.splitlines():
        try:
            parts = shlex.split(line, comments=True)
        except ValueError:
            continue
        for part in parts:
            if part.endswith("guard.py"):
                return Path(part)
    return None


def _guard_runs(text: str) -> bool:
    """True only if the hook names a guard.py that still exists (a moved or deleted file blocks every commit)."""
    path = hook_guard_path(text)
    return path is not None and path.is_file()


def _has_guard_hook(repo: Path) -> bool:
    hook_file = repo / ".git" / "hooks" / "reference-transaction"
    if hook_file.is_file() and os.access(hook_file, os.X_OK):
        try:
            txt = hook_file.read_text(encoding="utf-8", errors="ignore")
            if _guard_runs(txt):
                return True
        except Exception:
            pass
    try:
        ev = subprocess.run(
            ["git", "-C", str(repo), "config", "--get", "hook.harness-product-structure.event"],
            capture_output=True, text=True, timeout=3,
        )
        cmd = subprocess.run(
            ["git", "-C", str(repo), "config", "--get", "hook.harness-product-structure.command"],
            capture_output=True, text=True, timeout=3,
        )
        if ev.returncode == 0 and ev.stdout.strip() == "reference-transaction" and cmd.returncode == 0 and _guard_runs(cmd.stdout):
            ver = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=3)
            m = re.search(r"(\d+)\.(\d+)", ver.stdout)
            if m and (int(m.group(1)), int(m.group(2))) >= (2, 54):
                return True
    except Exception:
        pass
    return False


def _model_issues() -> list[dict]:
    """Architect and Builder must be usable: a CLI that is installed, or an endpoint with its key (not just "a key")."""
    from zhiyi import models as zhiyi_models
    issues = []
    for role in ("architect", "builder"):
        state, _, todo = zhiyi_models.slot_status(role, zhiyi_config.get_slot(role))
        if state != "ready":
            issues.append(HS.classify_error("doctor_env", zhiyi_config.msg(f"{role} model not ready ({state}): {todo}",
                                                                           f"{role} 模型還不能用（{state}）：{todo}"), "zhiyi.toml"))
    return issues


def _doctor_check(repos: list[Path]) -> dict:
    issues = []
    issues += _model_issues()
    if not shutil.which("git"):
        issues.append(HS.classify_error("doctor_env", zhiyi_config.msg("git command not found", "系統找不到 git 指令"), "PATH"))
    ruff_bin = zhiyi_config.find_ruff()
    if not (Path(ruff_bin).is_file() or shutil.which(ruff_bin)):
        issues.append(HS.classify_error("doctor_env", zhiyi_config.msg(f"ruff (static checker) not found ({ruff_bin})", f"找不到 ruff 靜態檢查工具（{ruff_bin}）"), "zhiyi.toml"))
    for repo in repos:
        if (repo / ".git").is_dir() and repo.parent.name == "products" and not _has_guard_hook(repo):
            issues.append(HS.classify_error("guard", zhiyi_config.msg(f"{repo.name} has no working product_guard Git hook (not installed, or its guard.py no longer exists); run zhiyi init-product {repo} again",
                                                             f"{repo.name} 沒有可用的 product_guard Git hook（未安裝，或指向的 guard.py 已不存在）；重跑 zhiyi init-product {repo}"), f"{repo.name}/.git/hooks"))
    return {"ok": len(issues) == 0, "issues": issues}


def _hw_snapshot() -> dict:
    cpu = mem = 0
    gpus = []
    try:
        la = os.getloadavg()[0]
        cpu = min(100, int(la * 100 / max(1, os.cpu_count() or 1)))
    except Exception:
        pass
    try:
        mi = Path("/proc/meminfo").read_text(encoding="utf-8")
        tot = int(re.search(r"MemTotal:\s+(\d+)", mi).group(1))
        avail = int(re.search(r"MemAvailable:\s+(\d+)", mi).group(1))
        mem = int((tot - avail) * 100 / max(1, tot))
    except Exception:
        pass
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv,noheader,nounits"],
            text=True, timeout=3,
        )
        for line in out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) == 3:
                used, total = int(parts[1]), max(1, int(parts[2]))
                gpus.append({"name": parts[0].replace("NVIDIA GeForce ", ""), "used_mb": used, "total_mb": total, "pct": int(used * 100 / total)})
    except Exception:
        pass
    return {"cpu_pct": cpu, "ram_pct": mem, "gpus": gpus}


def discover_repos(paths: list[str] | None = None) -> list[Path]:
    if paths:
        return [Path(p).expanduser().resolve() for p in paths if Path(p).expanduser().is_dir()]
    found = []
    if (ROOT / "結構圖.md").is_file() or (ROOT / "structure_map.md").is_file():
        found.append(ROOT)
    prod_root = zhiyi_config.get_products_dir()
    if prod_root.is_dir():
        for d in sorted(prod_root.iterdir()):
            if d.is_dir() and (
                (d / "結構圖.md").is_file()
                or (d / "structure_map.md").is_file()
                or (d / "py工作").is_dir()
                or (d / "units").is_dir()
                or (d / ".git").exists()
            ):
                found.append(d)
    return found


def collect_status(paths: list[str] | None = None) -> dict:
    repos = discover_repos(paths)
    products = HS.rank_products([_scan_product(r) for r in repos])
    return {
        "schema_version": "1.1",
        "lang": zhiyi_config.get_lang(),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "doctor": _doctor_check(repos),
        "hardware": _hw_snapshot(),
        "products": products,
    }


if __name__ == "__main__":
    print(json.dumps(collect_status(sys.argv[1:] or None), ensure_ascii=False, indent=2))
