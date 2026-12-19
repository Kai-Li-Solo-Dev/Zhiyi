# 日常使用 Zhiyi（v0.2.0）

> [English](using-zhiyi.md) | **繁體中文** · **AI Agent 開工前**請先讀一頁式 [AI Agent 操作手冊](agent-playbook.zh-TW.md)。

<p align="center"><img src="images/workflow.en.gif" width="880" alt="Zhiyi 開發循環：1. Prototype（快速試想法）→ 2. Structure Map（停下來切單元）→ 3. Zhiyi（KP1–KP4 重建）→ 4. First Version（實戰找缺口）。"></p>

## 1. 動手做原型前：先把問題切乾淨

Zhiyi 是把軟體開發拉回正統工程紀律，同時讓 AI 在正確的位置跑得飛快。打開 Zhiyi 之前，先想清楚 4 件事：

1. **現在真正的痛點在哪裡？** 為什麼現有工具做不到？
2. **核心取捨（trade-off）是什麼？**（例如 `Zhiyienv` 選擇守住邊界、把無法靜態決定的變數交回給人與 AI，而不是假裝猜對每個動態變數。）
3. **補缺口就好，不必重造世界。** 現有工具能做的讓它做，你只切出缺少的那一層。
4. **覺得太難時，把目標縮小**，直到看清是哪幾個狀態在互相打架。

取捨一旦拍板，`structure_map.md` 的骨架自然就長出來了。

## 2. 先做原型，再交給 Zhiyi 重建

Zhiyi **不是**拿來快速試點子的。先把方向摸清楚，再進 Zhiyi 鎖死：

- **原型期求快**：手改、vibe-code、不管結構都行，目標是驗證「這東西該不該存在、行為該長怎樣」。
- **原型跑通後，停下來**：把原型踩過的真實輸入輸出轉成 `cases.json`、邊界條件寫進 `spec.md`，整理出乾淨的 `structure_map.md`。
- **從地圖重建，不把原型程式碼搬過來**：原型只留著當對照組（同輸入比對輸出）。
- **接手既有專案？** 先跑 `zhiyimap scan`，1 秒零 LLM 照出模組、引用圖、複雜度熱點與環境變數衝突，再畫 `structure_map.md`。

| 階段 | 節奏 | 原因 |
|---|---|---|
| 原型期 | 快 | 不管結構，只確認需求 |
| 首次 Zhiyi 建置 | 沉穩 | 時間花在切分地圖、寫規格與盲測案例 |
| 後續修 Bug / 加功能 | 可預期 | 問題直接定位到單一單元的單一函式，只重跑該單元不傷及無辜 |

> 真實資料邊界測試與何時該提早喊停，詳見 [Prototype Before the Map](prototype-boundary.md)。

## 3. 日常最關鍵的 3 個習慣

1. **還沒寫任何一行碼之前，先跟 Maintainer 反覆辯論地圖。** 這段對話的品質決定整個產品的天花板。
2. **下游角色一律零歷史。** 共用長對話歷史是負擔（context 汙染、自我確認偏誤、洩漏 `cases.json`）。主對話只留 Maintainer；**Architect**、**Cold Auditor**、**Code Builder** 一律開無歷史 Subagent（或透過 `model_client` 派發）。
3. **看懂漂移訊號，回上游修地圖而不是手補程式碼**：
   - 同一個關鍵點連敗兩次；
   - `zhiyi design` 或 `zhiyi audit` 反覆退件；
   - `zhiyi build` 卡在複雜度門檻（`CC <= 6`）或同函式重送多次；
   - `zhiyi status` 或 `zhiyi board` 亮出漂移警訊。  
   這些通常代表**地圖或規格切錯了**——修正 `structure_map.md` / `spec.md`，用 `zhiyi decide` 簽核決議後重建。

## 4. Zhiyi 該放在哪裡（80/20 協作模式）

Zhiyi 放在你既有工具鏈的「底層」，不取代整個工作流：

- **快車道 80%**（原型、UI、薄膠水殼）：用預設 **`--preset guided`** 保持節奏（缺工具或 rule 失敗誠實 warn，不卡開發）。
- **承重核心 20%**（解析器、計費、狀態機、權限護欄）：完整跑 KP1–KP4（`check-prep → design → audit → build`），確保每顆函式永久守住 `CC <= 6`、進沙箱考試、由 `.build_manifest.json` 雜湊封裝。
- **PR 前把關**：跑 **`zhiyi verify --preset strict`**，並務必用**不同廠牌／家族的模型**執行冷啟動 PR 審查（`zhiyi audit --mode diff`）——例如用 Gemini 寫碼就換 Claude 或 DeepSeek 審查，用 Claude 寫碼就換 Gemini 或 DeepSeek 審查，避免同家族模型的共同盲點。

## 5. 5 條不可覆寫底線與內建護欄

任何 Preset 或 `zhiyi.toml` 都**不能關閉**這 5 條底線：

1. **沙箱 Fail-Closed** — Tier-1 `bwrap`（Linux/WSL2）或 `seatbelt`（macOS）；原生 Windows 誠實 fail-closed，絕不降級裸跑。
2. **角色隔離** — 五角色白名單與 Code Builder 空暫存目錄、停用工具物理隔離。
3. **同步引文查核** — `report_verify_core` 逐字核對審查報告引文，攔截幻覺與重翻未變指紋之已簽核決議。
4. **實跑憑證** — `acceptance.json` 的 `paper` 項目僅供 KP1 放行，不可當 PR 憑證。
5. **自訂閘門沙箱化** — repo 層級 `[plugins.custom_gates]` 一律在 `sandbox/runner.py` 內執行。

v0.2.0 內建工具與設定：
- **`zhiyi config show` / `zhiyi config set <key> <value>`**：檢視或安全修改分層 `zhiyi.toml`（`[gates]`、`[budget]`、`[limits]`、`[plugins]`）。
- **5 語言 Preset ＋ `[lang.<name>]`**：內建 `python`、`rust`、`typescript`、`go`、`c` 沙箱編譯與測試指令，並可在 `zhiyi.toml` 擴充任意語言。
- **`expansion_guard`**：`zhiyi verify` 自動執行，攔截 Core 反向 import、守住 Glue 行數預算、抓出未註冊單元。
- **三兄弟工具生態系**（用 `zhiyi doctor --strict` 一次驗齊；完整三件套操作步驟見 [`skills/zhiyi-trio/SKILL.md`](../skills/zhiyi-trio/SKILL.md)）：
  - **[Zhiyimap](https://github.com/Kai-Li-Solo-Dev/Zhiyimap)**（`v3.0+`）— 開工前行動圖書館目錄（`scan` → `packs` → `get`/`importers` ＋ `verify-report`），先縮出小範圍再開原始碼。
  - **[Zhiyilink](https://github.com/Kai-Li-Solo-Dev/Zhiyilink)**（`v0.2.3+`）— Spec ↔ Code 漂移檢查（先跑一次 `zhiyilink scan .` 建立 `.zhiyilink.json`）。
  - **[Zhiyienv](https://github.com/Kai-Li-Solo-Dev/Zhiyienv)**（`v0.3.1+`）— 靜態環境變數與設定邊界稽核（`--mode service|cli|library`）。

## 6. Zhiyi 能保證——與不能保證——什麼

Zhiyi 能保證每顆單元都清楚、可追蹤、隨時可重造；但它**不能替你做產品架構決策**。如果人放棄思考整體結構、全部丟給 AI，就算每個單一函式都寫得乾乾淨淨，整個系統依然可能一團亂。只有你能守住大方向——Zhiyi 做的，是把方向盤留在你手上。
