"""寫_architect_direct.py：零工具迴圈的 Prompt-to-Prompt Architect（系統打包 → 2 次直接呼叫 → 系統驗 KP2）。

使用 `===FILE: <檔名>===` 分段輸出（避免多行 Rust/Python 程式碼塞進 JSON 造成跳脫字元錯誤）。
模型來自 zhiyi.toml 的 [models.architect]（`zhiyi models use <預設>`；OpenAI 相容端點或訂閱制 CLI）；沒設定就報錯停下。
作者本機的內建後端只在明確設 JUDGE1_ARCH_BACKEND=deepseek / gemma4 時使用。
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

from zhiyi.pipeline import arch_structured  # noqa: E402
from zhiyi.pipeline import architect_guards  # noqa: E402
from zhiyi import command_backend  # noqa: E402
from zhiyi import cost_log  # noqa: E402
from zhiyi.pipeline import design_patcher  # noqa: E402
from zhiyi import config as zhiyi_config  # noqa: E402
from zhiyi.config import msg   # noqa: E402
from zhiyi import data_dir  # noqa: E402
from zhiyi import paths as zhiyi_paths  # noqa: E402
from zhiyi.pipeline import function_list  # noqa: E402
from zhiyi.pipeline import passed_functions  # noqa: E402
from zhiyi.pipeline import keypoints as KP  # noqa: E402
from zhiyi.pipeline import kp_precheck  # noqa: E402

BACKENDS = {
    "deepseek": ("http://127.0.0.1:8789/api/v1/chat/completions", "deepseek/deepseek-v4.1-flash-1017", "DeepSeek 1017 (direct)"),
    "gemma4": ("http://127.0.0.1:8019/v1/chat/completions", "gemma4", "Gemma 4 E4B (local direct)"),
}
FILE_HDR_RE = re.compile(r"^===FILE:\s*([^\n=]+?)\s*===\s*$", re.M)


def _backend_cfg() -> tuple[str, str, str, str]:
    explicit = os.environ.get("JUDGE1_ARCH_BACKEND", "").strip().lower()
    if not explicit:
        slot = zhiyi_config.get_slot("architect")
        if slot.get("url") and slot.get("model"):
            url = zhiyi_config.validate_http_url(str(slot["url"]), "models.architect.url")
            model = str(slot["model"]).strip()
            key = zhiyi_config.resolve_api_key(slot, "architect") or "none"
            label = str(slot.get("label") or f"{model} (zhiyi.toml)")
            return url, model, key, label
        raise ValueError(zhiyi_config.no_model_set("architect"))   # built-in backends only on explicit JUDGE1_ARCH_BACKEND
    name = explicit
    if name not in BACKENDS:
        raise ValueError(msg("Unsupported backend: {} (choose from: {})", "不支援的後端：{}（可選：{}）").format(name, ", ".join(BACKENDS)))
    url, model, label = BACKENDS[name]
    url = zhiyi_config.validate_http_url(url, f"architect backend {name}")
    key = "none"
    if name == "deepseek":
        key = zhiyi_config.resolve_api_key({}, "architect")
    return url, model, key, label


DEFAULT_MAX_TOKENS = int(os.environ.get("JUDGE1_DIRECT_MAX_TOKENS", "32768"))


def _step_down_effort(cur: str | None) -> str | None:
    order = ["high", "medium", "low", None]
    try:
        idx = order.index(cur)
        return order[min(idx + 1, len(order) - 1)]
    except ValueError:
        return None


def _chat_text(url: str, model: str, api_key: str, system: str, user: str, max_tokens: int = DEFAULT_MAX_TOKENS, effort: str | None = "medium", response_format: dict | None = None, on_usage=None) -> tuple[str, dict]:
    url = zhiyi_config.validate_http_url(url, "architect chat url")
    cur_effort = effort
    data = {}
    acc_in = 0
    acc_out = 0
    for _try in range(3):
        call_t0 = time.time()
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        if "8789" in url and cur_effort:
            payload["reasoning"] = {"effort": cur_effort}
        if response_format is not None:
            payload["response_format"] = response_format
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            raise ValueError(zhiyi_config.model_call_failed("architect", url, exc)) from exc
        raw_u = data.get("usage") or {}
        in_tok = int(raw_u.get("prompt_tokens") or 0)
        out_tok = int(raw_u.get("completion_tokens") or 0)
        acc_in += in_tok
        acc_out += out_tok
        finish = data["choices"][0].get("finish_reason")
        if on_usage is not None:
            on_usage(in_tok, out_tok, round(time.time() - call_t0, 1), finish)
        message = data["choices"][0]["message"]
        content = (message.get("content") or "").strip()
        if content:
            return content, {"prompt_tokens": acc_in, "completion_tokens": acc_out, "_finish_reason": finish}
        if finish == "length":
            cur_effort = _step_down_effort(cur_effort)
        time.sleep(1)
    raise ValueError(msg("The model returned empty content (finish_reason={})", "模型回傳空 content（finish_reason={}）").format(
        data.get('choices', [{}])[0].get('finish_reason')))


def _parse_files(text: str) -> dict[str, str]:
    matches = list(FILE_HDR_RE.finditer(text))
    if not matches:
        raise ValueError(msg("The model output has no `===FILE: <name>===` block", "模型輸出未包含 `===FILE: <name>===` 區塊"))
    out = {}
    for i, m in enumerate(matches):
        fname = m.group(1).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        body = re.sub(r"\n===END===\s*$", "", body).strip()
        if body.startswith("```"):
            body = re.sub(r"^```[A-Za-z0-9_-]*\n", "", body)
            body = re.sub(r"\n```\s*$", "", body)
        out[fname] = body
    return out


def _design_name(folder: Path) -> str:
    if (folder / "設計.md").is_file() or (folder / "原話.md").is_file():
        return "設計.md"
    return "design.md"


def _write_blocks(folder: Path, blocks: dict[str, str], allowed_shared: str, design_fname: str = "設計.md") -> None:
    for fname, body in blocks.items():
        base = Path(fname).name
        if base in ("design.md", "設計.md"):
            base = design_fname
        if base not in (allowed_shared, design_fname, "假的.py") and not (base.startswith("cases_") and base.endswith(".json")):
            continue
        if base.endswith(".json"):
            try:
                obj = json.loads(body)
            except json.JSONDecodeError as e:
                try:
                    cand = ast.literal_eval(body)
                    if not isinstance(cand, dict):
                        raise e
                    obj = cand
                except Exception:
                    raise ValueError(msg("[ARCHITECT] {} is not valid JSON: {}", "[ARCHITECT] {} JSON 格式錯誤：{}").format(base, e)) from e
            (folder / base).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        else:
            (folder / base).write_text(body.rstrip() + "\n", encoding="utf-8")


from zhiyi.pipeline import structure_map_parser as _smap_parser

PLACEHOLDER_SMAP_MARKERS = _smap_parser.PLACEHOLDER_SMAP_MARKERS


def _require_real_structure_map(folder: Path) -> Path | None:
    smap = KP.find_structure_map(folder)
    if smap is None or not smap.is_file():
        return None
    marker = _smap_parser.find_placeholder_marker(smap.read_text(encoding="utf-8"))
    if marker is not None:
        raise ValueError(
            f"[MAINTAINER] {smap.name} still contains the unedited init-product placeholder ({marker!r}). "
            "Follow the structure-map skill first (`zhiyi skill structure-map`, skills/structure-map/SKILL.md): study a real peer product's layering, "
            "document the side-by-side target structure, and dry-run one real input to entry-function granularity "
            "before running `zhiyi architect`."
        )
    return smap


def _complexity_cap_note(lang: str) -> str:
    low = (lang or "python").strip().lower()
    if low == "python":
        return "Python hard complexity cap per function: CCN <= 6, max nesting <= 3, <= 25 lines."
    return f"{lang} hard complexity cap per function: CCN <= 10, max nesting <= 3, <= 40 lines."


_KP3_METRICS = (("路數", "paths"), ("巢狀", "nesting"), ("行數", "lines"))


def _format_kp3_line(fn_name: str, actual: dict[str, int], limit: dict[str, int]) -> str:
    """Format one function's measured KP3 complexity against its language cap."""
    stats = ", ".join(f"{en}={actual[zh]}/{limit[zh]}" for zh, en in _KP3_METRICS)
    over = [f"{en} {actual[zh]} > {limit[zh]}" for zh, en in _KP3_METRICS if actual[zh] > limit[zh]]
    tag = f" [OVER LIMIT: {', '.join(over)}]" if over else ""
    return f"- {fn_name}: {stats}{tag}"


