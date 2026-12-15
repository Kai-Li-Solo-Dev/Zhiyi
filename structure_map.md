# Zhiyi vNext Structure Map（rev.3 — 三段式二分法重造藍圖）

> **定位**：本結構圖為 Zhiyi vNext 的單一建築藍圖。舊版 `Kai-Li-Solo-Dev/Zhiyi`（92 支檔案與 13 個開啟中 Issue）凍結為需求與踩坑參考，不在舊骨架上繼續疊補丁。
> **核心原則**：
> 1. **三段式二分法**：System（確定性零 LLM）｜AI Skill（語意判斷）｜Human（最終拍板）。
> 2. **誠實揭露＋有底線的使用者主權（User-Adjustable Presets）**：系統絕不隱瞞能力不足、缺裝工具或版本不符；系統守護「基礎安全與角色協作不變量」底線，底線之上提供清楚的預設 **Preset**（`strict` / `guided`）與**可改裝閘門（`[gates]`）**，把工作節奏交還給使用者。
> 3. **認知負載合理的拆解準則**：不把 4–5 件不同關聯的事塞進同一顆肥單元，也不為形式過度碎片化；每個 System Core 單元只負責 1–2 件緊密相關的規則，守住「法」與 Python `CC <= 6, nesting <= 3, lines <= 25`。

---

## 0. 凍結需求參考（舊版 13 個 Issue 收斂對照）

| 需求群組 | 舊 Issue | 新版收斂解法 |
|---|---|---|
| 單一 CLI／設定底座 | `#124`, `#155` | `cli_registry_core` 單一指令註冊表（同時餵 CLI/MCP，明確退出碼 `0/1/2/3`）＋ `config_sandbox_core` 統一設定與單一環境變數解析（零個人 `$HOME` 預設）。 |
| 語言擴充與沙箱穩定 | `#125`, `#152`, `#160` | `zhiyi/lang/` 五語言薄 Adapter（只做工具鏈 I/O）；`lexer_scan_core` 單趟狀態機＋`complexity_core` 計分；純 Python 沙箱廢除 `send.sh`，以真實記憶體／cgroup 取代 `prlimit --as=2GB`。 |
| 事實契約、決議帳本與可調配閘門 | `#102`, `#20`, `#17` | 共用 `fact_envelope_core` ＋ `report_verify_core`（`pipeline.py` 強制同步驗證）＋ `decision_ledger_core`（指紋帳本）＋ `policy_preset_core`（底線守護＋Preset/可改裝閘門）＋ `status_drift_core`（統一漂移事件流）。 |
| 自舉一致與地圖零漂移 | `#127`, `#154` | `guard_scope_core`（邊界與計次）＋ `link_review_core`（邏輯 FQN、參數化 `target_src_root` 單一來源、CI 核對 `.build_manifest.json` 雜湊與 `product-review` 確定性診斷）。 |
| 測試深度與驗證債 | `#21`, `#19`, `#18` | `kp_prep_design_core` 強制「無效輸入必測」與 Python Hypothesis／TS 性質測試契約；獨立的頂層 `benchmarks/` 測試套件（非舊 `scout/run_bench.py`）在骨架落地後重跑 Phase-1 與 Phase-2 變更需求。 |

---

## 1. 三段式二分法架構切面

> **二分死線**：凡是 System 能確定性做完的事（掃描、切片策略、版本相容比對、引文查核、對帳、組裝、計次、盲區盤點），一律留在 System Core，絕不外洩給 AI 或 Human 去猜，也不偷渡進 Glue；凡是 System 無法確定的事（語意歧義辨識、領域拆解、設計取捨、策略拍板），絕不做自然語言啟發式猜測，而是打包成「帶證據＋盲區＋指紋」的事實信封送出系統外。

### Layer 1 — System Core（14 個零 I/O 純邏輯單元）
- **硬性紀律**：純 Python stdlib、零檔案／網路／子行程 I/O、嚴禁自然語言啟發式推論（只解析結構化契約標記如 `SPEC-ID`、`[OPEN_AMBIGUITY]`、標準化退出碼與確定性模板映射）、每函式守住 `CC <= 6, nesting <= 3, lines <= 25`、受 `.build_manifest.json` 雜湊鎖定。
- **14 個固定核心單元**（詳見第 4 節嚴格 DAG）。

