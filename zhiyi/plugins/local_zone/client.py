"""Thin HTTP client for llama-server guarded by gate_core invariants."""

import re
from typing import Any

from zhiyi.plugins.local_zone import gate_core
from zhiyi.plugins.local_zone._http import _join_url, _request_json

_THINK_BLOCK_RE: re.Pattern[str] = re.compile(
    r"(?:<\|thought>.*?<thought\|>|<think>.*?</think>)", re.DOTALL
)


def strip_thinking_blocks(text: str) -> str:
    """Remove <|thought>...<thought|> and <think>...</think> spans and strip whitespace."""
    return _THINK_BLOCK_RE.sub("", text).strip()


def health_check(base_url: str, timeout_s: float = 5.0) -> dict[str, Any]:
    """Query llama-server /health endpoint."""
    data, timed_out, err = _request_json(_join_url(base_url, "/health"), "GET", None, timeout_s)
    if data is None:
        return {"ok": False, "status": "timeout" if timed_out else "unreachable", "detail": err}
    status = str(data.get("status", "ok"))
    return {"ok": status == "ok", "status": status, "detail": ""}


def apply_template(
    base_url: str, messages: list[dict[str, str]], timeout_s: float = 10.0
) -> dict[str, Any]:
    """Render chat messages via llama-server /apply-template (fail-closed)."""
    if not isinstance(messages, list) or not messages or any(
        not isinstance(m, dict)
        or not isinstance(m.get("role"), str) or not m["role"].strip()
        or not isinstance(m.get("content"), str)
        for m in messages
    ):
        return {"ok": False, "prompt": "", "timed_out": False, "error": "invalid_messages"}
    data, timed_out, err = _request_json(
        _join_url(base_url, "/apply-template"), "POST", {"messages": messages}, timeout_s
    )
    if data is None or not isinstance(data.get("prompt"), str) or not data["prompt"]:
        return {
            "ok": False, "prompt": "", "timed_out": timed_out,
            "error": err or "invalid_apply_template_response",
        }
    return {"ok": True, "prompt": data["prompt"], "timed_out": False, "error": ""}


def tokenize(base_url: str, content: str, timeout_s: float = 10.0) -> dict[str, Any]:
    """Count tokens for a prompt via llama-server /tokenize."""
    data, timed_out, err = _request_json(
        _join_url(base_url, "/tokenize"), "POST", {"content": content}, timeout_s
    )
    if data is None or not isinstance(data.get("tokens"), list):
        return {
            "ok": False, "tokens": [], "count": 0,
            "timed_out": timed_out, "error": err or "invalid_tokenize_response",
        }
    tokens = data["tokens"]
    return {"ok": True, "tokens": tokens, "count": len(tokens), "timed_out": False, "error": ""}


def reset_slot(base_url: str, slot_id: int = 0, timeout_s: float = 10.0) -> dict[str, Any]:
    """Erase KV slot state via llama-server /slots/{slot_id}?action=erase."""
    data, timed_out, err = _request_json(
        _join_url(base_url, f"/slots/{slot_id}?action=erase"), "POST", {}, timeout_s
    )
    if data is None:
        hint = (
            " (hint: start llama-server with --slot-save-path to enable slot erase)"
            if "501" in err or "Not Implemented" in err
            else ""
        )
        return {
            "ok": False, "slot_id": slot_id, "slot_reset_confirmed": False,
            "timed_out": timed_out, "error": f"{err}{hint}",
        }
    return {"ok": True, "slot_id": slot_id, "slot_reset_confirmed": True, "timed_out": False, "error": ""}


def _fail_closed_result(
    pre_flight: dict[str, Any] | None, raw_post: dict[str, Any], max_tokens: int
) -> dict[str, Any]:
    post = gate_core.evaluate_post_flight(raw_post, max_tokens)
    reasons = list(post["failure_reasons"])
    if pre_flight is not None:
        reasons = list(dict.fromkeys([*pre_flight["reasons"], *reasons]))
    return {
        "ok": False, "content": "", "pre_flight": pre_flight,
        "post_flight": post, "failure_reasons": reasons, "envelope": post["envelope"],
    }


def _build_completion_payload(
    prompt: str, slot_id: int, prompt_tokens: int, max_tokens: int,
    grammar: str | None, max_output_tokens: int | None, stop: list[str] | None,
    reasoning_budget: int | None = None,
) -> dict[str, Any]:
    remaining = max(1, max_tokens - prompt_tokens)
    n_predict = (
        min(max_output_tokens, remaining)
        if isinstance(max_output_tokens, int) and max_output_tokens > 0
        else remaining
    )
    payload: dict[str, Any] = {
        "prompt": prompt, "id_slot": slot_id, "cache_prompt": True, "n_predict": n_predict,
    }
    if stop:
        payload["stop"] = list(stop)
    if grammar is not None:
        payload["grammar"] = grammar
    if reasoning_budget is not None:
        if type(reasoning_budget) is not int or reasoning_budget < 0:
            raise ValueError("reasoning_budget must be a non-negative int")
        payload["reasoning_budget"] = reasoning_budget
    return payload