def _measure_kp3_fn(stages: Path, lang: str, fn_name: str, run_tag: str, limit: dict[str, int]) -> str | None:
    """Read and measure the last built code for one function; return None if unavailable."""
    try:
        code = (stages / run_tag / "寫_code.py").read_text(encoding="utf-8")
        if not code.strip():
            return None
        actual, _ = KP._measure_code_for_lang(code, lang, fn_name)
        if actual is None:
            actual, _ = KP._measure_code_for_lang(code, lang, None)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return _format_kp3_line(fn_name, actual, limit) if actual is not None else None


def _collect_kp3_feedback(folder: Path, lang: str, only_list: list[str]) -> str:
    """Auto-collect measured KP3 complexity numbers for targeted `--only` ship-backs."""
    if not only_list:
        return ""
    try:
        stages = data_dir.where() / "stages"
        runs_map = passed_functions.last_runs(folder, None)
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    limit = KP._comfort_for_lang(lang)
    lines = [
        line for fn in only_list if fn in runs_map
        for line in [_measure_kp3_fn(stages, lang, fn, runs_map[fn], limit)] if line
    ]
    if not lines:
        return ""
    return "KP3 measured complexity from last build (do not change function list):\n" + "\n".join(lines)


def _merge_kp3_feedback(folder: Path, lang: str, only_list: list[str], feedback: str) -> str:
    """Combine auto-measured KP3 complexity facts with caller-supplied feedback."""
    parts = [p for p in (_collect_kp3_feedback(folder, lang, only_list), (feedback or "").strip()) if p]
    return "\n\n".join(parts)


