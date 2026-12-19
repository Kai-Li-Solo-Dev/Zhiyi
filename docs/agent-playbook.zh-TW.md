# AI Agent 操作手冊（v0.2）

> [English](agent-playbook.md) | **繁體中文**

**任何 AI Agent 在開始跑 Zhiyi 流程前，請先讀完這一頁。**  
Zhiyi 只在角色交接處守 **4 個確定性關鍵點（`KP1` → `KP4`）**，讓人類意圖不漂移、問題在最早時間浮出水面。

---

## 1. 四關鍵點產線總表（唯一權威對照）

| 關鍵點 | 角色 | 只能看什麼（輸入白名單） | 產出什麼 | v0.2 CLI 指令 | 絕對禁止（Fail-Closed） |
|---|---|---|---|---|---|
| **KP1** | **Maintainer** ＋ 人類（＋ **Overall Auditor** `--mode map`） | 需求、原型（僅當對照組 oracle） | `structure_map.md`、`units/<u>/spec.md`、`acceptance.json` | `zhiyi check-prep --unit <u>` · `zhiyi audit --mode map` · `zhiyi decide <id> ...` | 禁止把原型結構直接抄進 `structure_map.md`；有未決 `[OPEN_AMBIGUITY]` 禁止往下走 |
| **KP2a** | **Architect**（零歷史） | `spec.md`、已簽核 `decisions.json`、最小單元切片 | `design.md`、`function_lock.json`、`cases.json`、`prompt_<fn>.txt` | `zhiyi design --unit <u>` | 禁止寫實作碼；禁止違反函式清單鎖與複雜度上限 |
| **KP2b** | **Cold Auditor**（零歷史、獨立模型） | `spec.md`、`design.md`、`cases.json` | `audit_report.json` | `zhiyi audit --unit <u> --mode unit` | 禁止繼承對話歷史；禁止與作者用同一個原版模型盲審 |
| **KP3** | **Code Builder**（零歷史、無工具、**一函式一 session**） | **只能看** `prompt_<fn>.txt` | 單一函式實作 ＋ `.build_manifest.json` | `zhiyi build --unit <u>` | **禁止看 `cases.json`**；Maintainer **絕不可**自己代寫單元程式碼繞過 Builder |
| **KP4** | **Maintainer** ＋ **Overall Auditor**（`--mode diff`、跨廠商） | Git diff、`FactEnvelope`、已封裝 manifest | `.zhiyi/reports/_repo_audit.json`、`.zhiyi/board.html` | `zhiyi verify --preset strict` · `zhiyi audit --mode diff` · `zhiyi status` | 禁止口頭宣稱「已完成」而不附實跑退出碼與 `unchecked` 盲點 |

---

## 2. 統一角色名稱

全專案與文件一律使用這五個正式名稱：

- **Maintainer**：留在主對話與人類協作。負責 `structure_map.md`、`spec.md`、`acceptance.json`、`zhiyi decide`，以及每個單元完成後的架構對齊檢查。
- **Architect**：零歷史單元設計師，負責單一單元的 `design.md`、`function_lock.json`、`cases.json` 與逐函式 `prompt_<fn>.txt`。
- **Cold Auditor**：零歷史 KP2b 單元冷審員（`zhiyi audit --unit <u> --mode unit`）。*（註：Layer 3 skill 目錄為向下相容仍叫 `skills/co-auditor/SKILL.md`，正式角色名一律為 **Cold Auditor**。）*
- **Code Builder**：零歷史、停用工具的單函式實作者（讀 `prompt_<fn>.txt` → 每次 session 只寫一個函式）。
- **Overall Auditor**：零歷史全局審查員，**只在 KP1（`--mode map`）與 KP4（`--mode diff`）執行**，必須使用與寫碼作者**不同廠牌／家族的模型**。

---

## 3. 模型 Preset 與零歷史鐵律（禁止偷吃步）

1. **開工前先查使用者設定的 preset**（`zhiyi config show` 或使用者指定的 `[models]` / `local_zone` 配置）。
2. **禁止擅自降級成自己的 subagent 或由 Maintainer 自己代寫**。就算覺得自己寫比較快也絕不行；如果 preset 模型卡住或寫不出來，**停下來把診斷回報給人類**。
3. **Code Builder 嚴守「一函式一 session」**：Architect 為每個函式產出獨立 `prompt_<fn>.txt`，Code Builder 每次隔離對話只寫一個 `def`。若函式對 Builder 太難，代表上游切分或資料表示法還不夠簡單——**回上游修 `spec.md` / `design.md`，不要用外層迴圈硬刷重試，也不要偷拆函式**。
4. **Cold Auditor 與 Overall Auditor 必須獨立**：使用不同廠牌／家族的模型（或人類明確驗證過的獨立 CPT-LoRA 模型），避免與作者共用盲點。

---

## 4. 原型（Prototype）與結構圖（Structure Map）的界線

- **原型**是為了快速摸清真實輸入、邊界與失敗模式的一次性驗證碼。
- **結構圖（`structure_map.md`）**是從**產品概念**切出來的乾淨架構（清楚區分 Core / System / Supply 或 Glue）。**絕不可**把原型的結構直接複製貼上進 `structure_map.md`；原型只保留作為輸入輸出對照組（oracle）。

---

## 5. Maintainer 每完成一個單元的防漂移檢查

**每當**一個單元通過 `zhiyi build --unit <u>` 封裝完成後，Maintainer 必須立刻核對：

1. **分區純度檢查**：確認這個單元完全留在 `structure_map.md` 規劃的層級內（沒有把 Supply 邏輯塞進 System/Glue、沒有把 I/O 或反向 import 滲進純 Core）。
2. **善用三兄弟工具**（詳見 [`skills/zhiyi-trio/SKILL.md`](../skills/zhiyi-trio/SKILL.md)）：
   - `zhiyimap` — 確認模組邊界與依賴方向沒有越界；
   - `zhiyilink` — 確認 Spec ↔ Code 沒有悄悄漂移；
   - `zhiyienv` — 確認環境變數與設定邊界乾淨。
3. **只憑實跑收據結案**：回報真實 CLI 輸出（`zhiyi verify --json`、退出碼、通過數量與所有 `unchecked` 盲點）。

---

## 延伸閱讀

- [快速開始與 CLI 契約](quickstart.zh-TW.md) — 安裝、標準目錄、全部 13 個 v0.2 指令、退出碼與 MCP。
- [三種模式、零歷史規則與本機 GPU](models.zh-TW.md) — Host Agent、全雲端 API、混合 `local_zone`（`llama-server`）設定。
- [日常使用 Zhiyi](using-zhiyi.zh-TW.md) — 問題切分、80/20 協作模式與 5 條不可覆寫底線。
- [四關鍵點產線規格](pipeline-spec.zh-TW.md) — 複雜度上限、「法」與各閘門細部語意。
