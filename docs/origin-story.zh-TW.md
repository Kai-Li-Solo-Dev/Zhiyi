# 起源故事：那支我再也駕馭不了的 448 行函式

> [English](origin-story.md) | **繁體中文**

我從 2026 年 9 月開始學寫程式，用商用 AI 寫程式助手做出第一個 harness（`judge` v0），沒有任何結構閘門。

一開始能用。後來每個新功能，都在既有程式上多疊一個分支、一個備援、一個特例。沒有哪一刻突然全壞，直到基本功能開始不穩，我再也讀不懂、駕馭不了、也不敢改 AI 寫出來的東西。

最後我對那個前身 harness 跑了循環複雜度掃描，傷痕一目了然：

- **單一個函式**（`stage_run.py::ask_bolt_tools`）：**448 行**，**循環複雜度 274**。
- **整個前身 harness**：178 個 Python 檔、22,371 行非空行，**267 個函式超過 CC 10**（佔全部函式 20%）。

到那時，不管是我還是 AI，碰任何一處都會弄壞別處。這就是「AI 擴張」實際的樣子。

## Zhiyi 是什麼

Zhiyi 是對這種形狀的機械式禁令，套用在產品單元上：

1. **結構圖是真相來源，產生出來的單元程式可以丟。** 結構走偏時，改 `structure_map.md` / `spec.md`，把產生的單元丟掉重建，而不是去補一支 448 行的函式。
2. **複雜度由程式強制，不靠提示詞。** 機械閘門（`check-design`、`compare-save`、`build-unit`、`build`）在過大的函式落地前就擋下。
3. **讀、審、寫分開。** 零對話歷史的冷審查員檢查規格矛盾；盲寫的 Builder 一次寫一個函式，看不到測試題。
4. **人始終是停止鍵。** Zhiyi 把走偏的訊號提早浮上來，讓人能在 CC 274 的函式成形前按下停止。

同一任務的對照證據（包括 Zhiyi 輸掉的那幾次），見 [`benchmarks/`](../benchmarks/)。

## 誠實現況：Harness 自己的量測

這頁剛寫的時候，Zhiyi 自己的程式（當時在 `tools/`）**還沒**通過它自己的閘門：約 12,169 行非空行、56 個 Python 檔，110 個函式超過 CC 10（22%），最糟的是 `precheck_all`（225 行）。那些數字來自較早的計數工具，留在這裡當起點。

之後：

- **套件重構完成**（[Issue #15](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/15)）：`tools/` 變成 `zhiyi/` 套件，有標準進入點，測試移到 `tests/`。
- **`precheck_all`、`parse_structure_map`、`parse_design_md`、`scope_core` 與 `gate_core` 都已用 Zhiyi 自己的 KP1–KP4 產線重建**（[`examples/dogfood-precheck/`](../examples/dogfood-precheck/)、[`examples/dogfood-parse-map/`](../examples/dogfood-parse-map/)、PR #107、PR #108）。以 ruff C901 計，原本三隻破 30 的核心大函式（`precheck_all` 59、`parse_design_md` 41、`parse_structure_map` 30）已經全部歸零。
- **CI 複雜度棘輪已上線**（`scripts/complexity_ratchet.py`）：任何新函式不得超過 CC 10，既有函式也只能降、不能變複雜。

今天（2026-12-12）用 ruff C901 量 `zhiyi/`：69 個 Python 檔、12,234 行非空行、583 個函式，**38 個超過 CC 10**（6.5%），5 個超過 CC 20，**0 個超過 CC 30**。最高的是 `build_product_facts`（26）、`run_build`（24）、`parse_words_md`（22）、`run_direct`（22）和 `grade_response`（21）。

我們刻意停在這裡（[Issue #30](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/30) 已結案）。Zhiyi 自己的原則本來就是「20% 承載規則的純核心走 KP1–KP4、80% 流程外殼與支援工具維持可管」。剩下的多半是線性 CLI 指揮外殼或穩定的輔助腳本，交給 CI 棘輪守住不退步，日後真的要改到那個檔時再順手拆，不為了刷數字把穩定的流程硬切碎。
