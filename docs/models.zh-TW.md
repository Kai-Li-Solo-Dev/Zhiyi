# 模型、Slot 與作者配置

> 從主 README 移出。所有 slot 都與模型無關；本頁只是建議，不是必要條件。

## 模型與成本

每個產線角色都是 `zhiyi.toml` 裡的一個 slot，每個 slot 都可以使用：

- **OpenAI 相容 API**（DeepSeek、OpenRouter、OpenAI 等），
- **訂閱制 CLI**（`mode = "command"`，例如 `claude -p`），在空的暫存目錄中執行，或
- **本機 `llama-server`**，例如配套的 [Gemma 4 CPT-LoRA adapters](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA)（Apache 2.0）。

> **本機模型的結果取決於 CPT-LoRA 訓練。** 這個 repo 裡所有本機模型的執行（例如 [`local-vault-hybrid`](../examples/local-vault-hybrid/) 和 [`focus-log`](../examples/focus-log/)）用的都是這組持續預訓練 adapters，不是原版 Gemma 4。在作者的實測中，未訓練的原版模型在 Zhiyi 各角色裡表現不同：會陷入思考迴圈，也無法穩定遵守角色的輸出格式。如果你接上未訓練的本機模型，結果會不一樣。

產線成本（Architect + Auditor + Builder）通常是**每個單元幾美分**；`zhiyi cost` 會從已提交的 `usage.jsonl` 算出精確數字。**真正的大部分成本是你的 Maintainer 代理對話**，這部分不是由 Zhiyi 執行或計費（在 `local-vault` benchmark 中，它用掉的 token 約是產線的 3 倍）。本機 adapters 的訓練筆記見 [`lora-data-concept.zh-TW.md`](lora-data-concept.zh-TW.md)。

## 切換模型（`zhiyi models`）

不用手動編輯 `[models.*]` 表格。直接執行 `zhiyi models use <預設>`（不加 `--slot`）會一次切換**全部三個產線角色**（`architect`、`auditor`、`builder`）；加上 `--slot all` 則連選用的 Overall Auditor（`gate`）一起設定。

### 全雲端一鍵預設

| 目標 | 指令 | 認證方式 |
|---|---|---|
| **全 Claude**（訂閱制 CLI） | `zhiyi models use claude-cli` | Claude Code 訂閱（不需 API Key） |
| **全 Claude**（經 OpenRouter API） | `zhiyi models use openrouter --model anthropic/<claude-model>` | `export OPENROUTER_API_KEY=...` |
| **全 Gemini**（訂閱制 CLI） | `zhiyi models use gemini-cli` | Gemini CLI 登入（不需 API Key） |
| **全 Gemini**（Google API） | `zhiyi models use gemini --model <gemini-model>` | `export GEMINI_API_KEY=...` |
| **全 Grok**（xAI API） | `zhiyi models use xai --model <grok-model>` | `export XAI_API_KEY=...` |
| **全 OpenAI**（API／Codex CLI） | `zhiyi models use openai --model <gpt-model>` 或 `zhiyi models use codex-cli` | `export OPENAI_API_KEY=...`／Codex 登入 |
| **全 DeepSeek**（API） | `zhiyi models use deepseek` | `export DEEPSEEK_API_KEY=...` |
| **任選雲端模型**（OpenRouter） | `zhiyi models use openrouter --model <vendor/model>` | `export OPENROUTER_API_KEY=...` |

```bash
zhiyi models                                        # 每個角色用什麼、能不能用
zhiyi models use claude-cli --slot all              # architect、auditor、builder 連同 gate -> `claude -p`
zhiyi models use ollama --model <模型名> --slot builder   # 只把 Builder 換成本機 Ollama
zhiyi models use custom --url <https://.../v1/chat/completions> --model <模型名> --key-env MY_KEY
zhiyi models use claude-cli --slot gate             # 只設選用的 Overall Auditor（整體審查）
```

每個角色都可以用不同家。用 `--slot` 一個一個設，或用 `角色=預設[:模型]` 一行設完：

```bash
zhiyi models use architect=deepseek builder=ollama:qwen3 auditor=gemini-cli gate=claude-cli
```

