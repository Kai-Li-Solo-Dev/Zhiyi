# 本機 CPT-LoRA 冷審 A/B 實測筆記（Gemma 4 12B 原版 vs CPT）

> [English](README.md) | **繁體中文**

這是一份小樣本、嚴格控制變因的實測紀錄，用來檢驗把個人 critical thinking 教材練成 CPT-LoRA（`gemma12b_layer12_lr15e6_ep2.gguf`）後，放在 RTX 3060（12 GB）上當 Zhiyi KP2b 冷審員到底有沒有實質幫助、以及有沒有副作用。

完整原始輸出已附在 [`12b_ab_results.json`](12b_ab_results.json)。

## 1. 練前 vs 練後基礎知識保留（161 題知識連結考）

在進 Zhiyi 實戰前，先用 161 題跨領域基礎考（歷史、理化、數學、程式、古文閱讀）檢驗有沒有發生 catastrophic forgetting（遺忘原本能力）：

| 模型 | 版本 | 程式判對 | 含人工改判 | 練後變化 |
|---|---|---:|---:|---|
| **Gemma 4 E4B** | 原版（無 LoRA） | 125 / 161（77.6%） | 131 / 161（81.4%） | 基準 |
| **Gemma 4 E4B** | 最好一版 CPT（`壬_IT三層`） | 114 / 161（70.8%） | 122 / 161（75.8%） | **-5.6%**（其餘版本掉 9.4%～10.6%） |
| **Gemma 4 12B** | 原版（無 LoRA） | 133 / 161（82.6%） | 133 / 161（82.6%） | 基準 |
| **Gemma 4 12B** | CPT Layer 1（`lr1e5_ep2`） | 136 / 161（84.5%） | 136 / 161（84.5%） | **+1.9%** |
| **Gemma 4 12B** | CPT Layer 1+2（`lr15e6_ep2`，現役） | **138 / 161（85.7%）** | **138 / 161（85.7%）** | **+3.1%** |

**觀察 1（容量分水嶺）**：同樣的 CPT 教材，E4B 參數空間太緊，練了反而出現明顯遺忘（-5.6%～-10.6%）；12B 則完全扛得住，不但零遺忘還反漲 +3.1%。

## 2. Zhiyi KP2b 同題冷審 A/B（6 份真實單元）

設定：完全相同的 GGUF（`gemma-4-12B-it-qat-UD-Q4_K_XL.gguf`）、完全相同的 `llama-server` 參數（`-c 32768 --reasoning-budget 2048`）、完全相同的 `kp_audit_pack` prompt、`temperature = 0.0`、`max_tokens = 4096`。**唯一變因**是開／關 `--lora gemma12b_layer12_lr15e6_ep2.gguf`。

| 考題 | 預期 | 原版 12B（無 LoRA） | CPT 12B LoRA |
|---|---|---|---|
| `flag_1_req1_ambiguity`（隱蔽語意歧義：文字位置 vs tuple 順序） | `FLAG` | **漏抓（`PASS`）**｜3005 tok | **抓出（`FLAG`）**｜2795 tok |
| `flag_2_unit_row_optional_prefix`（`design.md` 埋入選填前綴矛盾） | `FLAG` | **抓出（`FLAG`）**｜2813 tok | **漏抓（`PASS`）**｜2522 tok |
| `flag_3_dropped_re_pattern`（spec 要 `re.Pattern`、design 換成 `UUID`） | `FLAG` | **抓出（`FLAG`）**｜2992 tok | **抓出（`FLAG`）**｜2722 tok |
| `pass_1_structure_map_parser`（乾淨已合併單元） | `PASS` | `PASS`｜2624 tok | `PASS`｜2697 tok |
| `pass_2_python_param_types`（乾淨已合併單元） | `PASS` | `PASS`｜2649 tok | `PASS`｜3041 tok |
| `pass_3_precheck_core`（乾淨 8 函式大單元） | `PASS` | **爆 4096 tok 截斷（無 `VERDICT:`）** | `PASS`｜3133 tok |
| **總命中** | **6 / 6** | **4 / 6**（1 次爆 token 截斷） | **5 / 6**（0 截斷、0 誤殺） |

## 誠實解讀與限制
- **小樣本（`n = 6`）**：這是實戰驗證筆記，不是大樣本學術基準。
- **兩邊各有盲點**：`cpt_12b` 抓到了原版漏掉的隱蔽語意歧義（`flag_1`），而 `base_12b` 抓到了 `cpt_12b` 放過的字面正則矛盾（`flag_2`）。
- **CPT 在 12B 上最大的實務收益**：輸出收斂與零誤殺。原版 12B 在較大的 8 函式單元（`pass_3_precheck_core`）上陷入思考迴圈、撞爆 4096 token 導致連 `VERDICT:` 都沒印出來；CPT 12B 則 6/6 全數穩定收斂在 2522–3133 token，零截斷、零誤殺。
- **這也是為什麼系統層仍保留宏觀關卡**：12B 負責便宜（\$0 API）的微觀 `spec ↔ design` 審核，跨檔案行為漂移（如 PR #84 的 `UNIT_ROW_RE`）則交給無狀態 `[models.gate]` 的 `zhiyi gate diff` 兜底。