def _dispatch_completion(
    base_url: str, prompt: str, slot_id: int, grammar: str | None, timeout_s: float,
    pre: dict[str, Any], prompt_tokens: int, max_tokens: int,
    max_output_tokens: int | None = None, stop: list[str] | None = None,
    reasoning_budget: int | None = None, strip_thinking: bool = True,
) -> dict[str, Any]:
    payload = _build_completion_payload(
        prompt, slot_id, prompt_tokens, max_tokens, grammar, max_output_tokens, stop,
        reasoning_budget=reasoning_budget,
    )
    data, timed_out, err = _request_json(_join_url(base_url, "/completion"), "POST", payload, timeout_s)
    if data is None:
        raw_fail = {
            "prompt_tokens": prompt_tokens, "timed_out": timed_out,
            "network_error": not timed_out, "error": err,
        }
        return _fail_closed_result(pre, raw_fail, max_tokens)
    post = gate_core.evaluate_post_flight(data, max_tokens)
    raw_content = str(data.get("content", "")) if post["ok"] else ""
    content = strip_thinking_blocks(raw_content) if (post["ok"] and strip_thinking) else raw_content
    return {
        "ok": post["ok"], "content": content, "pre_flight": pre, "post_flight": post,
        "failure_reasons": post["failure_reasons"], "envelope": post["envelope"],
    }


def _preflight_block_result(
    pre: dict[str, Any], reset_res: dict[str, Any], prompt_tokens: int, max_tokens: int
) -> dict[str, Any]:
    err = reset_res.get("error", "")
    detail = err if (not reset_res.get("slot_reset_confirmed") and err) else pre["reasons"][0]
    res = _fail_closed_result(pre, {"prompt_tokens": prompt_tokens, "error": detail}, max_tokens)
    if err and err not in res["failure_reasons"]:
        res["failure_reasons"].append(err)
    return res


def _resolve_prompt(
    base_url: str, prompt: str, messages: list[dict[str, str]] | None,
    ctrl_timeout: float, max_tokens: int,
) -> tuple[str | None, dict[str, Any] | None]:
    if messages is None:
        if not isinstance(prompt, str) or not prompt.strip():
            raw_err = {"timed_out": False, "network_error": False, "error": "invalid_prompt"}
            return (None, _fail_closed_result(None, raw_err, max_tokens))
        return (prompt, None)
    tpl = apply_template(base_url, messages, timeout_s=ctrl_timeout)
    if not tpl["ok"]:
        is_net = tpl["error"].startswith(("network_error", "HTTP "))
        raw_err = {"timed_out": tpl["timed_out"], "network_error": is_net, "error": tpl["error"]}
        return (None, _fail_closed_result(None, raw_err, max_tokens))
    return (tpl["prompt"], None)


def _run_preflight(
    base_url: str, cfg: dict[str, Any], effective_prompt: str,
    actual_prefix_sha256: str, actual_model: str,
    slot_id: int, reset_before_call: bool, ctrl_timeout: float,
) -> tuple[dict[str, Any] | None, int, dict[str, Any] | None]:
    max_tokens = cfg["max_tokens"]
    tok = tokenize(base_url, effective_prompt, timeout_s=ctrl_timeout)
    if not tok["ok"]:
        raw_err = {
            "timed_out": tok["timed_out"], "network_error": not tok["timed_out"], "error": tok["error"],
        }
        return (None, 0, _fail_closed_result(None, raw_err, max_tokens))
    reset_res = (
        reset_slot(base_url, slot_id=slot_id, timeout_s=ctrl_timeout)
        if reset_before_call
        else {"slot_reset_confirmed": False, "error": ""}
    )
    pre = gate_core.evaluate_pre_flight(
        cfg, tok["count"], actual_prefix_sha256, actual_model, reset_res["slot_reset_confirmed"]
    )
    if not pre["allowed"]:
        return (None, tok["count"], _preflight_block_result(pre, reset_res, tok["count"], max_tokens))
    return (pre, tok["count"], None)


def complete_guarded(
    base_url: str,
    station_cfg: dict[str, Any],
    prompt: str,
    actual_prefix_sha256: str,
    actual_model: str,
    slot_id: int = 0,
    reset_before_call: bool = True,
    grammar: str | None = None,
    timeout_s: float = 60.0,
    max_output_tokens: int | None = None,
    stop: list[str] | None = None,
    messages: list[dict[str, str]] | None = None,
    reasoning_budget: int | None = None,
    strip_thinking: bool = True,
) -> dict[str, Any]:
    """Run /apply-template (when messages given), pre-flight invariants, /completion, and post-flight."""
    if type(strip_thinking) is not bool:
        raise ValueError("strip_thinking must be a bool")
    if reasoning_budget is not None and (type(reasoning_budget) is not int or reasoning_budget < 0):
        raise ValueError("reasoning_budget must be a non-negative int")
    cfg = gate_core.validate_station_config(station_cfg)
    max_tokens = cfg["max_tokens"]
    ctrl_timeout = min(timeout_s, 10.0)
    effective_prompt, tpl_err = _resolve_prompt(base_url, prompt, messages, ctrl_timeout, max_tokens)
    if tpl_err is not None:
        return tpl_err
    pre, tok_count, pre_err = _run_preflight(
        base_url, cfg, effective_prompt or "", actual_prefix_sha256, actual_model,
        slot_id, reset_before_call, ctrl_timeout,
    )
    if pre_err is not None:
        return pre_err
    return _dispatch_completion(
        base_url, effective_prompt, slot_id, grammar, timeout_s, pre, tok_count, max_tokens,
        max_output_tokens=max_output_tokens, stop=stop,
        reasoning_budget=reasoning_budget, strip_thinking=strip_thinking,
    )
