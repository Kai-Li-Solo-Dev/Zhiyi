# local-vault-hybrid (Group A1 — Hybrid Local Zhiyi)

A local-first Markdown knowledge vault engine (Phase 1, same prompt as `examples/local-vault`) built with **Hybrid Local Zhiyi** on a consumer Linux PC (**AMD Ryzen 5 3500X**, **32 GB RAM**, **RTX 3060 12 GB** + **RTX 2060 6 GB**):

- **Cold Auditor (KP2b)**: Local **Gemma 4 12B CPT-LoRA** on **RTX 3060 (12 GB)** (`\$0.0000`, 13 calls, 132,768 tokens — caught real fence state-machine, case-sensitivity, and sorting-rule bugs).
- **Code Builder (KP3)**: Local **Gemma 4 E4B CPT-LoRA** on **RTX 2060 (6 GB)** (`\$0.0000`, 16 calls — passed **100% of both TypeScript units** (`search_core` 59/59, `graph_core` 25/25) and 3/6 Rust functions), with **DeepSeek V4.1 1017** fallback (14 calls, `\$0.0606`) for the 3 hardest Rust tokenizer/rewriter functions.
- **Architect (KP2a)**: Cloud **DeepSeek V4.1 1017** (`deepseek/deepseek-v4.1-flash-1017`) — generated **182 self-written unit test cases** across the 4 units (`md_core`: 63, `link_core`: 35, `graph_core`: 25, `search_core`: 59).

## Architecture

| Unit | Language | Core Module | Functions | Self-Written Cases | Builder Used |
| :--- | :--- | :--- | :--- | ---: | :--- |
| `md_core` | Rust | `core/md_core.rs` | `escape_html`, `render_inline`, `render_markdown` | 63 | Local E4B (`escape_html`) + DeepSeek V4.1 fallback (`render_inline`, `render_markdown`) |
| `link_core` | Rust | `core/link_core.rs` | `normalize_note_key`, `extract_links_and_tags`, `rewrite_renamed_links` | 35 | Local E4B (`normalize_note_key`) + DeepSeek V4.1 fallback (`extract_links_and_tags`, `rewrite_renamed_links`) |
| `graph_core` | TypeScript | `core/graph_core.ts` | `buildVaultGraph`, `findOrphansAndBroken`, `summarizeVault` | 25 | **100% Local E4B (\$0)** |
| `search_core` | TypeScript | `core/search_core.ts` | `searchNotes`, `filterByTag` | 59 | **100% Local E4B (\$0)** |

## Running Tests

```bash
rustc --edition 2021 --test examples/local-vault-hybrid/rust_cli.rs -o /tmp/local_vault_hybrid_rust_test && /tmp/local_vault_hybrid_rust_test
node examples/local-vault-hybrid/test_local_vault.ts
```

## Verifiable Pipeline Cost (`zhiyi cost examples/local-vault-hybrid`)

Every Architect, Cold Auditor, and blind Code Builder call is logged in `units/*/usage.jsonl`, and every unit carries its SHA-256 KP2b `.audit_pass.json` receipt:

| Role | Model | Calls | Prompt Tokens | Output Tokens | Total Tokens | Elapsed | Est. USD |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `architect` | `deepseek/deepseek-v4.1-flash-1017` (OpenRouter) | 3 | 20,164 | 122,823 | 142,987 | 812.1s | \$0.1406 |
| `auditor` | Local `gemma12b` (RTX 3060 12 GB, CPT-LoRA) | 13 | 95,607 | 37,161 | 132,768 | 1085.5s | **\$0.0000** |
| `builder` | Local `gemma4` E4B (16 calls, \$0) + `deepseek-v4.1-flash-1017` fallback (14 calls) | 30 | 47,311 | 78,315 | 125,626 | 729.3s | \$0.0606 |
| **TOTAL** | *(Hybrid Local + Cloud Fallback)* | **46** | **163,082** | **238,299** | **401,381** | **2626.9s** | **\$0.2011** |

Reproduce anytime with:
```bash
zhiyi cost examples/local-vault-hybrid
```

## Maintainer Token Usage (Recorded from Session Transcript)

Recorded directly from the Maintainer session log (`step 2364`–end, `2026-12-10T06:21:50Z` to `2026-12-10T07:08:36Z`, wall-clock **46m 46s**):

| Role | Model | Turns / Tool Calls | Uncached Input Tok | Cache Read Tok | Output Tok | New Total (Input + Output) | Wall-Clock |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `maintainer` | `gemini-4-neon-medium` | 83 turns / 127 calls | 229,564 | 34,583,657 | 59,868 | **289,432** | 46m 46s |
