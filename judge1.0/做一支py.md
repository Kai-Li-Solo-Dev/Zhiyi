# judge1.0：做一支 py（只守關鍵點、中間完全自由）

> **歷史原稿。** 現行規格是 [`docs/pipeline-spec.zh-TW.md`](../docs/pipeline-spec.zh-TW.md)（[English](../docs/pipeline-spec.md)）。這是 2026 年 11～12 月的原始工作版本，裡面的指令名（`harness`）、路徑（`tools/judge1/…`）和模型預設已經過時，留著記錄 Zhiyi 最初的想法。「法：」那一行仍是 `zhiyi/pipeline/function_list.py` 裡 `LAW` 的對照，改的話兩邊要一起改。

誰讀：做單元的 agent 開工時讀；維護 harness 的人要加任何東西以前讀。（kai 11/23 定基底；12/03–12/04 定 4 道角色關鍵點、砍除關鍵點外控制）

## 角色與 4 個關鍵點（兩頭卡住標準，中間 100% 自由）

1. **kai ↔ Maintainer（關鍵點 1：需求與結構圖定案 → `harness check-prep <資料夾>`）**
   - 拆單元前，Maintainer 用一筆能分出不同理解的實際工作，在結構圖第 3 段寫清楚：收到什麼、誰拿到什麼結果、接著能直接做什麼。若下一手還得重做原本的判斷，先修正交付結果。若原話仍容許會改變產品結果的兩種解讀，把兩種結果交給 kai 選定再往下做。
   - 修既有流程時，優先重放以前交錯的那一筆：從當時的輸入和交付物走到下一手，對照原有的產品答案。舊錯法仍能通過這個例子，就換能分出差異的例子；實際交付結果仍錯，停在 Maintainer 這裡。
   - 沿用同一筆實例走過單元接縫。需要外部程式時，由實際呼叫它的單元在整合驗收中用真實程式驗證。
   - Maintainer 照 `structure-map` 完成標準 `結構圖.md`（切開 Core 與 Add-on，把每個單元切到夠簡單、目標單純），並在單元資料夾放標準 `原話.md`、`模式.txt`、`外面/`。
   - 產品驗收把這次案例寫到結構圖旁的 `產品驗收.json`，同一張圖的單元共用。例如 `{"案例":"M18／店家出貨單","方式":"實跑","預期":{"品名":"雞腿"},"交付":{"品名":"妳送"}}`。預期取自產品答案，交付取自下一手真的收到的結果。可把產品特有的允差、順序或既有驗收結論換成可比較的值；舊程式即使結束碼為 0 也要讀它的實際結果。共用工具逐一比對預期欄位，缺欄也算差異。
   - 尚無實作用 `"方式":"紙上"` 記錄下游試走結果，通過只代表可以開始設計。有歧義時寫 `{"案例":"案例名稱","待決結果":["第一種使用者結果","第二種使用者結果"]}`。產品、需求或設計改動時先重放並更新報告；更新檔案宜一次替換，執行失敗要留下錯誤或缺欄結果。
   - **檢查點**：`harness check-prep <資料夾>` 同時讀取這份報告和施工準備。交付不同、漏交或沒報告，退回 Maintainer；待決結果交 kai；案例符合且施工準備齊備才交 Architect。

2. **Architect ＋ System 幫手（關鍵點 2：介面契約與可預檢的測試題 → `harness check-design <資料夾>`）**
   - **預設模型**：`DeepSeek Direct`（`tools/judge1/寫_architect_direct.py`，零工具迴圈、`JUDGE1_ARCH_BACKEND=deepseek`）。**Maintainer 不可跳過此步自己手寫 `設計.md` 與 `cases_*.json`**，一律由 Maintainer 交給 Architect 產出並記錄 Architect 階段耗時與費用。
   - Architect 在中間完全自由發揮：寫共用型別（`import.txt` / `型別.rs` / `型別.h`）、標準 `設計.md`、寫 `cases_<fn>.json`；僅在對複雜函式結構沒把握時**選用** `harness compare-save` 比較草稿（小修或簡單函式不必強迫寫雙草稿）。小修既有單元時用 `--only fn1,fn2` 只動受影響的函式，不覆寫其他已穩定函式。
   - **System 幫手**：`harness scaffold-prompts <資料夾>` 自動從 `設計.md` 補齊標準 `prompt_<fn>.txt`（不盲目覆寫未變動函式）。
   - **檢查點（雙層閘門）**：
     - **KP2a 硬閘門**：`harness check-design <資料夾>` 只守這個角色該交的實質東西——法、需求覆蓋、禁止引用不存在的私有 helper、若有 `compare` 紀錄不超線、以及三語言空殼 `precheck`；不對中文說明字眼做過度格式攔截。
     - **KP2b 語意審查**：`harness audit <資料夾>`（本機 Gemma 4 12B CPT 隨叫隨開 3060）只讀對照 `結構圖.md`／`原話.md`／`設計.md` 抓規格漂移、冗餘、邏輯漏洞與反例缺口，輸出 `VERDICT: PASS|FLAG` 並落盤 `審查報告.md`。