### Layer 2 — System Glue（薄 I/O 殼，零業務判定規則）
- **硬性紀律**：只負責檔案／網路／子行程 I/O、模型呼叫、資料透傳與呈現；所有權限白名單、版本相容門檻、閘門阻斷判定皆呼叫 Layer 1 Core 取得。單檔上限：函式 `<= 40` 行、總行數 `<= 300` 行。
- **5 個固定膠水模組群**：
  1. `zhiyi/cli/`：`main.py`（CLI 入口）、`mcp.py`（共用同一註冊表自動導出 MCP）、`board.py`（選用唯讀 Web/HTML 看板，消費 `.zhiyi/events.jsonl` 漂移事件流）。
  2. `zhiyi/lang/`：`base.py`（`LangAdapter` I/O 介面：編譯／型別檢查／測試執行器指令／工具鏈探測）＋ `python.py`、`rust.py`、`typescript.py`、`go.py`、`c.py`（詞法表與測試契約在 Core，Adapter 僅負責工具鏈 I/O）。
  3. `zhiyi/sandbox/`：`backend.py`（單一探測來源）＋ `runner.py`（純 Python `exec_step`、進程組回收，**徹底廢除 `send.sh`**）。
     - **內嵌沙箱契約摘要**：**Layer A（全平台底線）**：Linux/macOS/Windows 執行 `setup/doctor/init/check-prep/status/verify` 零未捕獲例外；**Layer B（Tier-1 6 點逃逸契約）**：1. 禁外網、2. 寫入鎖定工作目錄、3. 隱藏 `$HOME` 與機密環境變數、4. 結構化 `argv` 免 `bash -c`、5. 結束／超時回收進程組與輸出上限、6. 探測失敗 fail-closed 不降級裸跑並透明回報 OS 能力差異（以真實記憶體／cgroup 取代 `--as`）；**Layer C（分級）**：Tier-1 為 Linux `bwrap` / macOS `seatbelt` / WSL2，Tier-2 為原生 Windows（fail-closed）。
  4. `zhiyi/bridges/`：三工具薄橋接器（`zhiyimap_bridge.py`、`zhiyilink_bridge.py`、`zhiyienv_bridge.py`），以 CLI subprocess 呼叫獨立工具（完全解耦），**僅做執行與原始資料／版本欄位透傳**；版本相容判定與缺裝／超時／JSON 損壞的 `unchecked` 歸類全數交由 `fact_envelope_core` 與 `policy_preset_core` 處理。
  5. `zhiyi/runner/`：`pipeline.py`（驅動 KP1→KP4、`zhiyi verify` 與可插拔閘門，並於所有 Auditor 輸出後**強制同步執行 `report_verify_core`**，驗證失敗一律 fail-closed 退回並記入 `.zhiyi/events.jsonl`）、`model_client.py`（統一 API 與 CLI 訂閱模式；**Code Builder 物理隔離契約**：強制停用工具呼叫、於空暫存目錄單輪 stdin/stdout 執行、零自動重試；若指定 CLI 後端無法物理停用工具或無非互動單輪模式，**一律 fail-closed 拒絕執行**）、`cost_log.py`（寫入 `usage.jsonl` 與 `.zhiyi/events.jsonl`）。

### Layer 3 — Outside System（5 個 AI 角色 Skill + Human）
所有角色的可見範圍由 `role_access_core` 確定性裁切，由 `runner/pipeline.py` 強制執行：

