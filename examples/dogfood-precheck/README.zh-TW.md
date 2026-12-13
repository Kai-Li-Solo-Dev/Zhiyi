# dogfood-precheck：Zhiyi 重建自己最複雜的函式

> [English](README.md) | **繁體中文**

Issue #30：`precheck_all`（KP2a 空殼預檢）的循環複雜度是 59，五種語言擠在同一個函式本體裡，還自己留了一份「把案例變成程式」，和真正的考試已經走岔。這個資料夾是用 Zhiyi 自己的產線重建它的完整紀錄；只要 Maintainer（Claude Code）走偏，就由人（Kai）讓它停下。

**先讀 [`CASE_STUDY.zh-TW.md`](CASE_STUDY.zh-TW.md)**（issue #16）：每一次停下、背後的訊號、Kai 的原話，以及改了什麼，包括這次找到的 8 個 harness 問題和 Maintainer 自己犯的錯。

## 這裡有什麼

| 路徑 | 內容 |
|---|---|
| `structure_map.md` | 和 Kai 討論出的結構圖：需要 → 參考概念（Exercism、pre-commit、lizard）→ 現況 → 目標、接縫試走，以及「實際建成」的註記 |
| `acceptance.json` | 附證據的實跑驗收 |
| `research/` | 語言知識在 harness 裡放在哪裡的筆記；對真實 TypeScript 範例跑真的 `tsc` 的腳本 |
| `units/<unit>/spec.md` | Maintainer 的 spec（從需要寫起，對照真實案例檢查過） |
| `units/<unit>/design.md`、`cases_*.json`、`prompt_*.txt` | Architect 的產出（Claude） |
| `units/<unit>/audit_report.md` | 冷審查（本機 Gemma 4 12B），每個單元最後一次的報告 |
| `units/<unit>/場.jsonl`、`usage.jsonl` | 每次 Builder 執行和每次模型呼叫 |
| `units/<unit>/<unit>.py` | 產生的程式碼，原封不動複製進 `zhiyi/pipeline/` |

5 個單元：`precheck_core`（不含語言知識的規則）、`go_case_program`、`c_case_program`（考試程式）、`ts_typecheck_program`（給 `tsc` 的字面呼叫）、`python_param_types`（用 `ast` 檢查非 JSON 參數型別）。它們怎麼接進 harness：PR #58（`zhiyi/pipeline/kp_precheck.py`、`exam.py`）。

審查報告裡的本機路徑已縮短成 `~/`；各單元的 `報告.txt` 沒有收進來（用 `zhiyi py units/<unit>` 重新產生）。
