# Zhiyi

> Zhiyi（執藝）— 出自《左傳·襄公十四年》：「工執藝事以諫」
> "Craftspeople hold fast to their craft to keep things in check."

[![Zhiyi CI](https://github.com/Kai-Li-Solo-Dev/Zhiyi/actions/workflows/ci.yml/badge.svg)](https://github.com/Kai-Li-Solo-Dev/Zhiyi/actions/workflows/ci.yml)

> [English](README.md) | **繁體中文**

**Zhiyi 是為了「人機協作」而生的 harness，不是為了自動化。它防止 AI 開發代理不知不覺偏離你的本意，並讓偏離及早浮現，讓你來得及喊停。**

**你維護結構圖，AI 重建程式碼。**你和你的 AI 代理先講定一份 `structure_map.md` 和幾份簡短的 spec，Zhiyi 讓每個單元通過四道失敗即停的關卡。結構錯了，就改結構圖、丟掉程式碼、重建。

Claude Code、Cursor、Codex、Antigravity、OpenCode，或任何能執行 CLI 的代理都能用；可用雲端模型，也可用[本機小型 LoRA 模型](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA)。
**授權：**原始碼公開，但不是開源；個人與少於 100 人且營收低於 100 萬美元的公司免費。[詳情](#授權條款)

**文件：**[快速上手](docs/quickstart.zh-TW.md) · [日常使用](docs/using-zhiyi.zh-TW.md) · [產線規格](docs/pipeline-spec.zh-TW.md) · [模型設定](docs/models.zh-TW.md) · [Benchmark](benchmarks/README.zh-TW.md) · [案例](docs/case-studies/two-maintainers.md) · [比較](docs/comparison.zh-TW.md) · [全部文件](#文件)

![一個單元從 KP1 走到 KP4，含一次真實關卡阻擋（實機錄製，僅縮短模型等待時間）](docs/demo/zhiyi-demo.gif)

---

## 它做出了什麼

| 產品 | 簡介 | 規模與產線 API 費用 | 連結 |
|---|---|---|---|
| **Zhiyilink**（`v0.2.3`） | 零 LLM 的規格 ↔ 程式碼漂移檢查工具（Rust，Apache-2.0） | 7 單元 · 105 函式 · 約 3.4k 行 · 4 Cargo 依賴 · 約 $2.51 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyilink) · [PyPI](https://pypi.org/project/zhiyilink/) |
| **Zhiyienv**（`v0.3.1`） | 零 LLM、失敗即停的環境變數與部署設定檢查工具（Python，Apache-2.0） | 9 單元 · 327 函式 · 約 4.2k 行 · 0 執行期依賴 · 1,584 案例 · 約 $3.83 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyienv) · [PyPI](https://pypi.org/project/zhiyienv/) |
| **Zhiyimail**（`v0.1.0`） | 失敗即停的本地 Gmail/IMAP 安全層，供人類與 AI 代理使用（Rust 核心 + Python CLI，Apache-2.0） | 7 單元（2 Rust + 5 Python）· 122 函式 · 約 2.2k 行 · 0 核心依賴 · 26/26 E2E · 約 $2–3 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyimail) |

- **一週內做出三個工具，AI 總支出約 $35–36**（產線 API 約 $9 + Maintainer 訂閱額度分攤約 $27，不含人類時間）。修掉 Zhiyienv 4 個漏報只淨增約 39 行、0 新依賴。
- **先用 Prototype 找邊界，不對勁就提早停損。**在 Zhiyimail 上拿 18 萬封真信跑完 prototype 後，發現「歷史存量 vs. 未來流量」的限制與殘餘人工過大，因而改定位為 AI 代理的本地郵件安全層並在此停手。[Prototype 邊界指南](docs/prototype-boundary.zh-TW.md)
- **人來切，關卡來守。**重建最複雜的函式（複雜度 59）時，人擋下 AI 鎖住舊行為；關卡守住這一刀，最後降到 4。[紀錄](docs/case-studies/two-maintainers.md)
- **程式碼更小，跑得更慢。**無人介入 benchmark：通過 152–154／154（單純代理：153–154），程式碼只有四分之一到三分之一，代價約 3 倍 token、4 倍時間。[表格](benchmarks/README.zh-TW.md)
- **角色合不合，比模型強不強重要。**全用 Claude：檢查角色抓到真缺口，產出角色把規格寫太重。[詳細](docs/models.zh-TW.md)
- **還沒證明：**十萬行以上、人類實際投入時數量化、別人能重現、比手動快、長期可維護性。

---

## 運作方式

問題不是「AI 寫錯程式」，而是**膨脹**：代理一點一點誤解意圖，一層疊一層，最後誰也駕馭不了。Zhiyi 沒辦法替你發現偏離，它做的是讓偏離**浮出檯面**，讓你能喊停。

| 角色 | 做什麼 |
|---|---|
| **你** | 決定產品是什麼、質疑結構圖、**按下暫停**。 |
| **Maintainer**（你的 AI 代理） | 起草結構圖和 spec、操作 `zhiyi` CLI。絕不親手寫產品程式碼。 |
| **產線**（Architect → Auditor → Builder） | 一個單元接一個單元照結構圖建置，不對勁就大聲失敗。 |

<p align="center"><img src="docs/images/pipeline.zh-TW.png" width="400" alt="Zhiyi 產線：你和你的代理寫 structure_map.md 和 spec.md；KP1 準備檢查；Architect 寫設計和測試案例；KP2 設計檢查與冷審核；Builder 一次寫一個函式，看不到測試；KP3 在沙箱中跑測試；KP4 組裝並經過 Git 防護；產出驗證完成的單元。選用的 Overall Auditor 在 KP1 之前執行 zhiyi gate map，開 PR 之前執行 zhiyi gate diff；只有重大問題（BLOCK 或 FAIL）才退回給你。KP1、KP2 失敗回到你；KP3 失敗回到 Architect。"></p>

<!-- Source: docs/images/pipeline.zh-TW.mmd. Regenerate: npx @mermaid-js/mermaid-cli -i docs/images/pipeline.zh-TW.mmd -o docs/images/pipeline.zh-TW.png -s 2 -b white -->

1. **結構圖才是原始碼，單元程式碼可以丟掉。**建置單元時隨時刪掉重建；產品有了真實使用者之後，有些修改仍得由人手動進行並審查。
2. **角色分權。**每個角色都是獨立的模型呼叫。Auditor 沒有對話紀錄；Builder 看不到評分用的測試。
3. **失敗即停。**任何關卡沒過，產線就停下，退回給造成問題的角色。
4. **Git 防護與任務邊界。**`product_guard` 擋下未驗證的修改；`zhiyi scope` 鎖住既有程式，讓 Zhiyi 只跑承重的核心，站在你現有工具的下面。

日常使用、要留意的訊號，以及選用的 Overall Auditor：[`docs/using-zhiyi.zh-TW.md`](docs/using-zhiyi.zh-TW.md) · [`docs/models.zh-TW.md`](docs/models.zh-TW.md)。

---

## 快速上手

需要 Python ≥ 3.11。沙箱建置（KP3/KP4）需要 Linux 或 WSL2，並安裝 `bwrap`。

```bash
git clone https://github.com/Kai-Li-Solo-Dev/Zhiyi.git zhiyi && cd zhiyi
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

mkdir -p ~/.config/zhiyi ~/.local/share/zhiyi
cp zhiyi.toml.example ~/.config/zhiyi/zhiyi.toml
zhiyi lang zh-TW                        # 切換為繁體中文

# 一次預設全部產線角色（architect、auditor、builder；加 `--slot all` 連 `gate` 一起設）：
zhiyi models use claude-cli                        # 全 Claude（訂閱制 CLI，不需 API Key）
# zhiyi models use gemini-cli                      # 全 Gemini（訂閱制 CLI，不需 API Key）
# zhiyi models use gemini --model <gemini-model>   # 全 Gemini API（需設 GEMINI_API_KEY）
# zhiyi models use xai --model <grok-model>        # 全 Grok（需設 XAI_API_KEY）
# zhiyi models use openrouter --model <vendor/id>  # 任選雲端模型（Claude / Gemini / Grok / …）
zhiyi doctor                                       # 檢查環境
```

第一個單元：[`docs/quickstart.zh-TW.md`](docs/quickstart.zh-TW.md)。所有全雲端預設與分角色設定模型：[`docs/models.zh-TW.md`](docs/models.zh-TW.md)。

---

## Zhiyi 適合你嗎？

Zhiyi 假設迴圈裡的人具備**從根本拆解結構的批判性思考**（問問題到底是什麼，而不是補表面症狀）與**程式感**（知道邊界在哪裡，不一定要自己會寫）。缺了任何一樣，它會把錯誤的結構圖建得很整齊：測試全綠，但切錯了地方。前期成本比直接叫模型高；我們賭的是（還沒量過）重建出來的程式碼能一直維持在人管得動的大小。

> **關於作者：**我是 2026 年 9 月才開始學程式的。我帶進來的是拆解問題的能力和對結構的感覺；程式碼交給模型和關卡，我負責在 AI 走偏時喊停。這是一個人的經驗，不代表誰都能做到。

---

## 現況與已知缺口

Zhiyi 目前是 **v0.1**：benchmark 仍偏薄（一次性建置、無人類參與、每組 1–2 輪，尚未做修改需求 benchmark）、偏離仍靠你喊停，且 `zhiyi/` 自己還有 37 個函式超過複雜度 10，目前由 CI 棘輪（[#30](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/30)）擋住變差。歡迎開 issue 或重現 benchmark。

---

## 文件

| 入門 | 深入 | 證據 |
|---|---|---|
| [快速上手](docs/quickstart.zh-TW.md) | [產線規格與複雜度上限](docs/pipeline-spec.zh-TW.md) | [Benchmark](benchmarks/README.zh-TW.md) |
| [日常使用](docs/using-zhiyi.zh-TW.md) | [模型槽位與成本](docs/models.zh-TW.md) | [兩個 Maintainer（precheck_all）](docs/case-studies/two-maintainers.md) |
| [畫結構圖之前：Prototype 邊界指南](docs/prototype-boundary.zh-TW.md) | [`zhiyi/` 原始碼地圖](docs/harness-map.zh-TW.md) | [全雲端重建 `bill-split`](docs/case-studies/cloud-run-bill-split.zh-TW.md) |
| [範例](examples/README.zh-TW.md) · [比較](docs/comparison.zh-TW.md) | [為什麼做 Zhiyi](docs/origin-story.zh-TW.md) | [`dogfood-precheck`](examples/dogfood-precheck/CASE_STUDY.md) · [`scope_core`](units/scope_core/CASE_STUDY.md) |

---

## 授權條款

- **Zhiyi：**個人、非商業用途，以及少於 100 人且年營收低於 100 萬美元的企業免費，包括用來做商業產品，採用 [PolyForm Small Business 1.0.0](LICENSE)。較大的公司可以先免費評估 60 天，之後 **USD $299 單次全公司買斷**（涵蓋所有 `v0.x` 與 `v1.x`），詳見 [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md)。
- **你的程式碼屬於你。**授權只涵蓋 Zhiyi 本身，不涵蓋你用它做出來的東西。
- **LoRA adapters（v1）**：Apache 2.0。

*Zhiyi*（執藝）出自《左傳·襄公十四年》：「工執藝事以諫」——工匠緊守自己的技藝與標準，藉此匡正偏失。