| 角色 | 核心專注任務 | 允許讀取（由 `role_access_core` 強制裁切） | 嚴格禁止 | 輸出與確定性驗證閘門 |
|---|---|---|---|---|
| **Maintainer** | 領域拆解、寫 `structure_map.md`、`spec.md`、`acceptance.json`、辨識語意歧義並標記 `[OPEN_AMBIGUITY]` | `zhiyimap` 全倉 `catalog.json`、`zhiyilink` 漂移、`zhiyienv` 環境衝突、`decisions.json` | 直接手改產品碼、手寫 `design.md` 或 `cases_*.json` | `structure_map.md`、`spec.md`、`acceptance.json` → `kp_prep_design_core`（KP1）＋ `decision_ledger_core` |
| **Overall Auditor** | 系統級全倉與 PR 邊界審查（`gate map` / `gate diff`），只抓設計走偏、偷換需求、跨單元接縫漏洞 | **零對話歷史**；`gate map` 讀 `structure_map.md` + `spec.md` + `acceptance.json` + `decisions.json`；`gate diff` 讀三工具 `FactEnvelope`（`zhiyimap diff` + `zhiyilink` + `zhiyienv` + `guard/scope`）+ **`structure_map.md`（對照系統邊界與接縫不變量）** + **變更涉及之 `spec.md` 條文與最小變更 diff 切片** + `decisions.json` | 修改任何檔案、在無證據下臆測 | `#102` 審查報告（`rule`/`ai`/`unchecked`、最多 3 個 `[HUMAN_DECISION]`）→ `pipeline.py` 強制同步跑 `report_verify_core` |
| **Architect** | 單一單元最簡資料表示法（守住「法」）、純函式介面、邊界與性質測試案例 | `zhiyimap` 最小單元切片（`interfaces` / `importers` / `env_vars`）+ 該單元 `spec.md` + 該單元已簽核且非 `stale` 之 `decisions.json` 條目 | 讀取無關全倉檔案、擅改已鎖定函式清單 | `design.md`、`cases_<fn>.json` → `kp_prep_design_core`（KP2a，並依 `role_access_core` 確定性組裝 `prompt_<fn>.txt`） |
| **Co-auditor (Cold Auditor)** | 零對話歷史的單元級對抗審查：抓規格自相矛盾、精度陷阱、反例缺口與設計盲點 | **零對話歷史**；唯讀 `catalog.json` 單元切片 + `spec.md` / `design.md` / `cases` + 已簽核 `decisions.json` | 重翻指紋未變的已簽核決議（由 `report_verify_core` 確定性攔截）、修改檔案 | `VERDICT: PASS/FLAG` 審查報告 → `pipeline.py` 強制同步跑 `report_verify_core` |
| **Code Builder** | 一次只寫一個純函式，寫對、寫短、過簡單度門檻 | 單一由 Core 確定性組裝的 `prompt_<fn>.txt` + 已通過的上游函式簽名 | **物理零存取** `cases_*.json`、`catalog.json`、`zhiyilink`、`zhiyienv`；空暫存目錄、停用工具、單輪無重試（不支援則 fail-closed） | 單函式實作 → 沙箱考試 ＋ `lexer_scan_core` / `complexity_core` ＋ `kp_exam_attrib_core`（失敗即停並歸因） |

### 不可覆寫安全底線與可調配 Preset 政策（`policy_preset_core`）
- **5 條不可覆寫不變量（Non-overridable Invariants，永久不可設為 `off`）**：
  1. **沙箱隔離底線**：Tier-1 沙箱探測失敗一律 fail-closed，絕不降級於主機裸跑。
  2. **角色隔離底線**：`role_access_core` 的五角色白名單與 Code Builder 物理零存取不可關閉。
  3. **引文誠實底線**：`report_verify_core` 必須由 `pipeline.py` 同步強制驗證所有 Auditor 報告（含攔截重翻未變指紋決議）。
  4. **實跑憑證底線**：`acceptance.json` 的 `paper` 類型僅供 KP1 設計放行，永久不可當作 PR 最終實跑憑證。
  5. **自訂命令安全底線**：repo 內 `zhiyi.toml [gates]` 掛載的自訂命令不得在主機直接裸跑，必須經 `sandbox/runner.py` 隔離執行（或僅允許本機使用者層級設定 `~/.config/zhiyi/config.toml` 顯式信任）。
- **內建 Preset（底線之上，全權交給使用者切換或改裝）**：
  - `strict`（PR 前 `zhiyi verify` 預設）：三工具缺裝、schema 不符、或任一 `rule` 級失敗（含 `acceptance.json` `executable` 失敗、manifest 雜湊不符、環境變數漏宣告）一律 `block`，**清零前不觸發 Overall Auditor 消耗 LLM**。
  - `guided`（本機開發探索預設）：工具缺裝與版本不符誠實標記 `unchecked`；已安裝工具的 `rule` 級失敗預設 `warn`（連同 `unchecked` 盲區一併誠實寫入 `FactEnvelope` 呈現給人與 Overall Auditor，絕不偽裝成 `Clean`），讓使用者自控開發節奏。
  - **可改裝介面（Moddable Gates）**：使用者可在 `zhiyi.toml [gates]` 對底線以外的單一檢查項自訂 `block` / `warn` / `off`，或掛載符合 `FactEnvelope` 輸出的自訂確定性閘門。
- **`acceptance.json` 與 `product-review` 歸屬**：
  - `acceptance.json` 區分 `executable`（KP4／`zhiyi verify` 沙箱確定性實跑比對）與 `paper`（KP1 紙上走查）。
  - `product-review` 確定性診斷補丁（Where / Why / How / Next 與最小 JSON patch）整併為 `zhiyi verify` 標準閘門之一，同時保留 `zhiyi verify --only review` 單獨呼叫。

---

## 2. 明確斷捨離清單（不搬進 vNext）

