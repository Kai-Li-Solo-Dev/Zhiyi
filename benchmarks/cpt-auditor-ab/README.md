# Local CPT-LoRA Auditor A/B Note (Gemma 4 12B vs. Base 12B)

> **English** | [繁體中文](README.zh-TW.md)

This is a small-sample, controlled A/B note measuring whether a personal critical-thinking CPT-LoRA (`gemma12b_layer12_lr15e6_ep2.gguf`) actually helps or hurts a local **Gemma 4 12B** model when used as Zhiyi's KP2b cold auditor on an RTX 3060 (12 GB).

All raw model outputs are committed in [`12b_ab_results.json`](12b_ab_results.json).

## 1. Knowledge Retention Before vs. After CPT (161-Question Benchmark)

Before testing on Zhiyi, we measured general knowledge retention across 161 questions (Chinese/world history, physics/chemistry, math, CS, classical Chinese reading) to check for catastrophic forgetting:

| Model | Variant | Program-graded | With manual review | Change vs. Base |
|---|---|---:|---:|---|
| **Gemma 4 E4B** | Base (no LoRA) | 125 / 161 (77.6%) | 131 / 161 (81.4%) | baseline |
| **Gemma 4 E4B** | Best CPT LoRA (`壬_IT三層`) | 114 / 161 (70.8%) | 122 / 161 (75.8%) | **-5.6%** (other runs: -9.4% to -10.6%) |
| **Gemma 4 12B** | Base (no LoRA) | 133 / 161 (82.6%) | 133 / 161 (82.6%) | baseline |
| **Gemma 4 12B** | CPT Layer 1 (`lr1e5_ep2`) | 136 / 161 (84.5%) | 136 / 161 (84.5%) | **+1.9%** |
| **Gemma 4 12B** | CPT Layer 1+2 (`lr15e6_ep2`, active) | **138 / 161 (85.7%)** | **138 / 161 (85.7%)** | **+3.1%** |

**Takeaway 1 (capacity threshold):** On E4B, the same CPT curriculum caused measurable forgetting (-5.6% to -10.6%). On 12B, there was zero forgetting — the retention score rose +3.1%.

## 2. Controlled KP2b Cold Audit A/B (6 Real Zhiyi Units)

Setup: identical GGUF (`gemma-4-12B-it-qat-UD-Q4_K_XL.gguf`), identical `llama-server` flags (`-c 32768 --reasoning-budget 2048`), identical `kp_audit_pack` prompts, `temperature = 0.0`, `max_tokens = 4096`. The **only** variable changed was `--lora gemma12b_layer12_lr15e6_ep2.gguf` (on vs. off).

| Case | Expected | Base 12B (no LoRA) | CPT 12B LoRA |
|---|---|---|---|
| `flag_1_req1_ambiguity` (subtle wording trap: "first marker found" offset vs. tuple order) | `FLAG` | **Missed (`PASS`)** · 3005 tok | **Caught (`FLAG`)** · 2795 tok |
| `flag_2_unit_row_optional_prefix` (planted regex contradiction in `design.md`) | `FLAG` | **Caught (`FLAG`)** · 2813 tok | **Missed (`PASS`)** · 2522 tok |
| `flag_3_dropped_re_pattern` (spec requires `re.Pattern`, design substitutes `UUID`) | `FLAG` | **Caught (`FLAG`)** · 2992 tok | **Caught (`FLAG`)** · 2722 tok |
| `pass_1_structure_map_parser` (clean merged unit) | `PASS` | `PASS` · 2624 tok | `PASS` · 2697 tok |
| `pass_2_python_param_types` (clean merged unit) | `PASS` | `PASS` · 2649 tok | `PASS` · 3041 tok |
| `pass_3_precheck_core` (clean merged 8-fn unit) | `PASS` | **Truncated at 4096 tok (no `VERDICT:`)** | `PASS` · 3133 tok |
| **Total exact matches** | **6 / 6** | **4 / 6** (1 truncation failure) | **5 / 6** (0 truncations, 0 false flags) |

## Honest Interpretation & Limits
- **Small sample (`n = 6`)**: this is an operational check, not a broad academic benchmark.
- **Neither 12B variant caught everything**: `cpt_12b` caught the subtle wording ambiguity (`flag_1`) that `base_12b` missed, while `base_12b` caught the literal regex contradiction (`flag_2`) that `cpt_12b` glossed over.
- **Biggest practical gain of CPT on 12B**: output convergence and zero false flags. `base_12b` fell into a thinking loop and hit the 4,096-token cap without printing a `VERDICT:` on `pass_3_precheck_core`, whereas `cpt_12b` finished all 6/6 audits cleanly in 2,522–3,133 tokens with 0 false flags.
- **Why we still keep a macro gate**: micro 12B audits are cheap (\$0 API) and good at spec-vs-design checks, while cross-file behavioral drift (like the `UNIT_ROW_RE` catch in PR #84) stays with the stateless `[models.gate]` diff check.
