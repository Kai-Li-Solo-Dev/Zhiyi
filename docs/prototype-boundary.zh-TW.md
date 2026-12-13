# 畫結構圖之前：用 Prototype 找出真實邊界

> [English](prototype-boundary.md) | **繁體中文**

`docs/using-zhiyi.zh-TW.md` 說明了「為什麼」要先做 Prototype 再交給 Zhiyi。這份指南補充「怎麼做」，讓你用 Prototype 切出乾淨的系統邊界，而不是白寫一堆沒用的程式碼——也包含怎麼判斷什麼時候該縮減範圍或直接停損。

---

## 什麼時候需要「真資料 Prototype」？

如果規則已經很明確、輸入輸出也乾淨（例如固定格式解析或純邏輯計算），可以跳過 Prototype，直接寫 `structure_map.md`。

符合以下任一條件時，先跑一次**真資料 Prototype**：

- 輸入來自混亂的外部系統（真實信箱、第三方 API、多語言程式碼庫）；
- 你還不知道長尾的 edge case 到底有多少；
- 你不確定「工具做完自動化之後，留給人類處理的殘餘工作量」是不是真的負荷得起。

---

## Zhiyi Prototype 的三條鐵律

1. **必須跑在真資料上，不要只測 5 筆假資料。** 假資料永遠測不出長尾爆炸。如果你要解的是 18 萬封信或真實專案，就拿真實資料的切片來跑（唯讀／dry-run）。
2. **設時間盒，不管結構漂不漂亮。** 抓 1–3 小時，不走 KP1–KP4、不追求優雅抽象。Prototype 唯一的任務是測出「確定性規則會在哪裡失效」。
3. **產出是「邊界表」，不是程式碼。** 不要把 prototype 的程式碼直接扶正成正式 unit。測完收進 `prototype/` 當參考（或直接刪掉），讓 Zhiyi 照著 `structure_map.md` 重新建構正式核心。

---

## 四格邊界檢查表（Boundary Sheet）

進 `structure_map.md` 之前，根據 Prototype 在真資料上的結果，先填完這四格：

| 分類 | 要回答的問題 | 最後變成 Zhiyi 裡的什麼 |
|---|---|---|
| **YES** | 哪些事可以用確定性規則高把握判斷？ | 進 `structure_map.md` 成為正式核心 unit |
| **NO** | 哪些事高風險、不可逆，或規則永遠無法安全判斷？ | 變成 fail-closed 硬護欄（直接拒絕／封鎖） |
| **UNDECIDED** | 哪些屬於灰色地帶？在**真資料**裡還剩幾筆／佔幾 %？ | 留給人類裁決的清單（例如 `DECISIONS.md` 或互動確認） |
| **STOP CHECK** | 人類真的處理得完那些 `UNDECIDED` 嗎？把歷史存量清完一次後，明天會不會又長回來？ | 若答**不行** → 在進正式建構前先改題目或停損 |

**STOP CHECK** 是最多人漏掉的一格。少了這格，Zhiyi 還是會幫你把程式寫得乾乾淨淨、測試全綠，但實際拿來用時，人類根本消化不完剩下的未決項目。

---

## 兩個真實案例對照

### 案例一：Prototype → 正式重建（`Zhiyilink`）

- **Prototype：** 一支粗糙的小型 Python 腳本（`v0.1`），直接跑在真實 repo 上觀察 Spec ↔ Code 漂移實際怎麼發生。
- **測出的邊界：** 確定性語法解析與比對放進核心（`YES`）；模糊的自然語言判斷不碰（`NO`）；每次 commit 剩下的警告量很小，開發者看一眼就能處理（`STOP CHECK` 通過）。
- **結果：** 丟掉 prototype 程式碼，寫成 `structure_map.md`，用 Zhiyi 重建成 7 個 Rust units。

### 案例二：Prototype → 改定位並停損（`Zhiyimail`）

- **原本目標：** 清理累積 18 萬封的 Gmail 信箱，並讓它以後保持乾淨。
- **真資料 Prototype 暴露的現實：**
  - **YES：** 只讀標頭的總覽地圖（`BIG_MAP.md`）、去重後的寄件來源與訂閱清單（`SUBS.md`），以及透過 `fsync` JSONL Write-Ahead Log 做的可逆標籤整理。
  - **NO：** 永久刪除（`EXPUNGE` / `messages.delete`）、動到 2FA 驗證碼、銀行帳單／發票、`.gov` 網域、星號信件或自己回覆過的信串（`SENT` anchors）→ 全部鎖進零 LLM 的 Rust 硬保護核心。
  - **UNDECIDED：** 就算做了嚴格的確定性過濾，灰色地帶還是剩下數萬封信。
  - **STOP CHECK（對原目標不通過）：** 清理「歷史存量（18 萬封舊信）」跟擋住「未來流量（每天新來的廣告信）」是兩個不同的問題；加上 Gmail API 與 `List-Unsubscribe` 無法保證全面退訂，原本想做的「一般人用起來很爽的清信工具」並不成立。
- **結果：** 不再花幾週硬做完整消費級清信工具，而是重新定位成**給 AI Agent 使用的本地 fail-closed 郵件安全層**（2 個 Rust units + 5 個 Python units，26/26 E2E 通過）並在此停損。

---

## 可直接貼給 Maintainer Agent 的 Prompt

開始寫 `structure_map.md` 前，可以直接把這段貼給 Claude Code、Cursor 或你的 Maintainer agent：

```text
在寫 structure_map.md 之前，先在 prototype/ 裡做一個用完即丟的 Step 0 prototype。

規則：
- 先不要設計完整架構，也不要跑 Zhiyi KP1-KP4。
- 拿真實資料來跑（只做唯讀或 dry-run，絕對不要改動線上資料）。
- 這次的交付物不是正式程式碼，而是跑完後填出一份四格邊界檢查表（Boundary Sheet）：
  1. YES：哪些事確定性規則可以穩定處理。
  2. NO：哪些事必須硬封鎖或直接拒絕（fail-closed）。
  3. UNDECIDED：灰色地帶有哪些，以及在真資料裡的實際筆數／比例。
  4. STOP CHECK：剩下的 UNDECIDED 數量人類是否負荷得起？解決存量後，未來流量會不會讓問題重演？

把邊界檢查表給我看，等我拍板決定要不要做、邊界怎麼切，再開始寫 structure_map.md。
```
