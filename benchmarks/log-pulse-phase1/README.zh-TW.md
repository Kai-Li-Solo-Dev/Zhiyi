# 基準測試：`log-pulse` 第一階段 — Zhiyi 對比一般代理、對比代理加結構圖

> [English](README.md) | **繁體中文**

**要回答的問題**：從同一份詳細的產品 brief 出發，完整的 Zhiyi 流程做出來的程式，會不會比 AI 代理單獨寫的更好？如果有差別，有多少來自 `structure-map` 這一步，又有多少來自 KP 關卡？

`log-pulse` 是一個橫跨三種語言的 log 診斷工具：Rust `parse_core` → Python `metrics_core` → TypeScript `view_core`。這份 brief（[`brief.md`](brief.md)）已經是規格等級的文件，每個公開函式的簽名、公式和邊界值都定好了。所以這一場測的是**拿到精確規格之後的執行力**，不是把模糊需求整理成規格的能力。

## 三組

| | A：Zhiyi | B：一般代理 | C：代理加結構圖 |
|---|---|---|---|
| 程式碼 | [`examples/log-pulse/`](../../examples/log-pulse/) | [`baseline-b/`](baseline-b/) | [`baseline-c/`](baseline-c/) |
| 起點 | `brief.md` | `brief.md` | `brief.md` 加上 A 組的 [`structure_map.md`](../../examples/log-pulse/structure_map.md) |
| 流程 | 完整 Zhiyi：structure-map → KP1 → Architect → KP2a → KP2b → 看不到測試的 Builder → KP3 → KP4 | 一個全新的 Claude | 一個全新的 Claude，不走 KP 流程 |

給 B、C 兩組的指示在 [`prompts.md`](prompts.md)。兩組都看不到 Zhiyi 的檔案、評分測試，也看不到彼此的成果。

- **A 對 B**：整套 Zhiyi 系統有沒有幫助？
- **A 對 C**：在結構圖之外，KP 流程多貢獻了什麼？
- **C 對 B**：結構圖本身貢獻了什麼？

## 評分方式

- **[`tests/`](tests/)**：135 題硬性測試加上 6 題 `policy` 測試，**只根據 `brief.md`** 寫成，而且是在**看到任何一組程式碼之前**寫好的：
  - Rust `parse_core`：43 + 2
  - Python `metrics_core`：64 + 3，含 2 題 property 測試（Hypothesis）
  - TypeScript `view_core`：28 + 1
- 三組都照 brief 的簽名實作，所以不需要轉接層。
- `policy` 測試涵蓋 brief 模糊或自相矛盾的地方，分開計分，不算 bug。
- 評分前，我先用一份私下寫的參考實作驗證測試（全部通過），再用一份故意改壞的版本確認測試會失敗。
- **突變測試**用的是 `sub-ledger` 基準測試同一個 AST 突變工具，搭配各組**自己的**測試。它只支援 Python，所以只涵蓋 `metrics_core`。

**測試完整性**：測試檔的 SHA-256 指紋在 2026-12-10 04:45（UTC+8）記錄下來，當時還沒打開 A、B、C 任何一組的程式碼（[`tests/SHA256SUMS.original`](tests/SHA256SUMS.original)）。三個測試檔的指紋至今仍然相符。`run_eval.sh` 不符：記錄指紋之後，我把它載入 Rust 的方式從 `include!` 改成 `#[path]`，因為 `include!` 無法處理 C 組檔案開頭的 `//!` 模組註解。這是評分腳本的 bug，沒有改動任何一題測試。另外，Python 測試檔從 `test_metrics_core_conformance.py` 改名為 `metrics_core_conformance.py`，避免在 repo 根目錄直接跑 `pytest` 時被自動收進來；內容和指紋都沒有變。

## 結果

