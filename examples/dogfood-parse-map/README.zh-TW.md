# dogfood-parse-map — 兩關唯讀系統審查實戰紀錄

> [English](README.md) | **繁體中文**

Issue #30：`parse_structure_map`（`zhiyi/pipeline/kp_prep.py`）原本是 92 行、循環複雜度 CC 30 的單體函式，把 Markdown 切段、雙語必填段比對、單元列正則解析、手寫巢狀 DFS 循環檢查全部塞在一起。

這個資料夾是我們用 Zhiyi **兩層三權分立**重建它的完整紀錄（PR #84）：
- **宏觀系統層**：長上下文 Maintainer（Gemini 4 Neon）＋ 唯讀無狀態 Overall Auditor（Claude，透過 `[models.gate]`），**只卡兩個高槓桿節點**（進 KP1 前 `zhiyi gate map`、收尾前 `zhiyi gate diff`，只回 `PASS / FLAG / BLOCK`、嚴禁給改寫方案）。
- **微觀單元層**：盲建 Builder ＋ 本機 Gemma 4 12B CPT-LoRA 冷審（KP2b）＋ AST 複雜度門檻（KP3，`<= 6` 路）。

**先讀 [`CASE_STUDY.zh-TW.md`](CASE_STUDY.zh-TW.md)**（[English](CASE_STUDY.md)），裡面完整記錄了唯讀 diff 關卡如何在 235 題測試與 12B 冷審全綠之後，抓出 `UNIT_ROW_RE` 真行為漂移的過程。

## 資料夾內容

| 路徑 | 說明 |
|---|---|
| `structure_map.md` | 參考 Python stdlib `configparser` 與 `graphlib.TopologicalSorter` 的結構圖 |
| `acceptance.json` | 含 PR #84 實測證據的驗收檔 |
| `units/structure_map_parser/` | 完整產線產物：`spec.md`、`design.md`、`cases_*.json`（169 題）、`prompt_*.txt`、`audit_report.md` 與組裝好的 `structure_map_parser.py`（未改一字複製進 `zhiyi/pipeline/`） |

接線 PR：PR #84（`zhiyi/pipeline/kp_prep.py`、`zhiyi/pipeline/architect_direct.py`、`tests/test_parse_structure_map.py`）；兩關系統審查指令（`zhiyi gate map` + 升級版 `zhiyi gate diff`）已於 PR #85 正式收進 Zhiyi。
