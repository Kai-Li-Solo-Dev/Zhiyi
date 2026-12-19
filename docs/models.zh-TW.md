# 三種運作模式與模型設定（v0.2.0）

> [English](models.md) | **繁體中文** · 一頁式 KP1–KP4 總表請先看 [AI Agent 操作手冊](agent-playbook.zh-TW.md)。

## 模式 1：Host Agent 輕量閘門模式（零額外 API / MCP）

直接在 **Antigravity / Gemini**、**Claude Code** 或 **Cursor** 內透過 CLI 或 `zhiyi mcp` 使用 Zhiyi。由主代理負責編排，Zhiyi 以**零額外 API 成本**強制執行所有確定性閘門（`bwrap` 沙箱、複雜度上限、逐字引文查核、指紋決議帳本）。

### 零歷史派發規則（Zero-History Dispatch Rule）

多個角色共用同一段長對話歷史是負擔（context 汙染、自我確認偏誤、token 膨脹、洩漏 `cases.json`）。下游角色一律隔離：

| 角色 | 可繼承主對話歷史？ | 建議執行方式 |
|---|---|---|
| **Maintainer** | **是** | 留在主對話與人類協作（`structure_map.md`、`spec.md`、`acceptance.json`、`zhiyi decide`）。 |
| **Architect** | **否（全新對話）** | 零歷史 subagent，只讀 `spec.md`、已簽核 `decisions.json` 與最小單元切片。 |
| **Cold Auditor / Overall Auditor** | **禁止（零歷史）** | 冷啟動、零歷史 subagent，只讀目標檔案與 `FactEnvelope`。 |
| **Code Builder** | **禁止（零歷史）** | 單輪、零歷史、停用工具的 subagent（或 `model_client` 空暫存目錄），只讀 `prompt_<fn>.txt`——**每次 session 只寫一個函式**，絕不可看 `cases.json`。 |

> **Host Agent Preset 守則（禁止偷吃步）**：開工前務必先看 `zhiyi config show` 與使用者指定的模型 preset。只要使用者已指定模型或 `local_zone`，**嚴禁擅自改用自己的 host subagent 或由 Maintainer 自己代寫程式碼**。若 preset 模型卡住或寫不出來，停下來把診斷回報給人類。

> **PR 前跨廠商冷審規則**：最終 PR 前全局審查（`Overall Auditor` / `zhiyi audit --mode diff`）務必使用與寫碼作者**不同廠牌／家族的模型**（例如 Gemini 寫碼 → Claude 或 DeepSeek 審查）。同家族原版模型就算零歷史仍會共用盲點（KP2b `Cold Auditor` 僅在人類明確驗證過獨立訓練的 CPT-LoRA 模型時例外）。

---

## 模式 2：全雲端 API 模式（DeepSeek / OpenRouter / OpenAI 相容）

`zhiyi.runner.model_client.dispatch_role_call` 原生支援 `backend_type="api"`：

```python
from zhiyi.runner import dispatch_role_call

backend = {
    "type": "api",
    "name": "deepseek",
    "base_url": "https://api.deepseek.com/v1",  # 或 OpenRouter / 本機 proxy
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

> **訂閱制 CLI 後端（`type: "cli"`）**：`claude_cli` 與 `ollama_cli` 支援 `code_builder` 的停用工具單輪隔離；無法物理停用工具的 CLI（`codex_cli`、`gemini_cli` 或未知 CLI）指派給 `code_builder` 時會直接 fail-closed。

---

## 模式 3：混合模式（雲端 ＋ 本機 `llama-server` 透過 `local_zone`）

把高推理角色（`Architect`、`Overall Auditor`）留在雲端，把單函式 `Code Builder`（或經訓練的 CPT-LoRA `Cold Auditor`）卸載到本機 GPU，由 `zhiyi.plugins.local_zone` 守住 3 條算力底線（`token_budget_hard_stop`、`slot_state_reset`、`honest_truncation_timeout`）。

### 1. 以必要參數啟動 `llama-server`

```bash
llama-server \
  -m /path/to/model.gguf \
  --host 127.0.0.1 --port 8071 \
  -c 8192 -ngl 99 -np 1 \
  --slots --slot-save-path /tmp/llama_slots \
  --jinja
```

- **`--slots --slot-save-path <dir>` 為必填**：缺少此參數時 `POST /slots/0?action=erase` 會回傳 HTTP `501 Not Implemented`，`local_zone` 會 fail-closed（`slot_state_not_reset`）。
- **`--jinja` 啟用 `/apply-template`**：`model_client` 預設 `use_apply_template=True`，呼叫端傳純文字即可由 `local_zone` 套用模型原生 GGUF chat template。
- **推理模型（如 Gemma 4）**：加上 `--reasoning-budget 0` 可避免 `<|thought>` 草稿拖慢單函式輸出。

### 2. 以原生 `backend_type="local_zone"` 派發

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
