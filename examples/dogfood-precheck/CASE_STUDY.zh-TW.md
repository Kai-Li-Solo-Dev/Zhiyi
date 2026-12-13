# 案例紀錄：用 Zhiyi 重建 `precheck_all`（自己吃自己的狗糧，issue #30 / #16）

> [English](CASE_STUDY.md) | **繁體中文**

> 在執行過程中隨時更新（2026-12-10，15:49–20:10）。時間為台灣時間（UTC+8），取自 session 紀錄（Kai 的訊息）和 Maintainer 指令印出的開始時間。Kai 的話照他打字或語音輸入的原樣引用（中英夾雜，保留語音錯字），已取得他同意。

## 這次的角色
- **Kai**：人類負責人；決定結構圖；按停止。
- **Maintainer**：Claude Code（這個 session）。操作 `zhiyi` CLI，寫文件和測試，從不寫產品程式碼。
- **Architect / Builder**：透過 `claude-kai2 -p --tools "" --setting-sources project` 呼叫的 Claude（Kai 的訂閱；`--setting-sources project` 把 Kai 個人的 CLAUDE.md 和 hooks 擋在外面）。
- **Auditor**：本機 Gemma 4 12B 加 CPT LoRA（不是 Claude，避免同一家族的模型審自己）。
- **Antigravity**：另一個同時在做別的產品的 Maintainer；修了這次找到的三個 harness 問題（PR #52、#53、#57）。

## 摘要
- **結果：** `precheck_all` 的循環複雜度從 59 降到 4（Zhiyi PR #58）。它的規則變成 5 個由 Zhiyi 產線建出來的單元（共 40 個函式，每個函式 ≤ 6 條路徑）：一個不含語言知識的核心、新的 Go 和 C 考試程式、一個給 `tsc` 的 TypeScript 型別檢查檔，以及一個 Python 參數檢查。舊 precheck 擋的東西全部照擋；刻意改變的地方都列出並附理由。
- **在呼叫任何模型之前，Kai 改了 Maintainer 的方向十次。** 每次停下都把工作往上游推：從「拆一個函式」推到「harness 沒有地方放語言知識」，從「證明重建和舊行為一樣」推到「在結構圖裡定義新行為，並用產線證明」。
- **這次找到 8 個 harness 問題**，都各自用小 PR 修掉或記下（見下表）。多數是同一個模式：規則寫在一個地方，實際執行它的部分卻讀別的東西。
- **語言細節靠看實際使用決定，不靠推理：** 1178 個真實 C 案例和 161 個真實 TypeScript 案例（用真的 `tsc`），決定了 C 的案例形狀和 TypeScript 的 throw 案例規則。

## 時間軸

