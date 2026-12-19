# 3 Operating Modes & Model Setup (v0.2.0)

> **English** | [繁體中文](models.zh-TW.md) · See [AI Agent Playbook](agent-playbook.md) for the 1-page KP1–KP4 table.

## Mode 1: Host Agent Lightweight Gate Mode (Zero-API / MCP)

Use Zhiyi directly inside **Antigravity / Gemini**, **Claude Code**, or **Cursor** via CLI or `zhiyi mcp`. The host agent orchestrates; Zhiyi enforces deterministic gates (`bwrap` sandbox, complexity caps, verbatim citation checks, fingerprint decisions) with **zero extra API cost**.

### Zero-History Dispatch Rule

Sharing one long conversation history across roles is a burden: it introduces context pollution, confirmation bias, token bloat, and accidental `cases.json` leakage. Always isolate downstream roles:

| Role | Inherit Main Chat History? | Recommended Execution |
|---|---|---|
| **Maintainer** | **Yes** | Stays in main chat with the human (`spec.md`, `acceptance.json`, `zhiyi decide`). |
| **Architect** | **No (fresh context)** | Fresh subagent with only `spec.md`, signed `decisions.json`, and minimal unit slice. |
| **Cold Auditor / Overall Auditor** | **Forbidden (zero-history)** | Cold, zero-history subagent reading only target files and `FactEnvelope`. |
| **Code Builder** | **Forbidden (zero-history)** | Single-turn, zero-history subagent (or `model_client` empty temp dir) reading only `prompt_<fn>.txt` — **one function per session**, never `cases.json`. |

> **Host Agent Preset Rule (No Cheating):** Always check `zhiyi config show` and the user's configured model presets first. Never silently fall back to your own host subagents or hand-write unit code as Maintainer when the user configured a specific model or `local_zone` preset. If a preset model fails, stop and report the diagnosis to the human.

> **Pre-PR Cross-Vendor Rule:** Always run your final pre-PR audit (`Overall Auditor` / `zhiyi audit --mode diff`) on a **different model brand/family** than the model that authored the code (e.g., Gemini authoring → Claude or DeepSeek auditing). Same-family base models share blind spots even with zero history (independently trained CPT-LoRA models explicitly verified by the human are the only exception for KP2b `Cold Auditor`).

---

## Mode 2: All Cloud API Mode (DeepSeek / OpenRouter / OpenAI-Compatible)

`zhiyi.runner.model_client.dispatch_role_call` natively supports `backend_type="api"`:

```python
from zhiyi.runner import dispatch_role_call

backend = {
    "type": "api",
    "name": "deepseek",
    "base_url": "https://api.deepseek.com/v1",  # or OpenRouter / local proxy
    "model": "deepseek-chat",
    "api_key_env": "DEEPSEEK_API_KEY",
    "timeout": 120.0,
}

res = dispatch_role_call(
    role="code_builder",
    prompt=prompt_fn_text,
    context_bundle={"prompt_fn": prompt_fn_text},
    backend=backend,
    file_paths=["prompt_fn.txt"],
)
```

> **CLI subscription backends (`type: "cli"`)**: `claude_cli` and `ollama_cli` support tool-disabled single-turn isolation for `code_builder`. Backends that cannot physically disable tools (`codex_cli`, `gemini_cli`, or unknown CLIs) fail closed when assigned to `code_builder`.

---

## Mode 3: Hybrid Mode (Cloud + Local `llama-server` via `local_zone`)

Keep high-reasoning roles (`Architect`, `Auditor`) on Cloud API, and offload single-function `Code Builder` calls to a local GPU guarded by `zhiyi.plugins.local_zone` (3 compute invariants: `token_budget_hard_stop`, `slot_state_reset`, `honest_truncation_timeout`).

### 1. Start `llama-server` with required flags

```bash
llama-server \
  -m /path/to/model.gguf \
  --host 127.0.0.1 --port 8071 \
  -c 8192 -ngl 99 -np 1 \
  --slots --slot-save-path /tmp/llama_slots \
  --jinja
```

- **`--slots --slot-save-path <dir>` is required**: Without it, `POST /slots/0?action=erase` returns HTTP `501 Not Implemented` and `local_zone` fails closed (`slot_state_not_reset`).
- **`--jinja` enables `/apply-template`**: `model_client` defaults to `use_apply_template=True`, so callers pass plain text and `local_zone` renders the model's native GGUF chat template (e.g. Gemma 4 `<|turn>`).
- **Reasoning models (e.g. Gemma 4)**: Add `--reasoning-budget 0` for fast, clean Code Builder outputs without `<|thought>` drafts.

### 2. Dispatch with native `backend_type="local_zone"`

```python
import hashlib
from zhiyi.runner import dispatch_role_call

prefix_sha = hashlib.sha256(prompt_fn_text[:64].encode("utf-8")).hexdigest()
local_backend = {
    "type": "local_zone",
    "name": "local_gpu",
    "base_url": "http://127.0.0.1:8071",
    "model": "gemma-4-12B-it",
    "prefix_sha256": prefix_sha,
    "max_output_tokens": 1024,
    "timeout": 90.0,
    "station_cfg": {
        "max_tokens": 4096,
        "slots": 1,
        "lifecycle": "on_demand",
        "expected_model": "gemma-4-12B-it",
        "expected_prefix_sha256": prefix_sha,
    },
}
```
