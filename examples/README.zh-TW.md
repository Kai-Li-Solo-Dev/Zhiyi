# 範例

> [English](README.md) | **繁體中文**

## 索引

每個範例 `core/` 裡的所有函式都由盲建的 Builder 寫成，零手動修改；每個範例都附上結構圖、spec、測試案例和審核報告。

| 範例 | 語言 | 參考對象 |
|---|---|---|
| [`mini-just`](../examples/mini-just/) — 任務執行規劃器 | Rust + Python + TS | casey/just |
| [`local-vault`](../examples/local-vault/) — Markdown 筆記引擎 | Rust + TS | Obsidian 式筆記庫 |
| [`focus-log`](../examples/focus-log/) — 專注計時與工作日誌（本機模型） | Python | Timewarrior |
| [`bill-split`](../examples/bill-split/) — 分帳工具 | TS | Splitwise / Spliit |
| [`bill-split-cloud`](../examples/bill-split-cloud/) — 同一個工具，全雲端、用有使用情境的 map 重建（[案例研究](../docs/case-studies/cloud-run-bill-split.zh-TW.md)） | TS | Splitwise / Spliit |
| [`env-lint`](../examples/env-lint/) — `.env` 檢查工具 | Go | dotenv-linter |
| [`semver-check`](../examples/semver-check/) — caret 範圍比對 | Rust | dtolnay/semver |
| [`dogfood-precheck`](../examples/dogfood-precheck/) — Zhiyi 重建 `precheck_all`（CC 59 → 4，5 單元） | Python | Exercism / pre-commit / lizard |
| [`dogfood-parse-map`](../examples/dogfood-parse-map/) — Zhiyi 用兩關唯讀系統審查重建 `parse_structure_map`（CC 30 → 1） | Python | Python stdlib（`configparser`、`graphlib`） |

`sub-ledger`、`log-pulse` 和 `mini-tokei` 是 benchmark 的受測對象，見 [`benchmarks/`](../benchmarks/)。支援的單元語言：Python、TypeScript、Go、Rust、C。
