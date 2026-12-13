# Zhiyi 四關鍵點產線規格（`KP1 -> KP4`）

> [English](pipeline-spec.md) | **繁體中文**

Zhiyi **只在角色交接處守 4 個確定性的關鍵點**，關鍵點之間完全自由。

誰讀：做單元的 agent 開工前讀；要改 Zhiyi 本身的人，加任何東西以前讀。
2026 年 11～12 月的中文原始工作筆記保留在 [`judge1.0/做一支py.md`](../judge1.0/做一支py.md)。

檔名：每個檔案都有英文和中文名，兩種都收（`structure_map.md` / `結構圖.md`、
`acceptance.json` / `產品驗收.json`、`spec.md` / `原話.md`、`design.md` / `設計.md`、
`mode.txt` / `模式.txt`）。本頁用中文名。各角色用哪個模型，在 `zhiyi.toml`
逐槽設定，見 [`models.zh-TW.md`](models.zh-TW.md)。

## 法

> 法：函式的數量定了，不能拆、不能加。一個函式卡住或超過簡單分數標準，是資料表示法不夠基本——回去重新定義它的拿到、交出、資料表示法，不拆函式。

`check-design` 用函式清單鎖執行這條法：單元的函式清單一旦記下，改名、增加、刪除都會被擋，並印出這條法。

## 複雜度與可讀性標準

Zhiyi 在程式裡（`zhiyi/metrics/complexity.py`）對五種單元語言逐函式強制簡單度上限：

| 語言 | 建置閘門：最大循環路徑數 | 最大巢狀深度 | 每函式最多非空行數 | 量測方式 |
|---|---:|---:|---:|---|
| **Python** | `6` | `3` | `25` | Python AST（`ast_cyclomatic_complexity`，與 `radon` / `ruff C901` 一致） |
| **Rust** | `10` | `3` | `40` | `measure_rust`（有 `rustfmt` 時先格式化） |
| **C** | `10` | `3` | `40` | `measure_c` |
| **Go** | `10` | `3` | `40` | `measure_go` |
| **TypeScript** | `10` | `3` | `40` | `measure_ts` |

*（建置前選用的 `compare-save` 草稿，Rust、C、Go、TypeScript 用稍緊的上限 `8 / 3 / 35`，讓盲寫的 Builder 有餘裕留在最後 `10 / 3 / 40` 的閘門內。）*

## 四個關鍵點

### KP1 — 人 ↔ Maintainer（`zhiyi check-prep <單元資料夾>`）

- **先找一筆實際案例。** 拆單元前，Maintainer 用一筆能分出不同理解的實際工作，在 `結構圖.md` 第 3 段寫清楚：收到什麼、誰拿到什麼結果、接著能直接做什麼。若下一手還得重做原本的判斷，先修正交付結果。若原話仍容許會改變產品結果的兩種解讀，把兩種結果交給人選定再往下做。
- **修既有流程時：** 重放以前交錯的那一筆，從當時的輸入走到下一手，對照已知的產品答案。舊錯法仍能通過這個例子，就換能分出差異的例子；實際交付結果仍錯，停在 Maintainer 這裡。
- 沿用同一筆案例走過單元接縫。需要外部程式時，由實際呼叫它的單元在整合驗收中用真實程式驗證。
- Maintainer 寫標準 `結構圖.md`（切開 Core 與 Add-on；每個單元夠簡單、目標單純；單元依賴無循環），並在單元資料夾放 `原話.md`（目標、編號需求、範圍與邊界）、`模式.txt`、`外面/`。
- **`產品驗收.json`** 放在結構圖旁，同一張圖的單元共用。例如：
  `{"案例":"M18／店家出貨單","方式":"實跑","預期":{"品名":"雞腿"},"交付":{"品名":"妳送"}}`。
  預期取自產品答案，交付取自下一手真的收到的結果。逐一比對預期欄位，缺欄也算差異。舊程式即使結束碼為 0，也要讀它的實際結果。
  - 尚無實作：用 `"方式":"紙上"` 記錄下游試走結果，通過只代表可以開始設計。
  - 有歧義：`{"案例":"…","待決結果":["第一種結果","第二種結果"]}`（`pending_decision`）。
  - 產品、需求或設計改動時，先重放並更新報告。檔案一次替換寫入；執行失敗要留下錯誤或缺欄結果。
- **閘門：** 交付和預期不同、漏交或沒有報告，退回 Maintainer；有待決結果，交給人；案例符合且施工準備齊備，Architect 才開工。

### KP2 — Architect → Code Builder（`zhiyi architect`、`zhiyi check-design`、`zhiyi audit`）

- **Maintainer 不可自己手寫 `設計.md` 或 `cases_*.json`。** 一律交給 Architect 槽（`zhiyi architect <單元資料夾>`），並記錄 Architect 階段的耗時與費用。
- 關鍵點之間 Architect 完全自由：共用型別（`import.txt` / `型別.rs` / `型別.h`）、標準 `設計.md`、`cases_<fn>.json`。只有對複雜函式結構沒把握時，才用 `zhiyi compare-save` 比兩份草稿。小修既有單元用 `--only fn1,fn2`，不覆寫已穩定的函式。
- **System 幫手：** `zhiyi scaffold-prompts <單元資料夾>` 從 `設計.md` 補齊標準 `prompt_<fn>.txt`，不覆寫沒變的函式。
- **KP2a（`check-design`）硬閘門：** 只守這個角色該交的東西：法（函式清單鎖）、需求覆蓋、不得引用不存在的私有 helper、`compare` 紀錄不超線、`cases_*.json` 契約、空殼預檢。不對說明文字做格式攔截。
- **KP2b（`audit`）語意審查：** 零對話歷史、只讀，對照 `結構圖.md` + `原話.md` + `設計.md`，抓規格漂移、冗餘、邏輯漏洞與反例缺口，輸出 `VERDICT: PASS` 或 `VERDICT: FLAG`，並寫出 `審查報告.md`。