- `zhiyi/scout/scout.py`, `compressor.py`, `prompt.py`, `cases.py`, `gate_bench.py` 與舊 Scout 專用的 `zhiyi/scout/run_bench.py`（由 `Zhiyimap` 取代；頂層 `benchmarks/` 的 Phase-1/2 產品基準測試套件獨立保留）。
- `zhiyi/metrics/plan_check.py`, `metrics/method_library/計畫目錄.json`, `metrics/question_trace.py`（早期實驗研究）。
- `zhiyi/sandbox/box_inner.py` 與 `box.py::run_full()`。
- `zhiyi/pipeline/send.sh`（由純 Python `sandbox/runner.py` 取代）。
- `tools/judge1/core/外面.json` 舊路徑與個人 `$HOME` 硬編碼預設；`gemma12b_zone` 移出核心，改為選用外掛（Add-on）。
- 散落全倉的中英文雙檔名硬編碼（vNext 統一英文 canonical 檔名：`structure_map.md`、`spec.md`、`design.md`、`acceptance.json`、`decisions.json`）。

---

## 3. 真實接縫案例（KP1 → PR 前全線走查）

**案例**：一個含 Rust 單元的專案（`target_src_root = "src"`）新增 URL 檢查函式（字串含 `"http://"`）、`spec.md` 有 1 條 `[OPEN_AMBIGUITY]`（大小寫正規化），並新增環境變數 `APP_BASE_URL`。

1. **KP1**：Maintainer 用 `zhiyimap` 確認影響範圍後寫出 `spec.md` 與 `acceptance.json`（含一條 `executable` 實跑案例與一條 `[OPEN_AMBIGUITY]` 標記）。`zhiyi check-prep` 由 `kp_prep_design_core` 解析結構化標記、`decision_ledger_core` 建立 `open` 決議並綁定指紋，停下交人拍板；人簽核後鎖定指紋，KP1 放行。
2. **KP2a + KP2b**：`role_access_core` 裁出該 Rust 單元最小切片＋已簽核 `decisions.json` 條目餵給 Architect；Architect 產出 `design.md` 與 `cases_*.json`（含無效 URL 測試）；`kp_prep_design_core` 通過 KP2a 並依 `role_access_core` 邊界確定性組裝 `prompt_<fn>.txt`。**Co-auditor（零歷史）** 審查後由 `pipeline.py` 強制同步跑 `report_verify_core`（驗過引文且確認未重翻已簽核指紋）才放行。
3. **KP3**：Code Builder 在空暫存目錄、停用工具、單輪無重試下盲寫出含 `"http://"` 的 Rust 函式；`RustAdapter` 於沙箱跑測試，`lexer_scan_core` 單趟狀態機跳過字串內 `//`，`complexity_core` 量出真實複雜度通過門檻。
4. **KP4 & PR 前（`zhiyi verify` → Overall Auditor）**：`zhiyi build` 組裝並寫入 `.build_manifest.json` 雜湊。PR 前執行 `zhiyi verify`（`strict` preset）：先跑 `acceptance.json`（`executable`）＋ `link_review_core`（核對 `.build_manifest.json` 雜湊／路徑與 `structure_map.md` 登記）＋ `zhiyimap diff` ＋ `zhiyilink`（驗證 `spec ↔ src ↔ manifest` 全 `Clean`）＋ `zhiyienv`（抓出 `APP_BASE_URL` 漏宣告並經 `policy_preset_core` 判為 `block`）。因存在硬阻斷，**系統以退出碼 `1` 停下並列出修復處，不浪費 Overall Auditor LLM**；補齊 `.env.example` 清零後，`pipeline.py` 才將三工具 `FactEnvelope`＋`structure_map.md`＋變更涉及之 `spec.md` 條文與最小 diff 切片餵給 **Overall Auditor（`gate diff`，零歷史）** 做系統級語意裁決，再經 `report_verify_core` 驗證後交人合併 PR。

---

## 4. 核心單元清單（System Core — 14 個零 I/O 單元，嚴格 DAG）

