# Benchmark

> [English](README.md) | **繁體中文**

## Benchmark（只測到 Zhiyi 的一半）

> **重要：**以下每一份 benchmark 都是**完全沒有人類參與**跑出來的：丟一個需求進去，建一次就結束。這只測到產線本身，也就是 Zhiyi 的一半。上面說的來回討論和人類喊停，才是 Zhiyi 真正為之而生的部分，目前還沒被測量，也是最難公平測量的部分。

同一份 app 等級的需求（[`local-vault`](../benchmarks/local-vault-phase1/)：用 Rust + TypeScript 寫的 Markdown 筆記引擎），用同一套與語言無關的測試資料評分（B／D 顯示有記錄用量的第 2 輪；第 1 輪同樣收錄在 [`benchmarks/local-vault-phase1/`](../benchmarks/local-vault-phase1/)）：

| | A — Zhiyi | A1 — Zhiyi，本機 LoRA 重建 | C — Opus + 結構圖 | B — 單純 Opus | D — 單純 Haiku |
|---|---|---|---|---|---|
| 硬性檢查通過數 | 152 / 154 | **154 / 154** | **154 / 154** | 153 / 154 | **154 / 154** |
| Policy 項目 | 48 / 51 | 48 / 51 | **51 / 51** | 51 / 51 | 49 / 51 |
| 程式碼行數（nloc） | **396** | 455 | 1,290 | 1,581 *（第 1 輪：2,416）* | 1,509 *（第 1 輪：1,510）* |
| 最高循環複雜度 | **9** | 10 | 24 | 22 *（第 1 輪：28）* | 21 *（第 1 輪：15）* |
| 複雜度超過 10 的函式數 | **0** | **0** | 7 | 8 *（第 1 輪：16）* | 12 *（第 1 輪：8）* |
| 複雜度超過 15 的函式數 | **0** | **0** | 2 | 3 *（第 1 輪：8）* | 4 *（第 1 輪：0）* |
| 產線（Architect + Auditor + Builder） | 31 次呼叫，約 11 萬 token，$0.08 | 46 次呼叫，$0.20（Auditor 和大部分 Builder 在本機 GPU 上跑，$0） | — | — | — |
| Maintainer / 代理對話 | 約 36 萬新 token，29 分鐘 | 約 28.9 萬新 token，47 分鐘 | **8.8 萬 token，5.2 分鐘** | 10.8 萬 token，8.0 分鐘 | 14.0 萬 token，6.0 分鐘 |

*A1*（[`examples/local-vault-hybrid/`](../examples/local-vault-hybrid/)）是之後的一次 Zhiyi 重建：Auditor 和 Builder 用作者自己訓練的 [Gemma 4 CPT-LoRA adapters](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA)（不是原版 Gemma），Architect 和最難的 3 個 Rust 函式用 DeepSeek。它的結構圖是在 A 組的 `<h7>` 錯誤之後修正過的（補上「只有 `h1`–`h6`」），所以這是「用更好的結構圖重建」，不是同一個起點的比較。

**這代表什麼：**
- **結構圖本身的價值可以遷移：**只把 A 組的 `structure_map.md` 交給單純的 Opus 代理（C 組），它用的 token 比其他單純代理組都少（8.8 萬 vs. 10.8 萬–14.0 萬）、寫得更精簡（1,290 行），而且拿到全滿分（硬性 154/154、policy 51/51）。
- **產線關卡負責鎖住複雜度天花板：**A 組行數約只有 C 組的三分之一（含 Rust CLI 共 396 行），而且和 A1 是**僅有的兩組沒有任何函式超過 CCN 10**（C 組照著結構圖寫，但沒有機械上限，它的 `render_markdown` 依然長到 CCN 24）。
- **誠實的取捨：**壓低複雜度沒有讓正確性崩掉，但 A 組漏掉的兩處來自單元 spec 邊界沒寫死（`<h7>` 沒在單元規格裡限制上限），且 Maintainer 對話仍是主要 token 開銷。用修正後的結構圖重建（A1）就補上了這兩處，程式依然小而扁平。四份 benchmark（包括較早 Zhiyi 輸掉的場次）都完整放在 **[`benchmarks/`](../benchmarks/)**。

**Zhiyimap**（[`zhiyimap-phase1/`](zhiyimap-phase1/README.zh-TW.md)）：Zhiyi 輕量模式對比拿到同一份結構圖的三組單代理，比較程式碼結構和在三個真實 repo 上的掃描結果。10 個經過關卡的單元維持 CC ≤ 9，沒過關卡的外殼長到 50；拿到明確規則的單代理，自己的測試全綠，仍漏掉一個真實的 env 衝突。
