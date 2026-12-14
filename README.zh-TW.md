# Zhiyi（執藝）

> 出自《左傳·襄公十四年》：「工執藝事以諫」  
> "Craftspeople hold fast to their craft to keep things in check."

[![Zhiyi CI](https://github.com/Kai-Li-Solo-Dev/Zhiyi/actions/workflows/ci.yml/badge.svg)](https://github.com/Kai-Li-Solo-Dev/Zhiyi/actions/workflows/ci.yml) [![PyPI](https://img.shields.io/pypi/v/zhiyi.svg)](https://pypi.org/project/zhiyi/)

> [English](README.md) | **繁體中文**

**Zhiyi 是為「人機協作」設計的 Fail-Closed 工程底座，不是全自動寫碼機。**  
它防止 AI 寫著寫著悄悄偏離你的原意，並在漂移擴散前就把它攤在檯面上讓你喊停。

**你維護地圖，AI 重建程式碼。** 你與 AI 對齊 `structure_map.md` 與精簡規格後，Zhiyi 用零 LLM 的確定性閘門、真實沙箱（`bwrap` / `seatbelt`）與零歷史角色隔離守住每一顆單元。

- **v0.2.0**：以**三段式二分法**從頭重造——14 顆零 I/O 純標準庫 Core 單元（`CC <= 6`、`nesting <= 3`、每函式 `<= 25` 行、853 個盲測案例）、薄 Glue 層與 5 個可抽換 Skill。**核心零第三方 Python 依賴**（Python `>= 3.11`）。
- **授權**：原始碼公開（Source-available），個人與百人／百萬美元年營收以下公司免費商用。[詳見授權](#授權)

**文件**：[快速開始](docs/quickstart.md) · [三種模式與模型](docs/models.md) · [日常工作流](docs/using-zhiyi.zh-TW.md) · [架構藍圖](structure_map.md) · [範例](examples/) · [全部文件](#文件索引)

![One unit from KP1 to KP4, with one gate block (real run, waiting sped up)](docs/demo/zhiyi-demo.gif)

---

## 已產出的真實工具

| 產品 | 定位 | 規模與實測備註 | 連結 |
|---|---|---|---|
| **Zhiyi `v0.2.0`** | 三段式自舉重造核心（Python，零執行期依賴） | 14 Core 單元 · `CC <= 6` · 853 盲測案例 · 20 組 E2E 測試 | [架構藍圖](structure_map.md) |
| **Zhiyimap**（`v2.1.0`） | 零 LLM 專案結構掃描與引文驗證器（Python，Apache-2.0） | 10 單元 · 257 函式 · ~4.1k LOC · 0 依賴 · 949 測試 · ~$0.25 輕量跑完 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyimap) · [PyPI](https://pypi.org/project/zhiyimap/) |
| **Zhiyilink**（`v0.2.3`） | 零 LLM Spec ↔ Code 漂移檢查器（Rust，Apache-2.0） | 7 單元 · 105 函式 · ~3.4k LOC · 4 Cargo 依賴 · ~$2.51 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyilink) · [PyPI](https://pypi.org/project/zhiyilink/) |
| **Zhiyienv**（`v0.3.1`） | 零 LLM 環境變數與設定邊界稽核器（Python，Apache-2.0） | 9 單元 · 327 函式 · ~4.2k LOC · 0 依賴 · 1,584 案例 · ~$3.83 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyienv) · [PyPI](https://pypi.org/project/zhiyienv/) |
| **Zhiyimail**（`v0.1.0`） | 本機 Fail-Closed Gmail/IMAP 護欄（Rust 核心＋Python CLI，Apache-2.0） | 7 單元 · 122 函式 · ~2.2k LOC · 0 核心依賴 · 26/26 E2E · ~$2–3 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyimail) |

---

## 3 種使用模式

| 模式 | 怎麼跑 | 最適合誰 |
|---|---|---|
| **1. Host Agent 輕量閘門** *(Zero-API / MCP)* | 直接在 **Antigravity / Gemini**、**Claude Code**、**Cursor** 裡掛 `zhiyi` CLI 或 `zhiyi mcp`（`guided` preset）。下游角色務必派**無歷史 Subagent**（共用長歷史是負擔）。 | 用強模型日常開發，零額外 API 費用。 |
| **2. All Cloud API** *(DeepSeek / OpenRouter)* | 透過原生 `model_client`（`backend_type="api"`）派發角色。 | 低成本批次建置與自動化 CI。 |
| **3. Hybrid 混合模式** *(雲端＋本機 GPU `local_zone`)* | 雲端跑 Architect / Auditor；本機 `llama-server` 跑單函式 Code Builder（內建 3 條計算不變量＋`/apply-template`）。 | 有本機顯卡、想兼顧成本與隱私的開發者。 |

完整設定、零歷史派發規則與 `llama-server` 啟動參數請見 [`docs/models.md`](docs/models.md)。

---

## 快速開始

**僅需 Python `>= 3.11` 即可啟動**（零第三方依賴）。三支伴隨工具（`Zhiyimap`、`Zhiyilink`、`Zhiyienv`）與 `bwrap` / `seatbelt` 在本機 `guided` 探索時皆為選配（沙箱化 KP3/KP4 建置需 `bwrap` 或 `seatbelt`；原生 Windows 會誠實 fail-closed，絕不降級裸跑）。

```bash
pip install zhiyi          # 或從源碼安裝：pip install -e .
zhiyi setup                # 建立 zhiyi.toml、.zhiyi/、units/ 並執行 doctor
zhiyi doctor --json        # 探測沙箱、5 語言工具鏈與 3 支伴隨工具
zhiyi config show          # 檢視分層生效設定
zhiyi verify               # 預設 guided 模式；PR 前請加 --preset strict
```

跑完整顆單元（`check-prep → decide → design → audit → build → verify → board`）：[`docs/quickstart.md`](docs/quickstart.md) · [`examples/`](examples/)。

---

## Zhiyi 適合你嗎？

Zhiyi 預設人要帶來**結構性的批判思考**（追問問題本質，而非只貼補丁）與**邊界直覺**（知道東西該切在哪裡）。缺了這兩樣，它只會把一張錯的地圖建得非常整齊。它**不適合**十分鐘做完就丟的一次性玩具 Demo，而是為**需要長期維護的正式軟體**而生。

> **關於作者**：我從 2026 年 9 月才開始學寫程式。我負責切分問題與把關結構；模型與確定性閘門負責寫碼與驗證，偏掉時由我喊停。

---

## 現況與邊界（v0.2.0）

- **已就緒**：14 顆純標準庫 Core（`CC <= 6`）、Tier-1 `bwrap` 沙箱（禁外網、`/tmp` 與 `$HOME` 密鑰隔離）、全部 13 個 CLI/MCP 指令（含 `zhiyi config`）、**5 語言內建 Preset**（`Python`、`Rust`、`TypeScript`、`Go`、`C`）與自訂 `[lang.<name>]` 的沙箱 `zhiyi build`、`expansion_guard`、原生 `api` / `cli` / `local_zone` 傳輸層，以及 `Zhiyimap` / `Zhiyilink` / `Zhiyienv` 三工具實機橋接。
- **後續（v0.2.x / v0.3.0）**：`verify --only review/acceptance` 接線、`benchmarks/` Phase-1/Phase-2 重跑，以及選用高階 `zhiyi run` 編排。

---

## 文件索引

| 入門 | 深入指南 | 實證與歷史 |
|---|---|---|
| [快速開始與 CLI 契約](docs/quickstart.md) | [三種模式、零歷史規則與本機 GPU](docs/models.md) | [基準測試 Benchmarks](benchmarks/) |
| [日常工作流與三工具生態系](docs/using-zhiyi.zh-TW.md) | [架構藍圖與 5 條安全底線](structure_map.md) | [v0.2.0 重造實錄（程式碼砍半）](docs/case-studies/v020-rebuild.zh-TW.md) · [雙維護者實戰](docs/case-studies/two-maintainers.md) |
| [可跑範例](examples/) · [工具比較](docs/comparison.md) | [為什麼做 Zhiyi](docs/origin-story.md) | [LoRA 資料設計](docs/lora-data-concept.zh-TW.md) · [CPT 撰寫範本](docs/cpt-authoring-template.zh-TW.md) |

---

## 授權

- **Zhiyi**：個人、非商業用途，以及百人以下且年營收低於 100 萬美元之企業皆可免費商用 — [PolyForm Small Business 1.0.0](LICENSE)。大型企業提供 60 天免費評估，之後為**全公司一次性 US$299**（涵蓋 `v0.x` 與 `v1.x`）— [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md)。
- **你產出的程式碼歸你所有**，授權僅涵蓋 Zhiyi 本體。
- **伴隨工具（`Zhiyimap`、`Zhiyilink`、`Zhiyienv`、`Zhiyimail`）與 LoRA 權重**：Apache-2.0。