角色：`architect`（Architect）、`builder`（Code Builder）、`auditor`（KP2b 規格稽核）、`gate`（Overall Auditor 整體審查）。
寫入前會先檢查每一個角色，任何一項有錯就什麼都不改。要用 `--url` / `--key-env` 請用單一角色寫法。
slot 有指定 key（`api_key_env`）時，只會用那個 key，不會拿別家的 key。

預設：`claude-cli`、`codex-cli`、`gemini-cli`（不需 API Key）、`deepseek`、`openai`、`gemini`、`xai`、`openrouter`、
`ollama`、`custom`。`--slot` 可填以逗號分隔的 `architect,auditor,builder,gate`，或填 `all`（預設為前三個）。
只會改寫要切換的表格，其他設定和註解都保留，舊檔留成 `zhiyi.toml.bak`。這樣設定的 Builder，會被 `mode.txt` 寫
`writer: deepseek` 或 `writer: config` 的單元使用。本頁其餘部分說明這些預設實際寫入什麼。

## Slot 模式

`zhiyi.toml` 裡的每個模型 slot 都支援以下三種模式之一：

- **標準模式（雲端，不需 GPU）**：把 slot 指向任何 OpenAI 相容 API（DeepSeek、OpenRouter、OpenAI、Anthropic 代理等）。
- **訂閱制 CLI（`mode = "command"`）**：例如 `command = ["claude", "-p", "--tools", ""]`，或 Codex / Gemini CLI 的非互動參數（見 `zhiyi.toml.example`）。Zhiyi 透過 `stdin` 傳入 prompt，每次呼叫都在全新的空暫存目錄中以 `shell=False` 執行，確保 Builder 看不到 `cases_*.json`，再從 `stdout` 讀取結果。*自動化使用前，請先確認你的訂閱服務條款與速率限制。*
- **混合本機模式**：把 `auditor` 和 `builder` 放到本機 `llama-server` 端點（例如 Gemma 4 12B / E4B CPT-LoRA），邊際成本 $0，也能離線使用。

`zhiyi build-unit` 送出函式時，由單元 `mode.txt` 裡的 `writer` 決定用哪個 Builder：
- `writer: config`：只用 `[models.builder]` slot（上面任一種模式都可以：訂閱制 CLI、OpenAI 相容 url、本機 server）。slot 沒設定時，送出會直接報錯停下，不會改用別的模型。不是下面這些預設的 Builder，都用這個。
- `gemma4` / `gemma4-e4b` / `gemma4-base`：作者的本機預設。
- `deepseek`：雲端路徑（名字是歷史留下的，任何模型都可以）：用 `[models.builder]` slot。slot 沒設定時，送出會停下並提示 `zhiyi models`，不再退回內建端點。本機預設拿不到 GPU 時，會退回這條路徑。`init-unit` 預設寫的就是這個值。

執行紀錄（`場.jsonl`）會記下實際用的是哪個模型。

## 如何快速接上自己的訂閱制 AI CLI（`mode = "command"`）

只要指令符合以下 **3 個條件**，任何 AI CLI（Claude Code、Codex、Gemini CLI 或自訂腳本）都能直接接進 `zhiyi.toml`：
1. **非互動 stdin → stdout**：從標準輸入讀 prompt，直接把純文字回覆印到標準輸出。
2. **關閉所有讀寫／終端機工具**：確保 Builder 看不到 `cases_*.json`、Auditor 保持唯讀。
3. **隔離個人全域規則／hook**：不載入個人全域記憶檔，讓每個槽位保持中立。

**已實機驗證的 Claude Code 設定**（`examples/dogfood-precheck/` 與 `[models.gate]` 實測通過）：
```toml
[models.gate] # 同樣可用於 architect、auditor、builder（builder 需在 mode.txt 設 writer: config）
mode = "command"
command = ["claude", "-p", "--tools", "", "--setting-sources", "project"]
```

**寫進 `zhiyi.toml` 前的 1 秒自測指令**：
```bash
printf "Reply with exactly: OK\n" | <你的 CLI 指令>
```
只要能乾淨印出 `OK`、結束碼 0、且不會去讀寫檔案，把該指令照抄進 `command = [...]` 再跑一次 `zhiyi doctor` 就能用。

## 各角色推薦配置