| 時間 | Maintainer 做了什麼 | Kai 看到的訊號 | Kai 的話 | 決定 | 改動的文件 |
|---|---|---|---|---|---|
| 15:49 | 接到任務。第 0 步：跑測試（190 通過），替舊 `precheck_all` 寫行為鎖定測試（46 個單元資料夾、6 個埋的錯全抓到），開 PR #47。 | — | — | — | `tests/test_precheck_characterization.py`（PR #47） |
| 15:50–16:02 | 研究 pre-commit 和 h11，選了單一單元的設計，**一口氣**寫完 `structure_map.md`、`spec.md`（21 個函式）和 golden 案例檔。 | Maintainer 沒討論就往前衝。 | "So on skill structure map, u use discusss with me / U should discuss with me before moving on" | 結構圖每一步都先討論再往下。 | 三份都標成草稿 |
| 16:04 | 停下；列出待解問題。 | 結構圖只是把函式拆開，沒人問它代表什麼。 | "What do this py function stands to what? Why did it expand? How can we restructure it? Or where can we move complexity upstream? Is moving up stream solving our problem?" | 看整個 harness 和歷史。 | —（研究） |
| 16:11 | 發現：precheck 在 `exam.py` 旁邊自己留了一份「案例 → 程式」；語言分支散在約 10 個檔案；git 歷史顯示每加一種語言就原地往後接。提議每種語言一張**卡片**（樣板資料）。 | — | "it's just booming problem over there … what kind of more basic … programming common sense we can apply" | 需要更基本的想法，而不是一個新的生長點。 | — |
| 16:13–16:19 | 卡片 + 「走跟考試同一條路檢查」。 | 怎麼知道每張卡片是對的？ | "each language is different. So how do we make sure we we make it correctly?" / "you have to look back into the upper level" | 每種語言用同一組驗證案例；往上游看（考試也是）。 | `research/…language-knowledge.md` |
| 16:19 | 問案例檔要不要改成跟語言無關。 | — | "case Johnson 是用来考试用的，那这也代表说平常的维护应该都是靠维护者在做。" | 案例格式是另一個問題，不在這一輪。 | — |
| 16:24 | 列出卡片欄位，以及已經冒出來的三個例外（C 的 `準備/看`、Python 簽名、TS/Go 沒有型別檢查）。 | 卡片會一直長選項。 | "what if expand into 10 languages? It will be a mess" | 放棄卡片；harness 不認識任何語言；每種語言一個 runner，躲在窄契約後面（Exercism runner 的做法）。 | — |
| 16:27–16:32 | 列出介面。 | 分數呢？ | "it must provide what we need in score comparison?" / "we allow user to modify it into their own?" / "don't want to tell them factory is absolutely right? Cuz we are not, so allow reset is good" | 分數只在同一種語言內比較；上限移到 `zhiyi.toml`，可自由修改，可回復出廠值。 | — |
| 16:34 | 提議「每個事實問它的權威」（編譯器、Architect、lizard、使用者）。 | 結構圖是對整個 harness 做的嗎？ | "So u run it in full harness structure map, or only part we change?" | 對整個 harness 重做結構圖。 | — |
| 16:38–16:41 | 讀完 Exercism 整條鏈，**一層一層**介紹。 | 方法錯了：在導覽一個產品。 | "The correct way to use structure map is see what we need, see what structure in concept can give us reference, why is it reference? … Is it using fundamental programming basic concepts to make it simpler?" | 需要 → 參考的概念與為什麼 → 比較 → 目標 → 基本原則。 | 結構圖第 1 段重寫 |
| 16:44 | 依需要整理現況：語言事實重複、閘門規則重複、閘門結果沒有記錄（檔案存在 board 就顯示綠燈；KP2a 失敗被歸到「ENV」）。 | 範圍。 | "Only language, let's do it one by one" | 這一輪只做語言；另外兩個發現之後再做。 | 結構圖：Rounds |
| 16:49 | 目標：precheck 對一個會用 `ZHIYI_STUB` 停下的空殼跑考試 runner；規則「每個案例都必須跑到函式本體」；Go 和 C 的 runner 還不能逐案回報。建議保留舊 golden、之後再更新。 | 鎖定舊行為是錯的證明方式。 | "It is good enough, if fail in new situations, at least it is now acceptable" / "Do them as well" / "No, it is the reason why we need to use zhiyi to do it" / "That is part u use before proper way, so that is not my end, not zhiyi produce" | 加入 Go/C runner 單元；新行為由結構圖 + spec 定義，用產線證明；刪掉產線之前寫的 spec 和 golden 檔。 | `structure_map.md` §3、§4；檔案刪除 |
| 16:52 | 問 PR #47 怎麼處理。 | — | "Close, just leave the record in ur dating in example" | 關掉 PR #47；這份文件就是紀錄。 | PR #47 關閉 |
| 16:54–16:58 | 依講好的結構圖寫三個單元的 `spec.md`；第一次 `check-prep` 失敗，因為還沒建任何東西，`acceptance.json` 就寫了 `real_run`。 | KP1 抓到 Maintainer 的錯。 | — | 驗收先用 `dry_run`（紙上走＝結構圖的接縫試走），建好之後再改成 `real_run`。 | `acceptance.json`；3 個單元都通過 `check-prep` |
| 16:59–17:02 | 列出新舊檢查對照；提議接受兩個少掉的檢查（TS 參數太多、Python 非 JSON 參數型別），當成看得見的缺口。 | 新 precheck 不能比舊的少抓。 | "Well, no, gotta fix all, that is basic line, so 2, and that is mostly grammar problems?" / "Both approve" | 底線：至少抓到舊的抓得到的全部。簽名文法由各語言自己的工具在 runner 裡讀：TypeScript 用 tsc（真考試也用；tsc 變成必要），Python 參數型別用 `ast`。 | 結構圖 §3、§4：單元 4 `ts_typecheck_program`、單元 5 `python_param_types`；驗收 5 個單元 |
| 17:05–17:07 | Kai 選模型（Architect/Builder 用 `claude-kai2`，Auditor 用本機 Gemma 12B）。寫單元 4–5 的 spec。設定時發現：`build-unit` → `send.sh` 一定會設 `JUDGE1_DIRECT_BACKEND`，而 `builder_direct` 只有在它是空的時候才讀 `[models.builder]`：command 模式的 Builder 永遠用不到（把變數設空／設值各跑一次同樣的查找確認）。 | 要修就得改 `zhiyi/`，這是停止規則。 | — | 停下來回報 Kai。 | — |
| 17:07–17:12 | Kai 選擇先修。加了一個透過 `send.sh` 跑 `build-unit` 的測試；它如預期失敗，而且本機 DeepSeek gate 的紀錄顯示這個測試真的呼叫了 DeepSeek。修好 `send.sh` / `builder_direct`，測試轉綠且沒有呼叫 gate。 | — | "1" | 獨立 PR，只修 harness。 | Zhiyi PR #49 |
| 17:13–17:15 | PR #49 合併。寫 `zhiyi.toml`（Architect/Builder 用 `claude-kai2 -p --tools ""`，Auditor 用本機 Gemma 12B，資料夾 `~/history/harness`）；5 個單元都通過 `check-prep`，`zhiyi doctor` 通過。在空資料夾問一個裸的 `claude-kai2 -p` 它收到什麼指示：它帶著 Kai 個人的 CLAUDE.md（「用繁體中文回覆」）和 SessionStart 的 HARNESS hook。加上 `--setting-sources project` 兩者都消失（`--bare` 不能用：它會強制改成 API key 計費）。 | Architect/Builder 原本會在 Kai 的個人規則下工作，既不盲也不中立。 | — | 兩個 command 槽都加上 `--setting-sources project`。 | `~/.config/zhiyi/zhiyi.toml` |
| 17:15–17:19 | 第一個單元 `python_param_types`：Architect（claude-kai2，69 秒，2 個函式，40 個案例，KP2a 通過）→ 審查（Gemma 12B，115 秒，PASS）→ build-unit：兩個函式所有案例都過，但超過 Python 上限（路徑 8 和 7 > 6）。Builder 完全照設計寫；是設計指定了 `and`/`or` 串。 | KP3 閘門，第一次失敗 → 退回 Architect。 | — | 只帶閘門事實跑 `architect --only`。 | — |
| 17:20–17:24 | `architect --only` 3 分鐘後失敗：「模型輸出沒有 `===FILE:` 區塊」；設計沒變。查 usage.jsonl：`annotation_blocked` 是**本機 Gemma E4B** 寫的，不是 claude-kai2。原因：`init-unit` 在 mode.txt 寫 `writer:`，`kp_prep` 讀 `writer:`，但 `send.sh` 只讀 `builder:` / `誰寫:`，所以 writer 被忽略，混合模式選了本機預設；第二個函式會送到 Claude 槽，只是因為 2060 正忙（備援）。 | 默默用錯模型；要修得改 `zhiyi/`，停止規則。 | — | 停下來回報。 | — |
| 17:25–17:37 | Kai：修；問最小改法和新的 `writer: config` 哪個好。Maintainer 建議 `config`（名字說明跑的是什麼；槽沒設就停，不會默默換）。Kai："Sure, so even grok or cursor or others can use?"，可以：任何 stdin→stdout 且關掉工具的 CLI，或任何 OpenAI 相容的 url。修好並加測試；舊的 `send.sh` 過不了新測試。Maintainer 的指令串在注意到全套測試有 1 個失敗之前就 push 了：一個沒隔離使用者 `zhiyi.toml` 的測試呼叫了真的 claude-kai2（3 次小呼叫）；`main` 上同樣失敗，用空設定則全過。 | — | "1. Sure 2. What is better?" / "Sure, so even grok or cursor or others can use?" | `writer: config`；測試隔離的缺口寫在 PR 裡回報，沒在那裡修。 | Zhiyi PR #50 |
| 17:38–17:43 | PR #50 合併；所有單元設成 `writer: config`。第二次 `architect --only`（這一步的第 2 次嘗試）69 秒成功：用集合交集取代 `and`/`or` 串；案例和 prompt 在設計之後重新產生（沒有過期的案例）。審查 PASS（83 秒），build-unit：兩個函式都過，路徑 4 和 5（≤ 6），都是 claude-kai2 寫的；`zhiyi build` 組裝出 `python_param_types.py`。 | — | "Merge done" | 5 個單元完成 1 個。 | `units/python_param_types/` |
| 17:45–17:49 | Kai 問關鍵點之間是怎麼運作的，接著問："And ship back, did key point force upstream to use correct skill to help it focus in its job?" 查 `architect_direct.py`：Architect 的 prompt 包含整份 `skills/architect/SKILL.md`，裡面叫它寫兩版草稿、跑 `zhiyi compare-save` 驗證複雜度，但在 command 模式下 Architect 是在空資料夾、`--tools ""` 下執行，什麼都不能跑。KP3 的路由文字（「換資料表示法並重跑 compare-save」）是給 Maintainer 看的，而 Maintainer 不准寫草稿。KP2a 的 compare 上限只有在有 compare 紀錄時才有作用，而 direct 模式從不產生紀錄。所以答案是沒有：退回沒有讓 Architect 用上它的 skill；第二版設計的「4 條路徑」是 Architect 自己沒驗證的估計（剛好對）。真正有用的：prompt 裡鎖定的函式清單擋住了「拆成更多函式」。 | Skill 描述了一份 Architect 在這裡做不到的工作。 | （提問） | 帶著選項回報 Kai。 | — |
| 17:50–17:58 | Kai：其他 4 個單元照現狀跑；spec 寫明上限（路徑 ≤ 6）；記一個「做減法」的 issue（Zhiyi #51：不做 A/B 草稿，不把 compare-save 當閘門；之後的 PR 刪掉 Architect skill 裡它跑不了的工具步驟，並在退回時帶上量到的 CCN）。單元 2 `precheck_core`：Architect 164 秒，8 個函式，128 個案例，KP2a 通過；審查 PASS（208 秒）；build-unit：5 個函式通過，接著 `file_problems` 失敗，因為存下來的程式碼開頭還帶著 ```` ```python ```` 圍欄（原始回覆沒存，原因不明）。然後 harness 自己崩潰：`list_needs_rebuild` → `check_post_drift` 去量失敗那次的程式碼，丟出「草稿語法錯誤（第 1 行）」，蓋掉真正的失敗。重跑 build-unit 在送出之前就以同樣方式崩潰：單元卡死。 | 同一個閘門失敗兩次；要繼續得改 `zhiyi/` 或改執行紀錄，兩者都是停止規則。 | "先照現在方式把剩下 4 個單元跑完…這件事記成一個「做減法」的 issue…" | 停下來回報。 | Zhiyi issue #51 |
| 17:58–18:00 | Kai："It is fix, pr 52"。PR #52（已合併）做了 issue #51 的減法：Architect prompt 拿掉做不到的 CLI 步驟，KP3 退回時帶精確的 CCN 事實、不再提 compare-save。它沒碰 `check_post_drift`；對 `precheck_core` 重跑 build-unit 仍然在送出前崩潰。 | 修到的是另一個問題，不是卡住的那個。 | "It is fix, pr 52" | 把這個落差回報 Kai。 | Zhiyi PR #52 |
| 18:21–18:25 | Antigravity 修好卡住的建置（Zhiyi PR #53：`check_post_drift` 跳過失敗的執行、防語法錯誤、存下 Builder 原始回覆）。失敗的執行紀錄沒動；build-unit 自己重送 `file_problems`，通過了。`precheck_core` 建好：8 個函式，路徑 1–4，第一版設計就全在上限內（spec 現在寫明了上限）。 | — | "Done" | 5 個單元完成 2 個。 | `units/precheck_core/` |
| 18:25–18:30 | 單元 3 `go_case_program`：Architect 213 秒，11 個函式，101 個案例，KP2a 通過。審查（Gemma 12B，89 秒）：**FLAG [HUMAN_DECISION]**：`types.go` 裡的別名 import（`import m "math"`）套件名被算成 `mmath`，所以雖然程式用了 `m.` 還是被丟掉。查證：原本的 `exam._go_program` 也會丟掉它（它的名字是 `m "math`），而 Maintainer 的 spec 寫「去掉空白和 `\"`」，讓 Architect 把它變成 `mmath`。 | 審查 FLAG，停止規則。 | — | 停下來回報 Kai。 | — |
| 18:30–18:35 | Kai："So now is which problem? Our old check problem? Or spec problem?" 回答：是舊 bug（舊程式也會丟掉別名 import；舊案例從沒用過），現在才看到，是因為冷審查會讀 spec + 設計。它會進到設計，是因為 Maintainer 寫 Go 和 C 的 spec 時是把舊程式一行一行翻過來，而不是從需要出發（「依 Go 自己的命名規則，只留程式有用到的 import」）。 | Spec 抄了舊實作。 | "So that mean it is clear now? Need to use zhiyi properly?" | 是：產線做了它該做的（訊號、停下、人、往上游）；弱的是 Maintainer 的 spec。跑之前先從需要重寫 spec。 | — |
| 18:35–18:38 | 從需要重寫剩下三份 spec。Go：import 照 Go 的命名規則（別名、`_`、`.`、`//` 註解）。C：`看` 和 `預期` 對不起來的案例會編譯失敗（舊的 `zip` 默默只檢查較短的那串，已驗證）。TypeScript：拿掉抄來的 `export` 去除（tsc 讀得懂 `export`），async 函式用 `Awaited<ReturnType<…>>`，不期待有型別的 `null` 預期值。重建前刪掉 go_case_program 產生的設計／案例／prompt／審查；三個都通過 check-prep。 | — | "Sure" | 跑之前先給 Kai 看 spec。 | 三份 `spec.md` |
| 18:38–18:51 | Kai："what it need is already in common sense of using those languages"：語言規則是給 Architect／審查去套用的，不是給 Kai 核准的；Maintainer 只帶產品／範圍的決定來。`go_case_program` 從重寫的 spec 重建：Architect 264 秒（10 個函式，99 個案例），審查 PASS；build-unit：`split_types` 路徑 7 > 6 → 帶著 KP3 現在會印出的精確事實（PR #52）跑 `architect --only`，審查 PASS，重建：10 個函式路徑 1–6（舊的 `_go_program` 是 12）。真的 `go run`：別名和 `_` import 保留，沒用到的 `os` 被丟掉，一個 panic 的案例被回報，下一個案例照樣執行。 | KP3 閘門（第一次）。 | "…what it need is already in common sense of using those languages isn't it?" | 5 個單元完成 3 個。 | `units/go_case_program/` |
| 18:51–19:09 | Kai 插話（"How is it? If stuck, we should discuss"）；選擇先把所有單元做完再開紀錄 PR。`c_case_program` 審查 FLAG [HUMAN_DECISION]：單一字串的 `看` 配上串列的 `預期`。Maintainer 主張這是語言常識；Kai："look at those languages in real appliance situations"。歷史裡全部 1178 個真實 C 案例（7 個單元）：只有兩種形狀：沒有 `看`、一個 `預期` 字串（352），`看` 和 `預期` 是等長串列（826）。審查擔心的單一字串路徑從沒被用過。Spec 改成這兩種真實形狀；其他一律變成 `#error`；1178 個真實案例全部符合。 | 審查 FLAG；接著是一個只靠推理的回答。 | "Well, what i mean is to look at those languages in real appliance situations, so u will better understand what is good? What is bad?" / "Ok, so let's do that" | 語言細節看實際使用判斷，不靠推理。 | C `spec.md` |
| 19:09–19:23 | 重跑：Architect 對沒有輸入的函式寫了 `- 拿到：（無）`（前一次是空的）。真實設計裡出現 `無`、`沒有`、`無參數`、`（無）`；harness 只收完全一樣的字，Architect 的 prompt 也從沒講過這條規則。同一件事第二次 KP2a 失敗，停下。 | 同一個閘門兩次。 | "Fix now" / "Fixed" | 在 Zhiyi PR #57 修好（prompt 寫明規則，解析器接受這些變體）。 | Zhiyi PR #57 |
| 19:23–19:27 | `c_case_program`：#57 之後現有設計通過 check-design；審查 PASS；build-unit 14 個函式，路徑 1–5；用考試的參數跑真的 gcc：看值案例 `true 3, 1.5, 6`，空殼案例 `stopped: ZHIYI_STUB`，形狀不對的停在 `#error`。 | — | — | 5 個單元完成 4 個。 | `units/c_case_program/` |
| 19:26–19:28 | 跑 TypeScript 之前先看實際使用：8 個範例單元裡有 161 個案例，其中 52 個預期會 throw，故意傳不合法的輸入。用 spec 的規則對 8 個單元跑真的 tsc 5.9（`--strict`）：38 個錯誤來自 throw 案例（假警報），其他案例 0 個，另外 `examples/bill-split` 程式裡有 2 個真 bug（TS 型別裡用了 Python 的 `None`，因為 node 會去掉型別所以沒人發現）。Maintainer 一開始回報「30 / 8 / 2」：它自己的檢查腳本把錯誤歸到錯的行；在依此行動之前更正了。Spec：throw 案例不產生型別檢查行。 | — | — | — | TS `spec.md`；`research/ts_real_cases_tsc_check.py` |
| 19:28–19:42 | `ts_typecheck_program`：Architect 78 秒（6 個函式，66 個案例）；審查 FLAG [HUMAN_DECISION]：Maintainer 寫的「它的編號 `k` 直接跳過」有兩種讀法（設計的例子已經顯示是哪一種）。回報；Kai："Sure"；spec 寫明 `k` ＝ 該案例自己的位置，不重用；審查 PASS；build-unit 6 個函式，路徑 2–5。把建好的函式用真的 tsc 跑在 8 個真實 TS 單元上：7 個乾淨（52 個 throw 案例，沒有假警報），bill-split 只顯示它真的 `None` bug。 | 審查 FLAG（Maintainer 的用詞）。 | "Sure" | 5 個單元全部完成。 | TS `spec.md`；`units/ts_typecheck_program/` |
| 19:42–19:53 | 第 3 步，接線（手寫外殼，產生的模組原封不動複製）：`precheck_all` CC 59 → 4；考試的 Go/C 用產生的程式；TypeScript 在 node 之前先跑 `tsc --strict`；`doctor` 從同一張表檢查語言工具；CI 安裝 tsc。基準：46 個舊情境，舊的擋的全部照擋；10 個刻意的改變附理由列出（大多是舊 precheck 漏掉的真錯誤：Go/TS 參數數量、真考試載不進來的案例）。5 種語言共用的表：已知缺口（Python、C、Go 的預期型別錯誤）寫下來。Maintainer 的驗收寫「沒有語言分支」時，其實還剩一個 `if lang != "python"`，先移進表裡才宣稱。全套 305 通過（用空設定；之前因為 Maintainer 忘了那個已知的隔離缺口，又多發生一次真的 claude-kai2 呼叫）。 | — | "Sure" | — | Zhiyi PR #58 |
| 19:53–19:56 | PR #58 的 CI：macOS / Windows 通過；Linux 7 個失敗，全是應該通過的 Rust 案例：在考試沙盒裡 `rustc` 是 rustup 的 shim，需要 `~/.rustup`；沙盒會藏起家目錄，只綁定工具自己的根目錄（`~/.cargo`）。本機的 `rustc` 是系統套件，所以從沒出現過。意思是：對 rustup 使用者來說，真的 Rust 考試（KP3）本來就跑不了；舊 precheck 不用沙盒，所以沒人看到。走同一條路讓一個早就存在的 harness bug 現形。 | 需要改 `zhiyi/` 的沙盒，停止規則。 | — | 停下來回報。 | — |
| 19:56–20:06 | Kai 對沙盒修正說 "Sure"；先問沙盒是不是 GitHub 的：它是 Zhiyi 自己的 `agent_entry.box_args`，決定考試看得到哪些資料夾的那部分。修正：把 `RUSTUP_HOME` 以唯讀綁進去（PR #59），加一個在沙盒裡跑 `rustc --version` 的測試；在 CI 上它真的執行（沒被跳過）而且通過。合併；PR #58 更新 main 後：所有 CI 工作全綠，包括那 7 個 Rust 案例。 | — | "Sandbox on github? I mean zhiyi connect part of sanbox ?" / "Sure" / "Merge done" | — | Zhiyi PR #59 |
| 20:07–20:10 | Kai："So u update ur side on case study md?" PR #60 的副本和產品那邊的副本一致，但有 14 列的時間還是 Maintainer 估的（最多差 40 分鐘），和 17:24 犯的是同一個錯。全部依 session 紀錄和指令開始時間更正。 | 公開紀錄裡的時間是錯的。 | "So u update ur side on case study md?" | 時間只取自紀錄。 | `CASE_STUDY.md`（PR #60） |