| # | 單元名稱 | 負責範圍（認知負載合理，1–2 件緊密相關規則） | 依賴單元 |
|---|---|---|---|
| 1 | `fact_envelope_core` | 統一事實信封結構（`evidence`, `checked/unchecked`, `confidence`, `fingerprint`）與外部工具 `schema_version` 最低版本相容判定 | 無 |
| 2 | `decision_ledger_core` | 指紋驗證人類決議帳本（`open/confirmed/rejected/waived/stale` 與指紋比對） | 無 |
| 3 | `lexer_scan_core` | 五語言（Py/Rs/TS/Go/C）單趟狀態機詞法剝離（註解、字串、raw string、lifetimes） | 無 |
| 4 | `complexity_core` | 函式邊界切分、循環路徑／巢狀／行數計算與語言上限判定 | `lexer_scan_core` |
| 5 | `config_sandbox_core` | 統一 `zhiyi.toml`／單一環境變數解析、零個人路徑檢查、跨平台沙箱 6 點能力與資源策略判定 | 無 |
| 6 | `policy_preset_core` | 5 條不可覆寫不變量守護、誠實盲區歸類、內建 Preset（`strict`/`guided`）與使用者 `[gates]` 判定 | `fact_envelope_core`, `config_sandbox_core` |
| 7 | `role_access_core` | 五角色可見權限白名單、工具輸出與已簽核決議切片規則、Builder 零存取邊界清單 | `fact_envelope_core`, `decision_ledger_core` |
| 8 | `report_verify_core` | `#102` 審查報告必填欄位檢查、逐字引文防幻覺查核、攔截重翻未變指紋決議（由 `pipeline.py` 強制同步呼叫） | `fact_envelope_core`, `decision_ledger_core` |
| 9 | `cli_registry_core` | 單一指令定義表契約、純 argv 解析、text / `--json` / MCP 正規化與標準退出碼（`0`=通過、`1`=閘門阻斷、`2`=用法／契約錯誤、`3`=系統／環境／沙箱錯誤） | `fact_envelope_core` |
| 10 | `guard_scope_core` | Scope glob 改動邊界檢查與 Product Guard 層級計次規則 | `fact_envelope_core` |
| 11 | `link_review_core` | 邏輯 FQN 連結、`target_src_root` 單一來源與 `.build_manifest.json` 雜湊對帳、`product-review` 確定性規則模板診斷補丁 | `fact_envelope_core` |
| 12 | `kp_prep_design_core` | KP1 結構化標記與 `acceptance.json` 契約、KP2a 函式清單鎖「法」、無效輸入／性質測試契約、依 `role_access_core` 確定性組裝 `prompt_<fn>.txt` | `fact_envelope_core`, `decision_ledger_core`, `role_access_core` |
| 13 | `kp_exam_attrib_core` | KP2a 空殼預檢判定、KP3 考試比對、KP4 `acceptance.json` `executable` 實跑比對、複雜度對帳與失敗歸因 | `fact_envelope_core`, `complexity_core`, `kp_prep_design_core` |
| 14 | `status_drift_core` | 單元階段狀態機、確定性漂移訊號（連敗、設計打轉、Builder 重送、Guard 計次、複雜度漂移）與下一步建議 | `fact_envelope_core`, `decision_ledger_core`, `guard_scope_core`, `kp_exam_attrib_core` |

> 註：共 14 個零 I/O 核心單元（嚴格 DAG，所有依賴皆指向較小編號，零循環），每一顆都兼顧認知負載與維護獨立性。

## 5. Layer 2 / Layer 3 演進單元與新增膠水模組登記（v0.2.0 – v0.3.0）

下列演進單元不更動上述 14 顆封存核心（Layer 1），僅擴充 Layer 2 薄膠水與 Layer 3 外層角色契約（依已簽核決議 `HD-MAP-01` 與 `HD-MAP-02` 登記）：

| 單元名稱 | 層級 | 負責範圍與新增膠水模組 |
|---|---|---|
| `layer2_seam_fixes` | Layer 2 | 單一決策帳本 I/O 收口（`_config_io.py`）、沙箱化 `run_build`（`_exam_runner.py`）、`local_zone` `/apply-template`（`_http.py`）與靜態護欄 |
| `lang_preset_config` | Layer 2 | 6 欄位宣告式語言 Preset（`zhiyi/lang/presets.py`）、三層設定覆寫與 `zhiyi config show/set`（`zhiyi/runner/_config_mgr.py`）、分組 `--help`、多語言沙箱 `build` 與 `local_zone` 思考開關 |
| `outside_layer_v2` | Layer 2 + Layer 3 | 6 支外層 Skill 重寫（對齊 `acceptance.json`、`citations[].quote`、80/20 防擴張與憑證完工）與確定性膨脹預算閘門（`zhiyi/runner/_expansion_guard.py`） |
| `kp4_verify_wiring` | Layer 2 | 接通 `zhiyi verify` 的 `--only review`（`link_review_core` 核對 `.build_manifest.json` SHA-256／路徑與 `structure_map.md` 登記）與 `--only acceptance`（`kp_exam_attrib_core` 沙箱實跑 `executable` 驗收，封鎖 `paper` 冒充 PR 憑證），並於 `_run_preset_build` 接通多語言 `complexity_core` 閘門（`zhiyi/runner/_verify_wiring.py`）；`role_access_core` 的 `gate_diff` 白名單更新則由 Layer 1 `role_access_core` 本身重封裝負責 |
