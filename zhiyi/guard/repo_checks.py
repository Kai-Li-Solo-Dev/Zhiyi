"""Deterministic zero-LLM repository checks (Step 0 before product-review & standalone `zhiyi check-repo`).

Integrates three repo-level static tools without tight Python coupling:
  1. complexity_ratchet (`scripts/complexity_ratchet.py` when present in repo)
  2. zhiyienv (`zhiyienv check <repo> --json` when installed on PATH)
  3. zhiyilink (`zhiyilink check <repo> --json` when installed on PATH)

Each tool's mode is configurable in `zhiyi.toml` under `[repo_checks]`:
  - "auto" (default): run if available, skip cleanly if not installed / not applicable
  - "required": fail closed if missing or non-zero exit
  - "off": skip
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from zhiyi import config as zhiyi_config
from zhiyi.config import msg

VALID_MODES = ("auto", "required", "off")
DEFAULT_MODES = {
    "complexity_ratchet": "auto",
    "zhiyienv": "auto",
    "zhiyilink": "auto",
}


def _normalize_mode(value, default="auto"):
    text = str(value or default).strip().lower()
    return text if text in VALID_MODES else default


def load_repo_check_modes(overrides=None):
    """Load per-tool modes from zhiyi.toml `[repo_checks]` with optional overrides."""
    modes = dict(DEFAULT_MODES)
    if str(os.environ.get("ZHIYI_REPO_CHECKS", "")).strip().lower() == "off":
        return {k: "off" for k in modes}
    try:
        cfg = zhiyi_config.load_config()
        section = cfg.get("repo_checks") or {}
        if isinstance(section, dict):
            for key in modes:
                if key in section:
                    modes[key] = _normalize_mode(section[key], modes[key])
    except Exception:
        pass
    if isinstance(overrides, dict):
        for key in modes:
            if key in overrides:
                modes[key] = _normalize_mode(overrides[key], modes[key])
    return modes


def _first_non_empty_line(text: str) -> str:
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def _parse_json_output(raw: str):
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        return None


def _summarize_cli_result(name: str, exit_code: int, stdout: str, stderr: str, parsed):
    if isinstance(parsed, dict):
        counts = parsed.get("counts") or parsed.get("summary")
        if isinstance(counts, dict):
            pairs = ", ".join(f"{k}={v}" for k, v in counts.items())
            return f"{name} (exit {exit_code}): {pairs}"
    line = _first_non_empty_line(stdout) or _first_non_empty_line(stderr)
    return line or f"{name} exited {exit_code}"


def _run_complexity_ratchet(repo: Path, mode: str) -> dict:
    if mode == "off":
        return {"name": "complexity_ratchet", "mode": mode, "status": "skipped", "exit_code": 0, "summary": "disabled"}
    script = repo / "scripts" / "complexity_ratchet.py"
    if not script.is_file():
        status = "failed" if mode == "required" else "skipped"
        detail = "missing scripts/complexity_ratchet.py"
        return {"name": "complexity_ratchet", "mode": mode, "status": status, "exit_code": 1 if status == "failed" else 0, "summary": detail}
    try:
        done = subprocess.run(
            [sys.executable, str(script)],
            cwd=repo, capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"name": "complexity_ratchet", "mode": mode, "status": "failed", "exit_code": 1, "summary": str(exc)}
    status = "passed" if done.returncode == 0 else "failed"
    summary = _first_non_empty_line(done.stdout) or _first_non_empty_line(done.stderr) or f"exit {done.returncode}"
    return {"name": "complexity_ratchet", "mode": mode, "status": status, "exit_code": done.returncode, "summary": summary}


def _run_cli_tool(name: str, repo: Path, mode: str, extra_args: tuple[str, ...] = ("--json",)) -> dict:
    if mode == "off":
        return {"name": name, "mode": mode, "status": "skipped", "exit_code": 0, "summary": "disabled"}
    exe = shutil.which(name)
    if not exe:
        status = "failed" if mode == "required" else "skipped"
        detail = f"{name} not found on PATH"
        return {"name": name, "mode": mode, "status": status, "exit_code": 1 if status == "failed" else 0, "summary": detail}
    if name == "zhiyilink" and not (repo / ".zhiyilink.json").is_file():
        status = "failed" if mode == "required" else "skipped"
        detail = "no .zhiyilink.json baseline (run 'zhiyilink scan' to enable)"
        return {"name": name, "mode": mode, "status": status, "exit_code": 1 if status == "failed" else 0, "summary": detail}
    try:
        done = subprocess.run(
            [exe, "check", str(repo), *extra_args],
            cwd=repo, capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"name": name, "mode": mode, "status": "failed", "exit_code": 1, "summary": str(exc)}
    parsed = _parse_json_output(done.stdout)
    status = "passed" if done.returncode == 0 else "failed"
    summary = _summarize_cli_result(name, done.returncode, done.stdout, done.stderr, parsed)
    result = {"name": name, "mode": mode, "status": status, "exit_code": done.returncode, "summary": summary}
    if parsed is not None:
        result["json"] = parsed
    return result


def run_repo_checks(repo, modes=None) -> dict:
    """Run all configured deterministic repo checks and return a structured report."""
    repo_path = Path(repo).expanduser().resolve()
    if not repo_path.is_dir():
        raise ValueError(msg(f"No such repo directory: {repo_path}", f"找不到 repo 目錄：{repo_path}"))
    cfg_modes = load_repo_check_modes(modes)
    checks = [
        _run_complexity_ratchet(repo_path, cfg_modes["complexity_ratchet"]),
        _run_cli_tool("zhiyienv", repo_path, cfg_modes["zhiyienv"]),
        _run_cli_tool("zhiyilink", repo_path, cfg_modes["zhiyilink"]),
    ]
    passed = all(c["status"] != "failed" for c in checks)
    return {"repo": str(repo_path), "passed": passed, "checks": checks}


def format_repo_checks(report: dict, as_json: bool = False) -> str:
    """Format a repo-checks report as concise text or JSON."""
    if as_json:
        return json.dumps(report, ensure_ascii=False, indent=2)
    verdict = "PASS" if report.get("passed") else "FAIL"
    lines = [msg(
        f"Repo checks ({verdict}): {report.get('repo', '')}",
        f"Repo 確定性檢查（{verdict}）：{report.get('repo', '')}",
    )]
    for item in report.get("checks", []):
        lines.append(f"  - [{item['status'].upper()}] {item['name']} (mode={item['mode']}): {item['summary']}")
    return "\n".join(lines)


def verify_repo_checks(repo, modes=None) -> dict:
    """Step 0 gate for product-review: raise ValueError if any check fails, else print compact summary."""
    report = run_repo_checks(repo, modes=modes)
    if not report["passed"]:
        raise ValueError(msg(
            "Step 0 deterministic repo checks FAILED (blocked before review):\n",
            "Step 0 確定性 Repo 檢查未通過（已擋在審查前）：\n",
        ) + format_repo_checks(report))
    parts = ", ".join(f"{c['name']}={c['status']}" for c in report["checks"])
    print(f"[repo-checks] PASS ({parts})")
    return report