## 這次找到的 harness 問題

| # | 問題 | 怎麼看到的 | 修正 |
|---|---|---|---|
| 1 | `build-unit` 忽略 `[models.builder]`（send.sh 一定會設 backend） | 一個走真實路徑的測試呼叫了 DeepSeek | PR #49 |
| 2 | `send.sh` 讀 `builder:` / `誰寫:`，但 `init-unit` 和 KP1 用的是 `writer:` | 一個單元被兩個不同模型寫（usage.jsonl） | PR #50（+ `writer: config`） |
| 3 | Architect skill 叫沒有工具的 Architect 跑 `compare-save`；KP3 退回也指向它 | 複雜度只在 KP3 被抓到，靠 Architect 自己的猜測修好 | issue #51 → PR #52（Antigravity） |
| 4 | `check_post_drift` 去量失敗那次的程式碼而崩潰；單元永遠無法重送 | build-unit 在送出前就卡住 | PR #53（Antigravity；也存下 Builder 原始回覆） |
| 5 | 「沒有輸入」的設計格式（`- 拿到：無`）從沒告訴 Architect；解析器只收完全一樣的字 | 真實設計裡有 `（無）`、空白、`無參數` | PR #57（Antigravity） |
| 6 | 考試沙盒藏起 `~/.rustup`；rustup 使用者的每個 Rust 考試都會失敗 | precheck 開始走和考試同一條路後，它的 Rust 案例在 CI 上失敗 | PR #59 |
| 7 | 測試會讀使用者真的 `zhiyi.toml`（真的 CLI 被呼叫） | 設了 command 槽時跑全套測試 | 在 PR #50 記下；未修 |
| 8 | `examples/bill-split` 在 TypeScript 型別裡用了 Python 的 `None` | 對真實範例跑真的 `tsc` | 在 PR #58 記下；未修 |