3. **Code Builder（關鍵點 3：最終檢查點 → `harness build-unit <資料夾>`）**
   - **預設模型**：本機 `Gemma 4 E4B IT (壬 LoRA)`（`tools/judge1/送.sh` 預設 `JUDGE1_MODEL=gemma4`＋`寫_code_direct.py` 單次 Direct 直出，單卡 RTX 2060 `:8019`，不搶 3060；2060 忙線自動退回 `DeepSeek Direct` 備援）。
   - Code Builder 只針對真正變動、未過或超線的函式施工（`needs-rebuild` 不再因註解文字提及上游函式名而連鎖重寫未改函式），考 `cases_<fn>.json` 與簡單分數上限。
   - **鐵律（失敗即停，禁自動重試迴圈）**：一旦在 Code Builder 失敗或超線，**立刻停下來（Stop）**，看診斷路由回頭抓是 Maintainer 沒切簡單、還是 Architect 設計漏擋，絕不用外層腳本硬磨重試。

4. **System → Product & 回饋（關鍵點 4：事後 `compare` 落差對照與組裝 → `harness py` / `harness build`）**
   - `harness py <資料夾>` 自動列出每個函式 **`[compare 對照] 預估 → 實作｜差值 Δ`** 與落差警告，回饋給 **kai 與 Maintainer** 改進 `compare` 與標準 Prompt。
   - 全過且在線內，跑 `harness build` 組裝成產品模組。
   - **結案交付必附 4 樣（kai 2026-12-06 定）**：Maintainer 向 kai 回報時必須一併呈現：① `harness py` 報告與簡單分數、② 實際建置／接線的程式碼位置、③ 實測方式與結果、④ DeepSeek 花費（USD，含 Architect 與 Code Builder）與總耗時。

## 規矩
法：函式的數量定了，不能拆、不能加。一個函式卡住或超過簡單分數標準，是資料表示法不夠基本——回去重新定義它的拿到、交出、資料表示法，不拆函式。

## 產品直接改動的紀錄

在 `~/products/` 的 Git 產品，一筆被接受的提交算一次，存檔與失敗的提交都不計。有 flag ＝ 未經結構驗證，沒 flag ＝ 正常（已驗完）。系統只在兩個時間點印出簡短一句提示：首次掛上 flag 時印 `[FLAG] ... 未經結構驗證（not verified）`；中間第 1～3 次修改在背景安靜計次不吵人；第 4 次（超過 3 次）直接轉為 `[BLOCK] this is now over adding up layers`，要求 Maintainer 停下來與 kai 討論重設計並依標準流程重寫。可用 `git config --local --add productGuard.core <路徑或 glob>` 登記核心；變更登記的核心在第一次就需驗證。來源、檔案、計數與結構驗證結果保存在該 repo 的 Git common directory。

- `harness product-status <產品 repo>` 看目前提交的判定、整個產品目前所有未經結構驗證的外層 add-on 清單（含修改次數）與工作目錄。`python3 ~/harness/tools/product_guard/guard.py status --staged` 在產品 repo 內看這次驗證涵蓋哪些暫存檔案。
- 追蹤以檔案沿革歸屬。改名及與原檔一起拆出的檔案續計；若在另一筆提交用全新檔案延伸同一功能，commit 最後加 trailer `Product-Addon: 原路徑` 指回原紀錄。同一檔案內的功能共用次數。
- 要放行，Maintainer 先重新檢查歸屬、按需要調整設計、跑實際產品案例。將變更加進 Git 暫存區，在同一份產品驗收報告加 `"結構驗證":{"單元":"單元資料夾名","變更檔案":["依字排序的實際路徑"],"歸屬理由":"這項工作為何由此單元負責"}`（若該 add-on 已達 3 次上限觸發 block，須先與 kai 討論重設計並多填 `"kai討論決議":"..."`）。執行 `harness product-review <產品 repo> <單元資料夾>`。**防夾帶手寫碼**：`product-review` 會核對暫存區內所有列在 `結構圖.md` 的單元 `.py` 檔，必須與 `py工作/` 中 `harness build` 產物及 `.build_manifest.json` 雜湊完全一致且通過 `check_ready_to_build`；未列在結構圖的新增正式 `.py` 模組（測試／回放腳本除外）一律擋下，除非先納入結構圖走完 harness 或以 `git config --local --add productGuard.shell <路徑>` 登記為薄 I/O 外殼。**薄外殼邊界**：非單元的薄 I/O 外殼 `.py` 亦須通過靜態檢查（禁 `fcntl`/`flock` 直接鎖檔、內嵌字串 ≤ 120 行、單函式 ≤ 120 行、總行數 ≤ 500 行，可用 `productGuard.shellMax*` 調整），超線即擋下並要求拆出靜態檔或抽成 `judge1.0` 單元。**實跑驗收門檻**：含本機模型 Core 的產品（或設 `productGuard.requireRealModel=true`），實跑驗收必在 `產品驗收.json` 填 `"真模型實跑":{"模型":"...","非模擬":true,"結果":"..."}`（禁只用 Mock 結案）；互動／對話型產品（或設 `productGuard.requireBlindTest=true`），必填 `"盲測":{"案例數":>=1,"場景":[...],"退路驗證":"..."}`（驗證不知道規則的使用者不會鬼打牆）。**Core 純度**：凡登記於 `productGuard.core` 的檔案，一律自動掃描禁止硬寫聯絡電話、行業背景提示（如「這是一家賣…」）與 `productGuard.coreForbid` 指定詞彙。驗收、範圍與暫存版本通過後再 commit；更動已驗證的暫存內容會使本次放行失效。
