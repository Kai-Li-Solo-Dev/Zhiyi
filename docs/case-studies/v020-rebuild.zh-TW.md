# 維護案例：Zhiyi `v0.1` → `v0.2.0` 重造實錄（程式碼直接砍半）

> [English](v020-rebuild.md) | **繁體中文**

**日期**：2026-12-14 · **PR**：[#162](https://github.com/Kai-Li-Solo-Dev/Zhiyi/pull/162)  
**驗證命題**：當專案累積結構債時，不要在舊骨架上繼續疊補丁——停下來重畫 `structure_map.md`，丟掉舊碼從地圖重建，並用真機實測把每一條接縫收斂歸零。

---

## 前後對照（`zhiyi/` 產品碼）

| 指標 | `v0.1`（#162 前之 `main`） | `v0.2.0`（#162 合併後） | 變化 |
|---|---|---|---|
| **`zhiyi/` 檔案數** | 92 檔 | **52 檔** | **-43%** |
| **`zhiyi/` 總行數** | 18,574 行 | **9,292 行** | **-50%** |
| **核心複雜度** | 37 個函式 `CC > 10`（靠 CI ratchet 撐） | **14 顆 Core 全部 `CC <= 6`、`<= 25` 行** | 徹底移除 ratchet |
| **執行期 Python 依賴** | `ruff>=0.8.0` | **0（純 Python 3.11+ 標準庫）** | 零依賴 |
| **核心測試覆蓋** | 分散式舊測試 | **853 個盲測案例＋21 組 E2E Glue 測試** | Manifest 雜湊鎖定 |
| **開啟中結構 Issue** | 13 個歷史 Issue（`#17`–`#160`） | 核心與沙箱全面收斂；三兄弟工具實機接通 | — |

產品碼直接少了一半，功能反而**新增**了原生 `api` / `local_zone` 模型傳輸、5 語言內建 Preset＋`[lang.<name>]` TOML 擴充、統一 13 指令 CLI/MCP、`expansion_guard`，以及 `Zhiyimap`、`Zhiyilink`、`Zhiyienv` 真實 JSON → `FactEnvelope` 橋接。

---

## 為什麼選擇重建，而不是繼續打補丁？

`v0.1` 累積到 92 支檔案，夾雜中英文雙檔名、硬編碼個人 `$HOME` 預設、`send.sh`＋`prlimit --as=2GB`，還有 37 支 `CC > 10` 的函式。在這種骨架上修補 13 個結構性 Issue，只會讓系統越補越肥。

因此我們凍結 `v0.1` 當需求參考，以**三段式二分法**重畫 [`structure_map.md`](../../structure_map.md)：
1. **Layer 1 — System Core**：14 顆零 I/O 純標準庫單元，嚴格 DAG。
2. **Layer 2 — System Glue**：薄 I/O 殼（每檔 `<= 300` 行、每函式 `<= 40` 行），所有判定委託 Core。
3. **Layer 3 — Outside System**：5 個可抽換角色 Skill ＋ 人類拍板。

---

## 真機實測收斂循環（`r1` → `r7`）

這次重造最清楚的驗證結果：**Layer 1 Core（853 個盲測案例）在全部 7 輪迭代中零迴歸。** 所有真問題都出現在 **Layer 2 Glue 接縫**，且全靠真機環境（真實 DeepSeek API、真實 RTX 3060 `llama-server`、真實 `bwrap`、真實三兄弟工具與跨平台 CI）抓出：

| 輪次 | 真機實測抓到的問題 | 根源與修復 |
|---|---|---|
| **r1**（All-Cloud DeepSeek ＋ Hybrid RTX 3060 Gemma 4 12B） | 1. `bwrap` 在 `/tmp` 下 `Can't chdir`，且未隱藏宿主 `$HOME`。<br>2. `local_zone` 的 `reset_slot` 在未加 `--slot-save-path` 時回 `501`。<br>3. Raw `/completion` 缺 `n_predict`/`stop` 導致 60s timeout。<br>4. `model_client` 尚無原生 `api`/`local_zone` transport。<br>5. 5 個 CLI 指令尚未接線。 | 修正 `bwrap` 掛載順序（`--tmpfs /tmp` 與 `--tmpfs $HOME` 移到 `--bind <cwd>` 前）、補 `n_predict`/`stop` 與 `501` 提示、實作原生 `api`/`local_zone` transport、接完所有 CLI（`r2`：11/11 pytest）。 |
| **r2**（原生 `model_client` ＋ `/tmp` 全套 CLI） | 1. `zhiyi decide` → `zhiyi audit` 同倉串跑炸 `exit 3: effective_status is invalid`。<br>2. `zhiyi build` 在主行程 `importlib` 且寫死 `zhiyi/core/<unit>.py`。<br>3. Gemma 4 在 raw `/completion` 未套 `<\|turn>` 模板時退化吐 `000000...`。 | 帳本 I/O 與 reconcile 統一收斂至 `_config_io.py`、抽離走沙箱且讀 `target_src_root` 的 `_exam_runner.py`、`local_zone` 接入 `POST /apply-template`（`r3`：14/14 pytest）。 |
| **r5 → r6**（實機安裝 `Zhiyimap` v2.1.0 ＋ `Zhiyilink` ＋ `Zhiyienv` v0.3.1） | 1. 三支 Bridge 傳 `--format json` 不符真實工具 CLI，且缺原生 JSON → `FactEnvelope` 轉譯。<br>2. `doctor --strict` 測試假設機器必缺工具，在三工具全裝齊（`unchecked=0`）時反而失敗。 | 補齊三支原生 JSON 轉譯器並修正環境相依測試（`r6`：20/20 pytest、`doctor --strict` exit `0`）。 |
| **r7**（PR 前收尾 ＋ 異廠牌冷審查 ＋ 跨平台 CI） | 1. 非 `--json` 終端機輸出為單行 JSON。<br>2. **DeepSeek 冷審查**抓出 CI 測 Python `3.14` 但 `pyproject.toml` 漏標 `3.14`。<br>3. **Windows 真機 CI** 驗證兩件事：原生 Windows 正確觸發 Tier-2 fail-closed（`exit 3`），且 git CRLF 造成 `.build_manifest.json` SHA-256 不符。 | 新增 `_text_render.py`（21/21 pytest）、補齊 Python `3.14` classifier、CI 正面斷言 Windows `exit 3`、新增 `.gitattributes`（強制 LF）→ **Linux / macOS / Windows 7/7 全綠**。 |

---

## 給真實專案維護的 4 個結論

1. **小切塊＋硬契約，讓強模型高速且安全地前進**：14 顆小 DAG 單元配無歷史 Subagent，重造過程完全沒有長對話衰減。
2. **光靠單元測試抓不到 Glue 接縫**：接上真實 DeepSeek、本機 `llama-server`、`bwrap` 與三兄弟工具後，才把所有跨邊界問題一次挖乾淨。
3. **PR 前異廠牌冷審查非常划算**：用 Gemini 寫完、換零歷史 DeepSeek 冷審查，立刻抓出 `pyproject.toml` 與 CI 的版本矩陣落差。
4. **「刪掉一半程式碼」就是最好的維護**：從 18.5k 行瘦身成 9.3k 行且零執行期依賴，證明「重畫地圖再重建」遠勝在舊骨架上無限打補丁。