## 這次之後（2026-12-10 21:15 的狀態）

上面的時間軸和表是當時發生的紀錄，不再修改。之後的狀態：

- **問題 3：** 工作已在 PR #52 完成（KP3 不再提 `compare-save`，Architect skill 把 CLI 步驟標成只適用互動模式）。Issue #51 還開著，可以關了。
- **問題 7：** 仍未修。`tests/conftest.py`（PR #46）給每次測試一個自己的資料夾，但沒有給它自己的 `zhiyi.toml`，所以測試仍可能讀到使用者真的模型槽。
- **問題 8：** 仍未修。`examples/bill-split/units/split_core/split_core.ts`（和 `core/` 裡的副本）兩個 TypeScript 型別還是用 `| None`。
- **`main` 上的 `precheck_all`：** 以 ruff C901 計為 CC 4。整個 harness：還有 40 個函式超過 CC 10（見 [`docs/origin-story.zh-TW.md`](../../docs/origin-story.zh-TW.md)）；棘輪記在 issue #30。

## 這些停下的共通點
- Maintainer 一直想**做完**（寫完所有文件、證明等價），而不是**問**這個函式代表什麼。每一次停下，都來自 Kai 往上一層問「為什麼」。
- Maintainer 一開始提的每個「修法」，都是同一種生長的新位置（新函式，然後是卡片）。Kai 的檢驗永遠是同一個：到 10 種語言時還會簡單嗎？
- 最後那條規則（「每個案例都必須跑到空殼」）來自問每個事實的權威是誰，而不是來自舊程式。
- 在產線裡，停下都是因為 Maintainer 的輸入，不是模型：翻譯舊程式寫成的 spec 抄到了它的 bug（Go 別名、C 的 `zip`）；有兩種讀法的 spec 用詞被冷審查抓到兩次；靠推理主張的語言規則，被數真實案例取代。Kai 的規則：語言常識讓 Architect 和審查去套用；只把產品和範圍的決定帶給他。
- 走和真考試同一條路，讓舊 bug 現形（Go 參數數量、TypeScript 參數數量、考試載不進來的案例、rustup 沙盒）。這就是「只有一種跑案例的方式」的意義。
- Maintainer 自己的失誤也都在時間軸裡：時間一開始用猜的、指令串在讀到測試失敗前就 push、（兩次）時間軸的時間憑記憶填而不是看紀錄、檢查腳本把 tsc 錯誤歸到錯的行、在移除最後一個語言分支之前就宣稱驗收，以及因為已知的測試缺口產生真的模型呼叫。