def _load_architect_skill_excerpt(lang: str = "python") -> str:
    """Return a concise, tool-free Architect contract aligned with stateless direct/command execution."""
    from zhiyi.pipeline import kp_design
    return (
        "Stateless Zhiyi Architect rules (you have NO shell/filesystem tools; do NOT try to run CLI commands or write /tmp drafts):\n"
        "- The harness automatically runs KP1 check-prep, scaffold-prompts, KP2a check-design, KP2b cold audit, and KP3 AST complexity checks.\n"
        f"- {_complexity_cap_note(lang)}\n"
        f"- {kp_design.DESIGN_ZERO_ARG_RULE}\n"
        "- Prefer basic data representations (lookup dict vs long if/elif chains, stdlib helpers vs nested loops) so every function lands comfortably below the cap without unreadable one-liners.\n"
        "- Never pre-write final product implementation files; output ONLY the requested design/shared-type blocks."
    )


def _pack_context(folder: Path) -> str:
    parts: list[str] = []
    smap = KP.find_structure_map(folder)
    if smap is not None and smap.is_file():
        smap_txt = smap.read_text(encoding="utf-8").strip()
        if len(smap_txt) > 5000:
            smap_txt = smap_txt[:5000] + "\n... (truncated)"
        parts.append(f"## {smap.name}\n{smap_txt}")
    spec_path = zhiyi_paths.find_spec(folder)
    parts.append(f"## {spec_path.name}\n{spec_path.read_text(encoding='utf-8').strip()}")
    ext = zhiyi_paths.find_external_dir(folder)
    if ext.is_dir():
        for p in sorted(ext.rglob("*")):
            if not p.is_file():
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if len(txt) > 4000:
                txt = txt[:4000] + "\n... (truncated)"
            parts.append(f"## {ext.name}/{p.relative_to(ext)}\n{txt.strip()}")
    earlier = passed_functions.earlier_parts(folder)
    if earlier:
        lines = []
        for ep in earlier:
            for fn_name, code, prm in passed_functions.part_functions(ep):
                t = passed_functions.task_of(prm)
                lines.append(f"- [{ep.name}] {passed_functions.signature(code, fn_name)} | gets: {t.get('gets', '')} -> returns: {t.get('returns', '')}")
        if lines:
            parts.append("## 上游單元已有函式\n" + "\n".join(lines))
    return "\n\n".join(parts)


