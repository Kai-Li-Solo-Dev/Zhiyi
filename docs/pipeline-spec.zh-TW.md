# Zhiyi 四關鍵點產線規格（`KP1 -> KP4`，v0.2）

> [English](pipeline-spec.md) | **繁體中文** · 一頁式速查總表請先看 [AI Agent 操作手冊](agent-playbook.zh-TW.md)。

Zhiyi **只在角色交接處守 4 個確定性的關鍵點**，關鍵點之間完全自由。

誰讀：做單元的 agent 開工前讀；要改 Zhiyi 本身的人，加任何東西以前讀。CLI 參數與專案目錄結構見 [快速開始與 CLI 契約](quickstart.zh-TW.md)；模型與 preset 設定見 [三種運作模式與模型設定](models.zh-TW.md)。

## 法

> 法：函式的數量定了，不能拆、不能加。一個函式卡住或超過簡單分數標準，是資料表示法不夠基本——回去重新定義它的拿到、交出、資料表示法，不拆函式。

`zhiyi design --unit <u>` 用 `function_lock.json` 執行這條法：單元的函式清單一旦鎖定，改名、增加或刪除都會被擋下。

## 複雜度與可讀性標準

Zhiyi 在程式裡（`zhiyi/core/complexity_core.py`）對五種內建單元語言逐函式強制簡單度上限：

| 語言 | 建置閘門：最大循環路徑數 | 最大巢狀深度 | 每函式最多非空行數 |
|---|---:|---:|---:|
| **Python** | `6` | `3` | `25` |
| **Rust** | `10` | `3` | `40` |
| **C** | `10` | `3` | `40` |
| **Go** | `10` | `3` | `40` |
| **TypeScript** | `10` | `3` | `40` |

## 四個關鍵點

### KP1 — 人 ↔ Maintainer（`zhiyi check-prep --unit <u>`、`zhiyi audit --mode map`）

- **先找一筆實際案例。** 拆單元前，Maintainer 挑一筆能分出不同解讀的真實案例，寫清楚輸入、誰拿到什麼結果，以及下一手能否直接往下做。
- **地圖與規格。** Maintainer 撰寫 `structure_map.md`（清楚切開 Core 與 System/Glue/Supply；單元依賴無循環）、`units/<u>/spec.md`（目標、編號 `SPEC-*` 需求、範圍與邊界、`[OPEN_AMBIGUITY: ...]` 標記），以及 `units/<u>/acceptance.json`。
- **排除歧義。** 只要有 `[OPEN_AMBIGUITY]`，`zhiyi check-prep --unit <u>` 就會阻斷，直到人類用 `zhiyi decide <DEC-ID> confirm|reject --reason "..."` 簽核決議（寫入 `.zhiyi/decisions.json`）。
- **結構圖全局審查。** 新架構開工前建議由跨廠商 **Overall Auditor** 執行 `zhiyi audit --mode map`。
- **閘門：** 必須等 `zhiyi check-prep --unit <u>` 通過（exit `0`），Architect 才能開工。

### KP2 — Architect → Cold Auditor（`zhiyi design --unit <u>`、`zhiyi audit --unit <u> --mode unit`）

- **Maintainer 絕不可自己手寫 `design.md` 或 `cases.json`。** 一律派發零歷史 **Architect**（只看 `spec.md`、已簽核 `decisions.json` 與最小單元切片）。
- **Architect 產出：** `design.md`、`function_lock.json`、黑箱 `cases.json`，以及逐函式 `prompt_<fn>.txt`。
- **KP2a（`zhiyi design --unit <u>`）硬閘門：** 檢查 `function_lock.json`（法）、需求覆蓋、複雜度預算與 `cases.json` 契約。
- **KP2b（`zhiyi audit --unit <u> --mode unit`）Cold Auditor：** 零歷史、唯讀語意冷審 `spec.md` + `design.md` + `cases.json`，產出 `audit_report.json`（`VERDICT: PASS` 或 `VERDICT: FLAG`），並由 `report_verify_core` 同步驗證引文逐字一致且不重翻已簽核決議。

### KP3 — 盲寫 Code Builder（`zhiyi build --unit <u>`）

- **一函式一 session：** Code Builder 在零歷史、停用工具的隔離環境中，依 `prompt_<fn>.txt` **一次只寫一個函式**。
- **看不到 `cases.json`：** Code Builder 嚴格與盲測題隔離。
- **沙箱考試與封裝：** `zhiyi build --unit <u>` 在 Tier-1 沙箱（`bwrap` / `seatbelt`）內執行 `cases.json` 與複雜度檢查，通過後以 SHA-256 封裝 `.build_manifest.json`。
- **失敗即停，不刷重試：** 反覆失敗或超線時停下來，回上游修 `spec.md` / `design.md` 的資料表示法；絕不用外層迴圈硬刷，也絕不讓 Maintainer 偷寫單元碼。

### KP4 — 綜合驗證與 PR 前全局審查（`zhiyi verify`、`zhiyi audit --mode diff`、`zhiyi status`、`zhiyi board`）

- **每單元對齊檢查：** 每完成一顆封裝單元，Maintainer 確認其留在 `structure_map.md` 指定層級內（並搭配 `zhiyimap` / `zhiyilink` / `zhiyienv` 檢查）。
- **PR 前嚴格閘門：** 執行 `zhiyi verify --preset strict`（強制檢查 `expansion_guard`、封裝 manifest、伴隨工具橋接與實跑驗收憑證——`paper` 項目僅供 KP1，不可當 PR 憑證）。
- **跨廠商 Overall Auditor：** 使用與寫碼作者**不同廠牌／家族的模型**執行 `zhiyi audit --mode diff`，產出 `.zhiyi/reports/_repo_audit.json`。
- **只憑實跑收據結案：** 回報真實 `zhiyi verify --json` 退出碼、已封裝單元數、`zhiyi status` 與所有 `unchecked` 盲點。