## 模型與花費
產品資料夾的 `zhiyi cost`：

```
Role       | Calls |  Prompt Tok |  Output Tok |   Total Tok |  Elapsed |  Est. USD
architect  |     8 |         n/a |         n/a |         n/a |   905.1s | sub (n/a)
auditor    |    12 |     212,697 |      45,079 |     257,776 |  1426.6s | $  0.0000
builder    |    44 |         730 |         595 |       1,325 |   150.2s | $  0.0000
TOTAL      |    64 |     213,427 |      45,674 |     259,101 |  2481.9s | $  0.0000
```

- **$0 不代表免費。** 64 次呼叫裡有 51 次走 `claude-kai2`（Architect 和 43 次 Builder 呼叫），算在 Kai 的 Claude 訂閱裡；command 模式看不到那些 token。Builder 那一行唯一有 token 的，是誤送到本機 Gemma E4B 的那次（harness 問題 2）。
- Auditor 是 RTX 3060 上的本機 Gemma 4 12B：沒有 API 花費，12 次審查約 24 分鐘 GPU 時間。
- 沒算進去的：Maintainer session 本身（這段對話，Claude Code），以及測試造成的三次小型真實呼叫（harness 問題 1 透過本機 gate 的一次 DeepSeek 呼叫、問題 7 的 claude-kai2 呼叫）。
