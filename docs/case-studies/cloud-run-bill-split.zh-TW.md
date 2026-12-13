# 全雲端實跑：每個角色都用 CLI 重建 bill-split（2026-12-11）

> [English](cloud-run-bill-split.md) | **繁體中文**

**我們嘗試做什麼：** 在完全雲端的環境裡，從頭到尾用 Zhiyi 做一次。環境是 Claude Code 的雲端容器，沒有 GPU、沒有本機模型、沒有 API key，網路只放行特定網址。每個角色（Architect、規格稽核、Builder、整體稽核）都用 `claude` CLI。題目是照 map 重建 [`examples/bill-split`](../../examples/bill-split/)。

**做到什麼程度：** KP1 到 KP4 全部通過，實跑驗收逐字核對 `node cli.ts trip.json` 印出的報告。結果放在原範例旁邊，叫 [`examples/bill-split-cloud`](../../examples/bill-split-cloud/)，下面提到的檔案都在那裡。更大的收穫是發現 *structure map* 本身缺兩樣東西：沒有「使用情境」，也沒有地方寫「刻意接受」。這兩點記在 [#104](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/104)。

## 1. 設定環境

大部分卡關都在設定，沒有一個是流程邏輯本身的問題。

| 問題 | 怎麼處理 |
|---|---|
| 沒有 `bwrap`，KP2a、KP3、KP4 的沙盒跑不起來 | `apt-get install bubblewrap`，這個容器裝了就能用 |
| 網路政策擋住 DeepSeek | 改用容器裡本來就有的 `claude` CLI |
| 選模型要手改 `[models.*]`，而且預設指向作者本機的代理 | `zhiyi models use claude-cli`（#103 新增） |
| Node 22 在沙盒 2GB 記憶體限制下跑不動 TypeScript | 改裝 Node 24（CI 本來就用 24）。`zhiyi doctor` 現在會提醒 |

## 2. 第一次嘗試：用原本的 map

Architect 設計了 4 個函式、83 個測試案例。冷審（KP2b）接著給了兩次 FLAG：

1. **沒定義溢位怎麼辦。** 餘額超過 `Number.MAX_SAFE_INTEGER` 時該怎麼處理，map 和 spec 都沒寫。人決定：直接報錯。
2. **我補進 spec 的溢位規則跟加總順序有關**，結果 `settleDebts` 會拒絕 `computeBalances` 算出來的合法結果。只有空白的名字、「排序」指的是哪種排序，也都沒定義。

**人喊停：** 打開整體稽核，回頭重看 map，想清楚這個工具到底要做什麼，問題出在「沒定義清楚」還是「根本性落差」。`zhiyi gate map` 對原本的 map 給了 FLAG：

- **根本性落差：** map 自己的參考結構寫「欠最多的付給應收最多的，讓轉帳最少」，但它的試跑和 spec 都是**照字母順序**配對。用 `trip.json` 這趟行程算，要轉 3 次，不是 2 次。單元層級的冷審看不到這點，因為它只拿設計去對 spec。
- **根本性落差：** 目標寫的是 `node cli.ts`，卻沒有任何單元負責 CLI。`acceptance.json` 只有 `{"ok": true}`，什麼都沒檢查。
- **沒定義清楚：** 零頭分怎麼分、餘額為 0 的人要不要列出、名字的規則。
- **沒有輸入範圍：** 溢位問題會出現，只是因為 map 從沒說過輸入最大會多大。

**人：** 缺的是「誰在用、在什麼情況下用、用什麼用」。把這個寫下來，map 和 spec 就有標準可以對照檢查。

## 3. 重寫 map：§0 使用情境，再加 §3a 刻意接受

[`structure_map.md`](../../examples/bill-split-cloud/structure_map.md) 現在第一段就是使用情境：
- **誰、什麼時候：** 一群朋友，旅行或一個月結束時結算一次。
- **用什麼：** `node cli.ts expenses.json`，再照著結果用手機轉帳。
- **範圍：** 最多 10,000 筆、100 人，單筆最多 1,000,000.00。
- **依序重視：** 每一分都要準、錯了就大聲報錯、轉帳越少越好、重跑結果一樣。

結清規則、上限（只寫在 `types.ts` 一個地方）、CLI、實跑驗收案例，都是從使用情境推出來的。

新的 map 接著跑了 8 次 `gate map`：

| 次數 | 發現 | 結果 |
|---|---|---|
| 1–2 | 空的參與者名單、格式錯誤的紀錄、餘額的上限、驗收裡的報告原文 | 修掉：真正的缺口，靠使用情境就能回答 |
| 3 | 上限寫在兩個地方；`Amy` 和 `amy` | 上限改成只寫在一個地方 |
| 4–7 | 控制字元、`->`、U+2028、bidi、NFC 正規化順序、看起來像金額的名字、同一筆裡重複的名字 | 每補一條規則，就冒出新的邊角 |
| 8 | — | **PASS** |

**人喊停：** 整體稽核有用，也有風險。它對照的標準是*完美*，不是*符合這個情境*。我們要的是一個能長期維護的工具，而一個情境能接受的範圍其實很寬。所以第 3 到 7 次加上的名字規則全部拿掉，另外新增 **§3a 刻意接受**：列出每個考慮過、決定接受的情況，附上理由。這些情況用報告的人都看得到，例如 `Amy` 和 `amy` 會出現成兩行。最後通過的 map 比前一版**更短**。

## 4. 從頭跑一遍流程

| 步驟 | 結果 | 時間 |
|---|---|---|
| KP1 check-prep | PASS | 幾秒 |
| Architect | 9 個函式、137 個案例，再跑一次 `--only` 之後變成 180 個 | 5 分 04 秒 + 2 分 17 秒 |
| KP2a check-design + TypeScript 預檢 | PASS | 幾秒 |
| KP2b 冷審 | FLAG、FLAG、PASS。第 1 輪：spec 措辭問題（「不能 import」跟 `types.ts` 衝突）加上缺案例。第 2 輪：三項由人依 §3a 決定接受 | 每輪約 1 分鐘 |
| KP3 盲寫 Builder | 9 個函式全部第一次就通過，每次 `claude -p` 呼叫 2–4 秒 | 41 秒 |
| KP4 組裝 | [`core/split_core.ts`](../../examples/bill-split-cloud/core/split_core.ts)，172 行，通過 `tsc --strict` | 幾秒 |
| 薄外殼 + 實跑 | [`cli.ts`](../../examples/bill-split-cloud/cli.ts)，18 行；[`acceptance.json`](../../examples/bill-split-cloud/acceptance.json) 5 個欄位全部吻合 | — |

**成本：** 計費 $0。command 模式沒辦法計算訂閱制的 token。最後這個單元的 [`usage.jsonl`](../../examples/bill-split-cloud/units/split_core/usage.jsonl) 記了 14 次呼叫（Architect 2 次、稽核 3 次、Builder 9 次），模型共花 634 秒。在這之前還有第一次嘗試（Architect 2 次、稽核 2 次）和 9 次 `gate map`。

**實際花的時間：** 大約 16:45–18:25（UTC+8）。大部分時間花在步驟之間的討論，不是模型在跑。

## 5. 跟原範例比較

| | [`bill-split`](../../examples/bill-split/) | [`bill-split-cloud`](../../examples/bill-split-cloud/) |
|---|---|---|
| 模型 | DeepSeek API | 每個角色都用 `claude` CLI，在雲端容器裡跑 |
| Map | 參考結構、目標、試跑 | 加上 **§0 使用情境** 和 **§3a 刻意接受** |
| 結清 | 照字母配對（這趟行程轉 3 次） | 欠最多的先付（轉 2 次） |
| 上限 | 沒有 | 從使用情境來，只寫在 `types.ts` |
| CLI | 沒有 | `cli.ts`，只負責輸入輸出 |
| 驗收 | `{"ok": true}` | 實跑的報告原文和結束碼 |
| 規模 | 3 個函式 | 9 個函式、180 個案例、172 行 |
| 型別檢查 | `RawExpense \| None`（Python 的寫法，`tsc` 不接受） | 通過 `tsc --strict` |

## 6. 找到的 harness 問題

| 問題 | 狀態 |
|---|---|
| Architect、Builder 的預設端點是作者本機的代理（`127.0.0.1:8789`） | 已在 #103 修好（會停下並指向 `zhiyi models`） |
| 指定了自己 key 的 slot，可能被送出別家的 key | 已在 #103 修好 |
| 繁中版 `init-unit` 寫入 `writer: gemma4`（作者的 GPU 預設） | 已在 #103 修好 |
| `zhiyi architect` 的說明文字只要有英文撇號就會失敗（「No closing quotation」） | 跟這份案例研究在同一次修改中修好 |
| Node 22 在沙盒記憶體限制下跑不動 TypeScript，`doctor` 不會提醒 | 已修：Node 低於 24 時 `doctor` 會提醒 |
| `doctor` 建議用 `--slot scout`，但 `zhiyi models` 不接受這個角色 | 已修：`doctor` 改檢查選用的 `gate`；Scout 用自己的本機小模型 |
| map 沒有使用情境，也沒有「刻意接受」清單；稽核會一路推向完美 | [#104](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/104) |

## 這次實跑看到的

- **使用情境就是秤。** 沒有它，每個邊界都只能猜，稽核就一層一層往下挖。
- **角色之間要平衡。** 整體稽核抓到了任何單元層級檢查都看不到的偏離。但放著不管，它的*完美*標準也會讓 map 一直變大。什麼是必要、什麼可以接受，由人決定，§3a 把這個決定寫下來。
- **好改裝跟關卡一樣重要。** 設定時遇到的每個問題都跟環境有關。把每個跟環境有關的部分做成可以替換、有預設的零件（就像 `zhiyi models` 對模型做的那樣），是 #104 記下的方向。