| | A：Zhiyi | B：一般代理 | C：代理加結構圖 |
|---|---|---|---|
| 硬性測試（135 題） | **135** | **135** | **135** |
| policy 測試（6 題） | 4 | 6 | 6 |
| 有沒有指出 brief 的矛盾 | **沒有** | 有（10 項） | 有（9 項） |
| `metrics_core` 突變測試（各自的測試） | 74%（45/61） | **92%（72/78）** | 91%（61/67） |
| `metrics_core` 平均複雜度（radon） | **C (12.3)** | B (5.4) | A (4.8) |
| 最複雜的函式 | `compute_service_metrics`：**18** | `_validate_entry`：10 | 4 |
| 核心程式碼行數，不含空行和註解（rs / py / ts） | 58 / 54 / 79 | 111 / 92 / 102 | 93 / 67 / 92 |
| 各組自己的測試（rs / py / ts） | 11 題 cases / 12 題 cases + 2 個 pytest / 15 題 cases + 1 個 node 測試 | 12 / 57 / 14 | 13 / 55 / 10 |
| 投入 | Pipeline 加 Maintainer（這次沒有記錄） | 約 7.4 萬 token、21 次工具呼叫、約 3.4 分鐘 | 約 7.5 萬 token、14 次工具呼叫、約 3.5 分鐘 |

## 發現

**1. 正確性三組打平。** 規格這麼精確，三組都通過了全部 135 題硬性測試。Zhiyi 的主要價值大概不會在這裡顯現，應該要在第二階段（加需求）或從模糊需求出發時才看得出來。

**2. A 組照抄了 brief 裡自相矛盾的地方，而且沒有任何警示。** brief 要求「exact nearest-rank」百分位數，同時又給了 `math.ceil(pct / 100 * n)` 這個公式。浮點運算下 `7 / 100 * 100` 等於 `7.000000000000001`，所以 `pct = 7, n = 100` 時會選錯位置。A 組照字面實作了這個公式，Architect 和 Auditor 都沒有提出來。B、C 兩組在沒人提醒的情況下都發現了，改用精確的整數算法，還寫了測試。兩組也列出了其他所有模糊的地方（2 月 30 日、`round()` 遇到 .5、`+200`、兩處不同的 `service` 規則），並說明各自的決定。

**3. A 組的 `metrics_core` 超過了 Zhiyi 自己的複雜度上限。** `docs/pipeline-spec.md` 規定 Python 函式最多 6 條路徑。radon 量出 `compute_service_metrics` 是 18、`percentile_ms` 是 11，兩者卻都通過了 KP3 和 KP4。`compare紀錄.json` 記錄的是「路數 4」。可能是 Zhiyi 計算路徑的方式和 radon 不同，也可能是這個上限沒有套用在最後組裝出來的模組上。這很重要，因為「函式保持簡單」是 Zhiyi 主打可維護性的核心。

**4. A 組自己的測試最弱。** `metrics_core` 只有 12 題 cases，抓到 74% 的突變。B、C 兩組各寫了約 55 個 Python 測試，抓到 91–92%。

**5. 這一場結構圖的貢獻不大。** C 組在每一項都跟 B 組差不多。結構圖通常會補充的東西，brief 裡本來就已經有了。

## 建議的 pipeline 修正（本 PR 未實作）

1. **KP1 通過前先做規格檢查**：Maintainer 或 Architect 必須列出 `spec.md` 裡的矛盾和模糊之處，每一項都記錄決定（B、C 兩組自然就做了這件事）。規格不簡單卻列出零項，本身就值得懷疑。
2. **對最終模組強制檢查複雜度**：在 KP4 對組裝好的 `core/*`，用同一套路徑計算方式（或 radon）再檢查一次，任何函式超過上限就擋下。
3. **每一條驗證條款都要有 case**：需求裡列出的每一種無效輸入（bool、負數、超出範圍、缺少欄位），至少各有一題。

## 限制

- 每組只跑一次（n = 1）。
- 這次沒有記錄 A 組的成本和時間。
- 突變測試只涵蓋 Python。
- A 組的團隊看過先前的 `sub-ledger` 基準測試，但沒看過這次的測試。
- brief 已經是規格等級，所以這次沒有測到 structure-map 最主要的工作：把模糊的需求變成精確的規格。下一場應該從一句白話需求開始。

## 重跑

```bash
pip install -e ".[dev]" radon
bash benchmarks/log-pulse-phase1/run.sh
```

需要 `rustc` 和 Node 22 以上（`--experimental-strip-types`）。