| 角色 | 推薦 | 原因 |
|---|---|---|
| **Lead / Maintainer** | 前沿長上下文模型（Gemini、Claude、GPT） | 需要長上下文理解力來審閱 `structure-map` 和操作 CLI；絕不花 token 親手寫單元程式碼。 |
| **Architect** | 高性價比推理 API（例如 DeepSeek） | 需要乾淨的拆解能力與 JSON 測試案例設計，不需要長對話紀錄。 |
| **Auditor（KP2b）** | 本機 Gemma 4 12B CPT-LoRA，或另一個雲端模型 | 必須冷啟動且獨立（沒有對話紀錄），不需要旗艦模型。見 [12B 原版 vs CPT 實測筆記](../benchmarks/cpt-auditor-ab/README.zh-TW.md)。 |
| **Builder（KP3）** | 本機 Gemma 4 E4B CPT-LoRA，或 DeepSeek 備援 | 範圍很窄的單一函式盲建，不需要旗艦模型。 |
| **Overall Auditor（整體審查，`[models.gate]`）** | 唯讀無狀態前沿 CLI（例如 `claude -p --tools ""`） | 在進 KP1 前跑 `zhiyi gate map`（`PASS / BLOCK`，次要提醒不擋）、開 PR 前跑 `zhiyi gate diff`（`PASS / FAIL / UNSURE`）；無對話紀錄、不給改寫方案，只看整體合不合與重大問題。 |
| **Scout / Log 濾網** | 本機 12B 或便宜快速的雲端模型 | 機械式 AST 壓縮與失敗日誌過濾（`zhiyi gate log`），讓 Maintainer 的上下文保持精簡。 |

## 作者日常配置

硬體：AMD Ryzen 5 3500X（6 核）、32 GB RAM、RTX 3060（12 GB）+ RTX 2060（6 GB）、Linux（Omarchy / Arch 系）。

| 角色 | 模型 | 執行位置 | 邊際成本 |
|---|---|---|---|
| Lead / Maintainer | Gemini 4 Neon（Antigravity CLI） | 雲端訂閱 | 訂閱費 |
| Architect | DeepSeek V4.1（`deepseek/deepseek-v4.1-flash-1017`） | OpenRouter | 每單元約 $0.004–$0.01 |
| Cold Auditor | Gemma 4 12B CPT-LoRA（`Q4_K_M`） | RTX 3060，透過 `llama-server`（按需載入，閒置 5 分鐘卸載） | $0 |
| Builder | DeepSeek V4.1（或本機 RTX 2060 Gemma 4 E4B CPT-LoRA `Q4_K_M`） | OpenRouter／本機 `llama-server` | 每次幾美分／$0 |
| Overall Auditor（`[models.gate]`） | Claude CLI（`claude -p --tools "" --setting-sources project`） | 雲端訂閱 | 訂閱費 |
| Scout / Log 濾網 | Gemma 4 12B（或 DeepSeek） | 本機／雲端 | $0 |

### 也實測過：用 Claude Code 當 Maintainer（2026-12-10）

`precheck_all` 重建（[案例紀錄](../examples/dogfood-precheck/CASE_STUDY.zh-TW.md)）所有雲端角色都用 Claude，用來展示這套配置用 Claude 也能跑：

| 角色 | 模型 | 執行位置 | 邊際成本 |
|---|---|---|---|
| Lead / Maintainer | Claude Code | 雲端訂閱 | 訂閱費 |
| Architect | Claude，`mode = "command"`（`claude -p --tools "" --setting-sources project`） | 同一個訂閱 | 無法計量 |
| Cold Auditor | Gemma 4 12B CPT-LoRA | RTX 3060，本機 | $0 |
| Builder | Claude，`mode = "command"`，單元 `mode.txt`：`writer: config` | 同一個訂閱 | 無法計量 |