def _valid_case_fns(folder: Path, fns: list[str]) -> list[str]:
    ok = []
    for fn_name in fns:
        p = folder / f"cases_{fn_name}.json"
        if p.is_file():
            try:
                if architect_guards.is_valid_cases_payload(json.loads(p.read_text(encoding="utf-8"))):
                    ok.append(fn_name)
            except Exception:
                pass
    return ok


def _handle_truncation(u: dict, reject: bool = False, is_json: bool = False) -> None:
    warn_msg = architect_guards.check_truncation(u.get("_finish_reason"), u.get("completion_tokens"), is_json)
    if warn_msg:
        print(warn_msg, flush=True)
        if reject:
            raise ValueError(warn_msg)


def run_direct(folder_str: str, feedback: str = "", only_fns: list[str] | None = None) -> str:
    folder = Path(folder_str).expanduser().resolve()
    # check-prep's own "Next: zhiyi architect ..." line would tell you to run what is already running
    prep = KP.check_prep(folder).splitlines()
    print("\n".join(line for line in prep if not line.startswith(("Next:", "下一步："))), flush=True)
    _require_real_structure_map(folder)
    lang = KP.parse_mode(folder)["language"]
    shared_file = {
        "python": "import.txt",
        "rust": "型別.rs",
        "c": "型別.h",
        "typescript": "types.ts",
        "go": "types.go",
    }[lang]
    locked = function_list.record_of(folder)
    law_note = f"\nLocked function list (do NOT add/remove/rename): {locked['函式']}" if locked else ""
    only_list = [x.strip() for x in (only_fns or []) if x.strip()]
    spec_path = zhiyi_paths.find_spec(folder)
    design_fname = _design_name(folder)
    design_path = folder / design_fname
    architect_guards.validate_only_preflight(only_list, design_path.is_file(), design_fname)
    orig_design = design_path.read_text(encoding="utf-8") if (only_list and design_path.is_file()) else ""
    explicit_arch = os.environ.get("JUDGE1_ARCH_BACKEND", "").strip().lower()
    arch_slot = zhiyi_config.get_slot("architect", folder) if not explicit_arch else {}
    use_command = command_backend.is_command_slot(arch_slot)
    if use_command:
        cmd, _ = command_backend.validate_command_slot(arch_slot, label="architect")
        url, model, key = "", "command", "none"
        label = str(arch_slot.get("label") or f"command:{cmd[0]}")
    else:
        url, model, key, label = _backend_cfg()
    use_structured_spec = (model == "gemma4")
    use_structured_cases = (model == "gemma4")
    ctx = _pack_context(folder)

    t0 = time.time()
    tot_in = tot_out = calls = 0

    def _log_usage(in_tok: int, out_tok: int, elapsed_s: float, stage: str, finish: str | None = None) -> None:
        nonlocal tot_in, tot_out
        tot_in += in_tok
        tot_out += out_tok
        call_est = cost_log.estimate_cost_usd("command" if use_command else label, in_tok, out_tok)
        detail = architect_guards.build_usage_detail(stage, finish, only_list, bool(orig_design))
        cost_log.record_usage(
            folder,
            role="architect",
            model=label,
            prompt_tokens=in_tok,
            completion_tokens=out_tok,
            cost_usd=call_est,
            elapsed_s=elapsed_s,
            detail=detail,
        )

    def _call(sys_p: str, usr_p: str, effort: str = "medium", stage: str = "call", reject_truncated: bool = False) -> dict[str, str]:
        nonlocal calls
        calls += 1
        if use_command:
            ct0 = time.time()
            txt, _ = command_backend.run_command_slot(arch_slot, sys_p, usr_p, label="architect")
            _log_usage(0, 0, round(time.time() - ct0, 1), stage)
            return _parse_files(txt)
        txt, u = _chat_text(
            url, model, key, sys_p, usr_p, effort=effort,
            on_usage=lambda i, o, dt_s, fin: _log_usage(i, o, dt_s, stage, fin),
        )
        _handle_truncation(u, reject=reject_truncated, is_json=False)
        return _parse_files(txt)

    def _call_json(sys_p: str, usr_p: str, schema_obj: dict, stage: str = "json") -> dict:
        nonlocal calls
        rf = {"type": "json_schema", "json_schema": schema_obj}
        calls += 1
        txt, u = _chat_text(
            url, model, key, sys_p, usr_p, effort="low", response_format=rf,
            on_usage=lambda i, o, dt_s, fin: _log_usage(i, o, dt_s, stage, fin),
        )
        _handle_truncation(u, reject=False, is_json=True)
        return json.loads(txt)

    # Step 1: Design (shared_file + design_fname)
    if use_structured_spec and not orig_design:
        total_reqs = len(re.findall(r"(?m)^\s*\d+\.\s+", spec_path.read_text(encoding="utf-8")))
        sys1_e4b = (
            f"You are the judge1.0 Architect for unit `{folder.name}` ({lang}). Output ONLY JSON matching the schema.\n"
            f"- {_complexity_cap_note(lang)}\n"
            "- `imports`: stdlib imports and static constants only (NEVER define functions).\n"
            "- `functions`: list every function with `name`, `gets` (comma-separated typed params like `a: str | None, b: int`, always mark `| None` when None is allowed), `returns`, `steps` (exact rules & exact error strings, NO code blocks), `example` (include None/edge cases).\n"
            f"- `req_map`: cover ALL requirements 1..{total_reqs} from {spec_path.name}."
        )
        spec_obj = _call_json(sys1_e4b, f"{ctx}{law_note}\n\n{feedback}\n\nOutput the unit spec JSON now.", arch_structured.spec_schema(True))
        design_md, missing_reqs = arch_structured.render_design_md(folder.name, spec_obj, total_reqs)
        if missing_reqs:
            print(msg("[gemma4 Architect] requirements not covered: {}; regenerating the spec...",
                      "[gemma4 Architect] 需求缺漏 {}，補齊重產規格...").format(missing_reqs), flush=True)
            spec_obj = _call_json(sys1_e4b, f"{ctx}{law_note}\n\nPrevious spec missed requirement IDs: {missing_reqs}. Cover ALL requirements 1..{total_reqs}.", arch_structured.spec_schema(True))
            design_md, _ = arch_structured.render_design_md(folder.name, spec_obj, total_reqs)
        (folder / shared_file).write_text((spec_obj.get("imports") or "").rstrip() + "\n", encoding="utf-8")
        design_path.write_text(design_md, encoding="utf-8")
    else:
        skill_excerpt = _load_architect_skill_excerpt(lang)
        skill_block = f"\n\n### Architect Contract (Stateless Mode)\n{skill_excerpt}\n" if skill_excerpt else ""
        sys1 = (
            f"You are the judge1.0 Architect for unit `{folder.name}` ({lang}).\n"
            f"Output ONLY file blocks formatted as:\n===FILE: {shared_file}===\n...\n===FILE: {design_fname}===\n...\n===END===\n"
            "Critical downstream facts:\n"
            f"- `{shared_file}` MUST contain ONLY shared structs/enums/traits/imports — NEVER define functions in `{shared_file}`.\n"
            f"- Unit size cap: design AT MOST {kp_precheck.max_functions_per_unit() if kp_precheck.max_functions_per_unit() > 0 else 20} functions for this unit (sweet spot: 5–15). NEVER create trivial 1-line wrapper functions (such as enum variant constructors); `check-design` will reject units exceeding the cap.\n"
            f"- Code Builder ONLY sees `{shared_file}` and `prompt_<fn>.txt` (compiled from `{design_fname}`). It NEVER sees `cases_<fn>.json`.\n"
            f"- The test runner checks exact equality (`got == expected`). Any exact string (including `Err(...)` text or output format) you plan to assert in cases MUST be written explicitly in `{design_fname}`.\n"
            "- Each `### <fn>` is compiled and tested in isolation — there is no hidden helper file; list EVERY function you plan to call as its own `### <fn>` with exact single-line headers `- 拿到：...`, `- 交出：...`, `- 要做的事：...`, `- 例子：...`. Always mark nullable params explicitly (e.g. `list | None`) in `- 拿到：` and include None/edge examples in `- 例子：`. Every function (including private helpers) MUST accept and return JSON-serializable values only (use `list` instead of `set`/`tuple`) so `cases_*.json` can verify them. Keep each function small and simple (Rust: <=40 lines, <=10 branches; Python: <=25 lines, <=6 branches).\n"
            "- NEVER write vague 1-line summaries in `- 要做的事：` (e.g. 'calculate streaks'). Because Code Builder is blind to `spec.md` and `cases_*.json`, `- 要做的事：` MUST be a concrete, semicolon-separated step list specifying: exact validation & defaults, exact loops/termination conditions (e.g. 'repeat while X < Y'), exact sibling helper calls (e.g. 'call monthly_cost_cents(sub) instead of re-implementing'), exact rounding rules, and exact return shape.\n"
            f"- MANDATORY Requirement Traceability: `{design_fname}` MUST end with a `## Requirement Coverage` (or `## 要求對到哪個函式`) section mapping EVERY numbered requirement from `{spec_path.name}` to its implementing function(s), e.g.:\n"
            "  `## Requirement Coverage`\n"
            "  `- 1: fn_a`\n"
            "  `- 2: fn_b, fn_c`\n"
            "  Every single clause of every numbered requirement MUST appear explicitly in the mapped function's `- 要做的事：`. `check-design` will reject any missing requirement.\n"
            "- Micro-structure discipline (aligned with `architect` Skill): before writing each function's `- 要做的事：`, mentally compare two basic idioms (e.g., `if/elif/elif` chains vs lookup dict / `vals.count()` / `sum()` / `max()` / comprehensions) and explicitly name the simpler representation in `- 要做的事：` so Code Builder naturally lands well under the line/branch limit without cramming. If one function would exceed 25 lines or 6 branches (e.g. combining two unrelated modes), split it into small sibling functions.\n"
            f"- Before finalizing `{design_fname}`, dry-run one concrete input end-to-end across your functions: if input format and display format differ (e.g. `YYYYMM` vs `YYYY-MM`), state explicitly which function converts it and keep all specs and examples 100% consistent."
            + skill_block
        )
        only_note = (
            f"\nPARTIAL UPDATE ONLY: Output ONLY the revised `### <fn>` sections for {only_list} in `{design_fname}` (and updated `{shared_file}` if needed). All other functions are locked verbatim.\nCurrent {design_fname}:\n{orig_design}"
            if orig_design
            else ""
        )
        effective_feedback = _merge_kp3_feedback(folder, lang, only_list, feedback)
        usr1 = f"{ctx}{law_note}{only_note}\n\n{effective_feedback}\n\nOutput `===FILE: {shared_file}===` and `===FILE: {design_fname}===` now."
        step1_effort = "low" if orig_design else "medium"
        blocks1 = _call(sys1, usr1, effort=step1_effort, stage="design", reject_truncated=True)
        design_block_key = design_fname if design_fname in blocks1 else ("設計.md" if "設計.md" in blocks1 else "design.md")
        if orig_design and design_block_key in blocks1:
            blocks1[design_block_key] = design_patcher.merge_design_sections(orig_design, blocks1[design_block_key], only_list)
        _write_blocks(folder, blocks1, shared_file, design_fname=design_fname)
        if not design_path.is_file():
            raise ValueError(msg(
                "Architect output did not produce {} (got blocks: {}).",
                "Architect 輸出未產出 {}（實際區塊：{}）。",
            ).format(design_fname, sorted(blocks1)))

    # Step 2: Cases (gemma4 走單函式 JSON Schema 多段續跑；DeepSeek 等維持 3 函式一批)
    design_txt = design_path.read_text(encoding="utf-8")
    spec_txt = spec_path.read_text(encoding="utf-8")
    shared_txt = (folder / shared_file).read_text(encoding="utf-8") if (folder / shared_file).is_file() else ""
    all_fns = [f["name"] for f in KP.parse_design_md(design_txt, strict=False)["functions"]]
    target_fns = [f for f in all_fns if f in set(only_list)] if orig_design else all_fns
    sys2 = (
        f"You are the judge1.0 Architect writing test cases for unit `{folder.name}` ({lang}).\n"
        "Output ONLY file blocks formatted as:\n===FILE: cases_<fn>.json===\n{\"函式\": \"<fn>\", \"題\": [{\"名字\": \"...\", \"reqs\": [1], \"參數\": [...], \"預期\": ...}]}\n===END===\n"
        "Rules:\n"
        "- Emit one `===FILE: cases_<fn>.json===` block for EACH requested function (>= 2 cases each).\n"
        "- MANDATORY Requirement & Validation-Rule Coverage: EVERY case object MUST include `\"reqs\": [<int>, ...]` listing the numbered requirement ID(s) from `spec.md` it verifies. Every requirement mapped to `<fn>` in `## Requirement Coverage` MUST have thorough coverage: emit AT LEAST 1 dedicated test case for EACH validation rule, boundary value (min/max/zero/empty/reject-bool/wrong-type), conditional/loop branch ('until', 'while', 'if', multi-step advance, already-satisfied boundary), and cross-function delegation.\n"
        "- For Rust/C, every element of `參數` and `預期` MUST be a valid code expression string matching the exact parameter/return types in `設計.md` and `型別.rs`.\n"
        "- For Python or TypeScript, use strictly valid JSON values (`null`, `true`, `false` — NEVER Python `None`/`True`/`False`).\n"
        "- For Python/TypeScript exception cases, set `預期` to `{\"丟出\": \"<ExcType>\"}` (e.g. `ValueError` in Python or `Error` in TypeScript; OMIT `\"訊息\"` unless that exact message string is written verbatim in `design.md`).\n"
        "- For Go, every element of `參數` and `預期` MUST be a valid Go expression string matching the exact parameter/return types in `design.md` and `types.go`.\n"
        "- ONLY assert exact strings that are explicitly specified in `設計.md`.\n"
        "- Trace EVERY case's `參數` through BOTH `spec.md` and `設計.md` so `預期` never contradicts the spec.\n"
        "- TypeScript only: when an exact `預期` cannot be worked out by hand (floating point, trigonometry, PRNG), NEVER guess numbers. "
        "Write `\"預期\": {\"性質\": [[path, op, operand], ...]}` instead: path is \"\" (whole result) or dot segments (key, index, `*` = every element); "
        "op is one of == != < <= > >= len; operand is a JSON value or {\"參數\": \"<argIndex>[.path]\"} (no `*` in argument path). Every check must hold. "
        "Example: `{\"性質\": [[\"\", \"len\", 2], [\"*.r\", \"<\", {\"參數\": \"0.r\"}], [\"*.x\", \"==\", {\"參數\": \"0.x\"}]]}` (use path `\"\"` with op `\"len\"`, NEVER `[\"len\", \"==\", 2]`). "
        "Keep exact cases wherever the value is hand-computable (e.g. dt 0, empty inputs, errors); use 性質 only for the rest."
    )

    def _emit_cases(fn_list: list[str], resume: bool) -> None:
        if use_structured_cases:
            todo = arch_structured.pending_case_fns(fn_list, _valid_case_fns(folder, fn_list) if resume else [])
            sys2_one = (
                f"You are the judge1.0 Architect writing test cases for ONE function in `{folder.name}` ({lang}).\n"
                "Output ONLY valid JSON matching the schema (>= 2 cases). Match exact parameter count and types from `設計.md`, "
                "and tag every case with `reqs: [<int>, ...]` covering ALL requirements mapped to this function in `## Requirement Coverage`."
            )
            for fn_name in todo:
                usr2_one = f"## {spec_path.name}\n{spec_txt}\n\n## {shared_file}\n{shared_txt}\n\n## 設計.md\n{design_txt}\n\nGenerate JSON test cases ONLY for function `{fn_name}`."
                obj = _call_json(sys2_one, usr2_one, arch_structured.cases_schema(True))
                obj["函式"] = fn_name
                (folder / f"cases_{fn_name}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        else:
            for i in range(0, len(fn_list), 3):
                batch = fn_list[i:i + 3]
                usr2 = f"## {spec_path.name}\n{spec_txt}\n\n## {shared_file}\n{shared_txt}\n\n## 設計.md\n{design_txt}\n\nOutput `cases_<fn>.json` blocks ONLY for these functions: {batch}"
                _write_blocks(folder, _call(sys2, usr2, effort="low", stage="cases"), shared_file, design_fname=design_fname)

    _emit_cases(target_fns, resume=not orig_design)

    # Verify KP2 (at most 1 repair round if check_design fails)
    for attempt in range(2):
        try:
            scaf_msg = KP.scaffold_prompts(folder, overwrite=True, only_fns=only_list if orig_design else None)
            all_now = [f["name"] for f in KP.parse_design_md(design_path.read_text(encoding="utf-8"), strict=False)["functions"]]
            missing_cases = arch_structured.pending_case_fns(all_now, _valid_case_fns(folder, all_now))
            if missing_cases:
                design_txt = design_path.read_text(encoding="utf-8")
                shared_txt = (folder / shared_file).read_text(encoding="utf-8") if (folder / shared_file).is_file() else ""
                _emit_cases(missing_cases, resume=False)
            gate_msg = KP.check_design(folder)
            break
        except ValueError as err:
            if attempt == 1:
                raise
            rep_sys = (
                f"Fix the Key Point 2 check-design error for `{folder.name}` ({lang}). "
                "Output ONLY the modified file blocks using `===FILE: <name>===` ... `===END===`."
            )
            rep_usr = (
                f"Error:\n{err}\n\n{spec_path.name}:\n{spec_txt}\n\nCurrent {shared_file}:\n{shared_txt}\n\nCurrent {design_fname}:\n{design_txt}\n\n"
                f"Existing case files: {sorted(p.name for p in folder.glob('cases_*.json'))}"
            )
            rep_blocks = _call(rep_sys, rep_usr, effort="low", stage="repair")
            rep_dkey = design_fname if design_fname in rep_blocks else ("設計.md" if "設計.md" in rep_blocks else "design.md")
            if orig_design and rep_dkey in rep_blocks:
                rep_blocks[rep_dkey] = design_patcher.merge_design_sections(orig_design, rep_blocks[rep_dkey], only_list)
            _write_blocks(folder, rep_blocks, shared_file, design_fname=design_fname)
            design_txt = design_path.read_text(encoding="utf-8")
            shared_txt = (folder / shared_file).read_text(encoding="utf-8") if (folder / shared_file).is_file() else ""

    dt = round(time.time() - t0, 1)
    est = cost_log.estimate_cost_usd(label if not use_command else "command", tot_in, tot_out)
    mode_tag = zhiyi_config.msg(" | only=", "｜only=") + ",".join(only_list) if orig_design else ""
    return (
        f"{scaf_msg}\n{gate_msg}\n"
        + zhiyi_config.msg(
            f"[Direct Architect done | model: {label}{mode_tag} | calls: {calls} | time: {dt}s | tokens: in={tot_in:,} out={tot_out:,} | est: ${est:.4f}]",
            f"[Direct Architect 完成｜模型：{label}{mode_tag}｜呼叫：{calls} 次｜耗時：{dt}s｜tokens: in={tot_in:,} out={tot_out:,}｜估計：${est:.4f}]",
        )
    )


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(msg("usage: python3 -m zhiyi.pipeline.architect_direct <unit folder> [--only fn1,fn2] [notes]",
                     "用法：python3 -m zhiyi.pipeline.architect_direct <單元資料夾> [--only fn1,fn2] [說明]"))
    folder_arg = args[0]
    only_fns = None
    rest = []
    i = 1
    while i < len(args):
        if args[i] == "--only" and i + 1 < len(args):
            only_fns = [x.strip() for x in args[i + 1].split(",") if x.strip()]
            i += 2
        elif args[i].startswith("--only="):
            only_fns = [x.strip() for x in args[i].split("=", 1)[1].split(",") if x.strip()]
            i += 1
        else:
            rest.append(args[i])
            i += 1
    try:
        print(run_direct(folder_arg, " ".join(rest).strip(), only_fns=only_fns))
    except Exception as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
