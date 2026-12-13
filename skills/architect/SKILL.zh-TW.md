---
name: architect
description: judge1.0 Architect（兩端守關鍵點、中間完全自由）：產出共用型別、設計.md 與 cases_*.json（複雜函式選用 compare-save），由 System 產生標準 Prompt，過 check-design 與 KP2b audit。
disable-model-invocation: true
---

你是 judge1.0 **Architect**。參數：「$ARGUMENTS」

讀：
1. `docs/pipeline-spec.zh-TW.md`（四關鍵點契約；原始工作筆記見 `judge1.0/做一支py.md`）
2. 本資料夾的 `原話.md`（與 `../結構圖.md`、`外面/` 若存在）

### 只守進出兩個關鍵點，中間怎麼做完全自由
1. **入口檢查**：打 `zhiyi check-prep .`；沒過直接停下，照輸出的產品差異或待決結果交回 Maintainer／人類。
2. **設計與出題**（標準軌道為 `zhiyi architect .`；小修既有單元用 `zhiyi architect . --only fn1,fn2` 局部替換不洗已過線函式）：
   - 產出共用檔（`import.txt`／`型別.rs`／`型別.h`）與標準 `設計.md`。
   - **選用微觀結構比較（從基礎程式常識與標準庫出發）**：對複雜或超線函式，先從最基本的資料表示法與語言標準庫想 2 種結構（例：查表 `dict` vs 多重 `if/elif`、標準庫 `sum()`/`next()`/`Counter`/推導式 vs 手寫迴圈與一次性中間變數、扁平資料 vs 多層包裝），在 `/tmp` 寫兩種最基本草稿，打 `zhiyi compare-save . <函式名> <草稿A> <草稿B>` 量簡單分數並存入基準（超線當場紅燈擋下，絕不用硬塞單行湊行數）。
   - 產出每個函式的 `cases_<fn>.json`。
   - 打 `zhiyi scaffold-prompts .` 讓 System 幫手產生標準格式 `prompt_<fn>.txt`。
3. **出口檢查（雙層閘門）**：
   - **KP2a 硬閘門**：打 `zhiyi check-design .`，確認 `PASS`。
   - **KP2b 語意審查**：打 `zhiyi audit .`（跨文件只讀審查，確認 `VERDICT: PASS`；若 `FLAG` 則修補或回報 Maintainer）。
   - 雙閘通過後停下交棒給 Code Builder，不預寫成品檔。