### KP3 — 盲寫 Code Builder（`zhiyi build-unit <單元資料夾>`）

- 依 `prompt_<fn>.txt` **一次寫一個函式**，而且只寫有變動、沒過或超線的函式。
- **看不到 `cases_*.json`**、**零工具迴圈**。每個函式都考它的題目和簡單分數上限。
- **失敗即停，禁止自動重試迴圈。** 第一次失敗或超線就停下來，看診斷找原因：是 Maintainer 沒切夠簡單，還是 Architect 設計漏擋。絕不用外層腳本硬磨重試。

### KP4 — 報告、組裝與 Product Guard（`zhiyi py`、`zhiyi build`、`product_guard`）

- `zhiyi py <單元資料夾>` 逐函式列出 `[compare 對照] 預估 → 實作｜差值 Δ` 與落差警告，回饋給人和 Maintainer 改進 `compare` 與標準 prompt。
- 全過且在線內，`zhiyi build` 組裝成產品模組，一起驗過所有單元測試，並寫出 `.build_manifest.json` 雜湊。
- **結案時，Maintainer 一起回報這 4 樣：**
  1. `zhiyi py` 報告與簡單分數；
  2. 實際建置、接線的程式碼位置；
  3. 實測方式與結果；
  4. 模型花費（USD，含 Architect 與 Code Builder）與總耗時（`zhiyi cost`）。
- `product_guard` Git hook 在每次提交時執行 `[guard]` 各層（`strict` / `guarded_limit` / `shell` / `sandbox`），見下節。

## Product Guard：直接改動產品

在產品 Git repo 裡，一筆被接受的提交算一次，存檔和失敗的提交都不算。有 flag ＝ 未經結構驗證，沒有 flag ＝ 已驗完。Guard 只在兩個時間點出聲：

- 第一次掛上 flag：`[FLAG] … 未經結構驗證（not verified）`；
- 第 1～3 次修改安靜計次；
- 第 4 次（超過 `guarded_limit`，預設 3）：`[BLOCK] this is now over adding up layers`。Maintainer 停下來，和人討論重新設計，再走標準產線重寫。

Core 檔案在 `zhiyi.toml` 的 `[guard].strict` 登記，或用 `git config --local --add productGuard.core <路徑或 glob>`。改動 Core 檔案第一次就需要驗證。來源、檔案、計數與驗證結果存在該 repo 的 Git common directory。

- `zhiyi product-status <產品 repo>` 顯示目前提交的判定、所有未驗證的 add-on 和修改次數，以及工作目錄。在產品 repo 內執行 `python -m zhiyi.guard.guard status --staged`，可看這次驗證涵蓋哪些暫存檔案。
- 追蹤依檔案沿革。改名、和原檔一起拆出的檔案會續計；若在另一筆提交用全新檔案延伸同一功能，commit 最後加 trailer `Product-Addon: <原路徑>`。同一檔案內的功能共用次數。

### 放行有 flag 的改動（`zhiyi product-review <產品 repo> <單元資料夾>`）

1. 重新檢查這項工作歸哪個單元，按需要調整設計，跑實際產品案例。
2. 把改動加進暫存區，在同一份 `產品驗收.json` 加上：
   `"結構驗證":{"單元":"<單元資料夾名>","變更檔案":["<依字排序的實際路徑>"],"歸屬理由":"<為何由這個單元負責>"}`。
   若該 add-on 已達上限，須先和人討論重新設計，並多填 `"kai討論決議":"…"`。
   英文欄位名也可以用（`structure_review` / `unit` / `changed_files` / `reason` / `owner_decision`，`real_model_run`，`blind_test`）。
3. 執行 `zhiyi product-review`，它會檢查：
   - **防夾帶手寫碼：** 暫存區內所有列在 `結構圖.md` 的單元 `.py`，必須和 `zhiyi build` 產物及 `.build_manifest.json` 雜湊完全一致，並通過可建置檢查。不在結構圖裡的新正式 `.py` 模組一律擋下（測試和回放腳本除外），除非走完 Zhiyi，或登記成薄 I/O 外殼（`[guard].shell` 或 `productGuard.shell`）。
   - **薄外殼上限：** 外殼 `.py` 不得匯入 `fcntl` 直接鎖檔；內嵌字串每段最多 120 行、每個函式最多 120 行、總共最多 500 行（`productGuard.shellMaxStringLines`、`shellMaxFnLines`、`shellMaxLines` 可調）。超線就把靜態內容拆出去，或抽成單元。
   - **實跑驗收：** 含本機模型 Core 的產品（或設 `productGuard.requireRealModel=true`），必須填 `"真模型實跑":{"模型":"…","非模擬":true,"結果":"…"}`，不能只用 Mock 結案。互動／對話型產品（或設 `productGuard.requireBlindTest=true`），必須填 `"盲測":{"案例數":>=1,"場景":[…],"退路驗證":"…"}`，證明不知道規則的使用者不會鬼打牆。
   - **Core 純度：** 登記為 Core 的檔案，會掃描是否硬寫聯絡電話、行業背景提示（如「這是一家賣…」）和 `productGuard.coreForbid` 指定的詞。
4. 驗收、範圍與暫存版本都通過後才 commit。更動已驗證的暫存內容，本次放行就失效。