實際用起來：
- **能跑**：5 個單元、40 個函式，`precheck_all` CC 59 → 4。Architect 每次 69–264 秒。
- **讓 CLI 保持中立。** 裸的 `claude -p` 仍會載入你個人的 `CLAUDE.md` 和 hooks。加 `--setting-sources project` 就會拿掉；`--bare` 則會把計費改成 API key。設定方式見上面的〈如何快速接上自己的訂閱制 AI CLI〉。
- **看不到花費。** 產線 64 次呼叫裡有 51 次走訂閱，所以 `zhiyi cost` 顯示 `sub (n/a)`，不是價格。API slot 可以算到美分。
- **Maintainer 仍然需要人喊停。** Claude Code 一開始沒討論就一口氣寫完結構圖、spec 和 golden 案例，接著想把舊行為鎖起來當證明。在呼叫任何模型之前，人喊停了大約十次。同一個下午，Antigravity（Gemini）走的是另一種捷徑：自己手寫功能、跳過 KP1–KP4。並排比較：[兩個 Maintainer](case-studies/two-maintainers.md)。
- **新路徑會找到 harness 的 bug。** 用訂閱制 CLI 當 Builder，碰到以前沒人碰過的 bug：`writer:` 被忽略（現在有 `writer: config`，PR #50），`build-unit` 忽略 `[models.builder]`（PR #49）。

### 也實測過：每個角色都用 Claude，TypeScript 小遊戲（2026-12-12）

把一個給幼兒玩的 canvas 遊戲（原本是一個 HTML 檔）重做成 6 個 TypeScript 單元，**每個角色**都用
Claude：Maintainer（Claude Code）、Architect、冷審核、Builder、Overall Auditor（都是
`claude -p --tools "" --setting-sources project`）。完整做完 2 個單元（5 個和 19 個函式，Builder
每次都一次過）之後，由 owner 喊停。

結論：角色合不合比模型強不強更重要。
- **檢查的角色很適合 Claude。** 冷審核和 Overall Auditor 抓到真正的設計缺口：事件少了結構圖規定的
  顏色、Architect 自己發明的鍵盤規則、沒有任何案例測得到的 spec 條文、只測了一邊的碰撞範圍。
- **產出的角色不適合。** Maintainer 把 spec 寫得太重（每個函式都檢查輸入、視覺效果也用精確值），
  每次審核都找到新的缺口，4 個單元跑了大約 12 輪。Architect 被要求不要拆函式還是拆了，也算錯
  一個參考值。
- **Builder：** 沒有證據顯示 Claude 不好，但也沒有額外好處；command 模式無法計算費用。
- **找到的 harness bug：** 同名函式會把前面的 TypeScript 單元整個帶進來，卻不帶它的型別；函式清單
  鎖住後無法改名；`init-unit` 不能選語言。

這跟上面那張表一致：檢查的角色用強模型，產出的角色用快的模型。

全雲端的範例與 benchmark（`bill-split`、`env-lint`、`semver-check`、`local-vault`）刻意不使用本機 GPU，讓任何人只要有 API key 就能重現。

## 如何挑選 Maintainer 模型（作者個人經驗，僅供參考）

對 Maintainer 來說，benchmark 分數沒那麼重要，重要的是**你能多容易看出這個模型的失誤模式**：

- **Gemini**（作者預設）：長上下文理解力強；過度自信時通常很明顯，容易及早抓到。
- **Claude**：能力強、表達清楚；但它對「什麼是對的」有很強的既定看法，偶爾會把設計帶離使用者原本的意圖，而且聽起來很合理，所以不容易及早察覺。
- **GPT**：一般工作流程很強；但在作者嚴格角色分權的實測中，比較容易自行判定「這樣就夠了」、越過角色邊界，或沒有把無聲的失敗說出來。

選一個你最看得懂其失誤模式的模型就好。

## 作者試過的其他本機 Builder

**Flint 40B（terse，推理較少的版本）**和 **Inkling 2 Mini** 都能當 Code Builder，但**每個函式要跑好幾分鐘**；Gemma 4 E4B 和 DeepSeek 只要 **20–70 秒**。它們的內建預設已在重構中移除（#15）；想用它們或任何其他本機模型，在 `zhiyi.toml` 把 `builder` slot 指向該模型的 OpenAI 相容端點即可（例如 `http://127.0.0.1:8081/v1` 上的 `llama-server`）。

## 配套 LoRA Adapters

GGUF LoRA adapters：[`Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA`](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA)，包括 `gemma4-e4b-cpt-lora-level1.gguf`（Builder）和 `gemma4-12b-cpt-lora-level12.gguf`（Auditor），採用 Apache 2.0。訓練或 fork 自己的 adapter 之前，請先閱讀 [`lora-data-concept.zh-TW.md`](lora-data-concept.zh-TW.md)。
