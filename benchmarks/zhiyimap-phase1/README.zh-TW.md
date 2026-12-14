# 基準測試：`Zhiyimap` — Zhiyi 輕量模式對比拿到同一份結構圖的三組單代理

> [English](README.md) | **繁體中文**

**要回答的問題**：[Zhiyimap](https://github.com/Kai-Li-Solo-Dev/Zhiyimap)（`v2.0.0`）是用 Zhiyi 從一份結構圖和一條核心準則做出來的。結果有多少來自結構圖和準則，又有多少來自 Zhiyi 的關卡？

Zhiyimap 是一個零 LLM 的 Python CLI，在動工前替 repo 畫地圖。它把 repo 掃成一份事實索引，讓代理只拉需要的切片，最後再拿索引驗收代理寫出的報告。

## Zhiyimap 怎麼做出來的

- **模式**：輕量模式、全雲端，每個角色都用 Gemini。產線 API $0，約用掉方案每週上限的 1%。
- **結構**：`units/` 下 10 個純標準函式庫單元（零 I/O，複雜度上限 CC ≤ 10），每個都走 Architect → 冷啟動 Auditor（KP2）→ 盲測 Builder（KP3），最後由一個薄 CLI 外殼 `intake.py` 組裝。外殼不經過關卡。
- **核心準則**，動工前先定下，分三段：
  1. **確定性抽取**（純程式，零 LLM）：全量掃描、5 態路徑分區、跨來源對帳、帶指紋的 `fact_id`，解析不了的一律標 `unknown`。
  2. **按需推理**（AI，透過可替換的 skill）：代理用 `list`、`get`、`importers` 只拉 2–5 個切片，不整檔讀進來。
  3. **確定性驗收**（純程式，零 LLM）：報告只要引用不存在的 `fact_id`，`verify-report` 就失敗。
- **結構圖**：[`structure_map.md`](structure_map.md)（v0.4，大部分是中文）。§0 列出需求；§0b 是判斷「哪些歸系統、哪些歸 AI」的規則。

### 在真實 repo 上校準（v1.0 → v2.0）

v1.0 之後，Zhiyimap 在五個真實 repo（Zhiyi、Aider、SWE-agent、browser-use、Celery）上實掃。每個雜訊都改掉了某個單元裡的一條規則：

| 撞到的問題 | 改了哪條規則 | 效果 |
|---|---|---|
| `.hypothesis`、`.jsonl`、`.mmd`、`.traj` 在 Zhiyi 上塞滿 `unknown` | 明確的程式碼／腳本副檔名表、`#!` shebang 偵測、忽略 `.hypothesis` | Zhiyi 的 `core_unknowns` 278 → 8 |
| `.env.example` 裡空白的 `KEY=` 造成 `""` 對 `None` 的假衝突 | `.env.example`／`.sample`／`.template` 的空白鍵視為「未設定」 | 假衝突消失 |
| SWE-agent 的 Bash 區域變數和裸 `$VAR` 造成假的 env 衝突 | 忽略腳本區域變數；裸 `$VAR` 視為「未設定」 | 只剩下真正的 `WEB_BROWSER_PORT` 衝突（`19321` 對 `8009`） |
| browser-use 的 PEP 735 `[dependency-groups]` 沒讀到 | `build_ci_core` 讀 `[dependency-groups]` | `build_ci.drift` 2 → 0 |
| `__main__.py` 和被核心匯入的模組被標成未引用 | 豁免 `__main__.py`；傳入 `core_imported_modules` | 未引用：SWE-agent 26 → 3，browser-use 8 → 2 |
| 單一稽核 skill 在架構總覽上浪費查詢 | 拆成 `SKILL_REPORT.md`（總覽）和 `SKILL_TASK.md`（PR 或 bug）；`verify-report` 預設只查捏造的 ID | browser-use 35 → 18 次查詢（75 個引用、0 個捏造）；Celery 24 次查詢（129 個引用、0 個捏造） |

這五個 repo 裡，有三個就是下面評分用的 repo。

## 四組

| | A：Zhiyi | B：單代理 v1.0 | C：單代理 v2.0 | D：公平單代理 v2.0 |
|---|---|---|---|---|
| 程式碼 | [Zhiyimap](https://github.com/Kai-Li-Solo-Dev/Zhiyimap) `v2.0.0` | 未保留 | 未保留 | 未保留 |
| 輸入 | `structure_map.md`，之後在真實 repo 上校準 | 只有 `structure_map.md` | `structure_map.md` + 所有 v2.0 功能的清單 | `structure_map.md` + 明確的 v2.0 schema 規則（每個模組一筆匯入事實、`status="conflict"` 的嚴格規則、跨來源 port 不一致偵測）+ 三段準則 |
| 流程 | 輕量 Zhiyi 流程，每個角色都用 Gemini | 一個全新的 Gemini 子代理 | 一個全新的 Gemini 子代理 | 一個全新的 Gemini 子代理 |

B、C、D 各自在獨立目錄裡工作，都看不到 Zhiyimap 的程式碼和測試，也都沒有複雜度上限。

- **A 對 B**：在結構圖之上，Zhiyi 還多帶來什麼？
- **C 和 D**：代理再拿到 v2.0 需求、接著再拿到規則和準則之後，還差什麼？

## 怎麼量

- **程式碼結構**：[`measure_compare.py`](measure_compare.py) 用 `ast` 解析每組的 Python，計算行數、函式數和循環複雜度（CC）。它的 CC 算法接近 Zhiyi 的關卡，但不完全一樣；差異寫在腳本開頭。
- **測試**：各組自己的測試，由各組自己跑。跟這裡其他基準測試不同，這次沒有共用的測試套件。
- **真實 repo**：同一支腳本在 SWE-agent、browser-use、Celery（463 個 `.py`）上跑每組的 `intake.py scan`，計算索引大小、事實數、`core` 衝突、`env` 衝突和未引用模組。
- **已知答案**：SWE-agent 裡一個真實的 env 衝突（`WEB_BROWSER_PORT`）、browser-use 裡一個複雜度熱點（`stats.py`），以及 `importers` 能不能用。

## 結果

### 程式碼結構

| | A：Zhiyi | B：單代理 v1.0 | C：單代理 v2.0 | D：公平單代理 v2.0 |
|---|---:|---:|---:|---:|
| 產品碼總行數／非空白非註解行數 | 4,742 / 4,068 | 2,433 / 2,063 | 2,978 / 2,500 | 2,932 / 2,513 |
| 產品函式數 | 257 | 52 | 74 | 95 |
| 最高 CC | 10 個單元內 9；外殼 50（`_scan_repo`） | 41 | 32 | 29 |
| CC 超過 10 的函式 | 1 / 257（0.4%），在外殼 | 21 / 52（40%） | 26 / 74（35%） | 18 / 95（19%） |
| 自己的測試檔／通過案例數 | 10 / 908（0.89 秒） | 5 / 27 | 3 / 18 | 2 / 18 |
| 測試碼非空白非註解行數 | 5,756 | 426 | 464 | 390 |

### 真實 repo

| Repo · 組別 | 掃描時間 | 索引／事實數 | `core` 衝突 | `env` 衝突 | 未引用 | 已知答案 |
|---|---:|---:|---:|---:|---:|---|
| SWE-agent · A | 0.46 s | 718 KB / 544 | 12 | 12 | 3 | 找到 `WEB_BROWSER_PORT` |
| SWE-agent · B | 0.64 s | 381 KB / 381 | 0 | 0 | 28 | 漏掉 `WEB_BROWSER_PORT` |
| SWE-agent · C | 0.32 s | 885 KB / 1,083 | 62 | 4 | 8 | 找到 `WEB_BROWSER_PORT` |
| SWE-agent · D | 0.28 s | 373 KB / 393 | 1 | 0 | 4 | 漏掉 `WEB_BROWSER_PORT` |
| browser-use · A | 0.68 s | 773 KB / 488 | 16 | 16 | 2 | 找到 `stats.py`；`ci_drift=0` |
| browser-use · B | 0.78 s | 796 KB / 752 | 2 | 2 | 6 | 找到 `stats.py` |
| browser-use · C | 0.95 s | 2,290 KB / 2,604 | 40 | 5 | 2 | 找到 `stats.py` |
| browser-use · D | 0.81 s | 693 KB / 537 | 2 | 2 | 3 | 找到 `stats.py`；`ci_drift=0` |
| Celery · A | 1.74 s | 1,617 KB / 1,164 | 12 | 8 | 6 | `importers` 正常 |
| Celery · B | 1.94 s | 2,083 KB / 1,543 | 0 | 0 | 34 | 沒有 `importers` |
| Celery · C | 2.32 s | 4,407 KB / 4,995 | 166 | 1 | 19 | `importers` 正常 |
| Celery · D | 2.15 s | 1,309 KB / 1,293 | 0 | 0 | 16 | `importers` 正常 |

每個 repo 只有一個衝突有已知答案。其他衝突沒有逐條核對，所以數字較高本身不代表較好或較差。

## 發現

**1. 複雜度上限只在有套用的地方守住。** 10 個經過關卡的單元都維持在 CC ≤ 9。在關卡外手寫的 CLI 外殼，`_scan_repo` 長到 CC 50，比 B、C、D 的任何函式都高。關卡放在哪裡就守哪裡，其他地方守不住。

**2. 明確的規則修掉了雜訊，修不掉漏抓。** C 每個 `import` 敘述寫一筆事實（Celery 上 3,803 筆匯入事實、4.4 MB），還把 165 筆跨類觀察（`reconcile.core_gaps`）標成 `status="conflict"`。D 拿到禁止這兩件事的規則後，Celery 上降到 1.3 MB、這類假衝突變成 0。D 也被明確要求偵測跨來源的 port 不一致，結果在 SWE-agent 和 Celery 上都回報 0 個 env 衝突，漏掉 `WEB_BROWSER_PORT`；它自己的 18 個測試全部通過。同一個代理寫程式又寫測試時，測試檢查的是它想到的東西，不是它漏掉的東西。

**3. 在 C 雜訊很多的輸出上，目錄模式照樣能做定點除錯。** 一個全新代理拿到 Celery PR #10970（短命執行緒在 RPC 回覆佇列上撞名），只給 C 的索引（4.4 MB、166 個衝突）。它查了 7 次索引（每次 56–68 ms），只開了 463 個檔案中的 2 個，就找到原因（`Celery.thread_oid`：`oid_from` → `uuid()`）。A 也是定位到 2 個檔案。C 的文字輸出沒有符號名稱，代理只好用 `--json` 加 `grep`；`--path` 則濾掉了假衝突和匯入邊。單代理版本的缺陷，在全 repo 稽核時傷得更重：那時 `--path` 濾不掉雜訊，漏掉的衝突也就一直漏掉。

**4. 在 C 上做一個小改動，碰到的每個函式複雜度都變高。** 在 C 的副本上套了兩個 v2.1 變更需求：用 `ast` 解析沒有副檔名、帶 `#!` 的 Python 腳本，以及在 `importers` 裡追蹤 `from pkg import submod`。淨增 59 行產品碼。原本 18 個測試維持通過，新增 4 個也通過（22/22，0.12 秒）。三個被改到的函式本來就都超過 CC 10，加起來又多了 21：

| 函式 | CC 前 → 後 |
|---|---|
| `intake_tool/io_shell.py::scan_repository` | 34 → 36 |
| `intake_tool/python_ast.py::find_importers` | 15 → 25 |
| `intake_tool/python_ast.py::_extract_imports_with_context._walk` | 15 → 24 |

沒有任何測試失敗，所以沒有東西提醒這件事。能擋住它的是每個單元的複雜度上限。

**5. 結構圖和準則撐起了結果的一大部分。** B、C、D 都只靠結構圖就做出能用的掃描器；加上準則後，D 的索引在三個 repo 上都是最小的。它們缺的主要在邊界情況：跨來源的 env 衝突，正是冷啟動稽核和盲測要抓的東西。這「一大部分」換成數字是多少，這次跑不出來。

## 限制

- 每組只跑一次（n = 1）。
- **A 在三個評分 repo 上做過校準。** `WEB_BROWSER_PORT` 是 A 在 SWE-agent 上校準時找到的，env 規則也是那時調的；B、C、D 在評分前從沒見過這些 repo。真實 repo 那張表是在已知案例上做檢查，不是盲測。
- 四組都用 Gemini，模型相同；不同的是流程和輸入。
- B、C、D 是以子代理執行的，提示詞和程式碼沒有保留，所以無法從這個資料夾重跑；它們的輸入寫在「四組」那一節。
- 沒有共用測試套件：測試數量是各組自己的，量的是各組測了多少，不是寫得多正確。A 的 908 個測試裡有很多重複的防禦性檢查；邊際效益在哪裡遞減，沒有量過。
- 每個 repo 的衝突只有一個已知答案，沒有量精確度。
- 發現 3 裡 A 的那次執行，這裡沒有記錄。
- B、C、D 沒有 CC 上限，所以程式碼大小的差距有一部分是設計使然。A 大約是它們的 1.6–2 倍，因為上限把邏輯拆成了 257 個小函式。拆這麼細在幾個月的維護裡是否比較好改，目前不知道。
- A 校準時有人在迴圈裡；B、C、D 沒有。

## 重跑

```bash
python3 benchmarks/zhiyimap-phase1/measure_compare.py \
    --impl "Zhiyimap:/path/to/zhiyimap" --impl "Plain:/path/to/plain" \
    --repo "SWE-agent:/path/to/SWE-agent" --repo "browser-use:/path/to/browser-use" \
    --repo "Celery:/path/to/celery"
```

每個 `--impl` 目錄都要有一個 `intake.py`，接受 `scan <repo> --out <file>`。
