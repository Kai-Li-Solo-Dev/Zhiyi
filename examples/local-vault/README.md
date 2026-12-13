# local-vault

A local-first Markdown knowledge vault engine (Phase 1) built with **Zhiyi** across **Rust** and **TypeScript** — zero external runtime dependencies.

## Architecture

| Unit | Language | Core Module | Functions |
| :--- | :--- | :--- | :--- |
| `md_core` | Rust | `core/md_core.rs` | `escape_html`, `render_inline`, `render_markdown` |
| `link_core` | Rust | `core/link_core.rs` | `normalize_note_key`, `extract_links_and_tags`, `rewrite_renamed_links` |
| `graph_core` | TypeScript | `core/graph_core.ts` | `buildVaultGraph`, `findOrphansAndBroken`, `summarizeVault` |
| `search_core` | TypeScript | `core/search_core.ts` | `searchNotes`, `filterByTag` |

Thin I/O & integration layer:
- `rust_cli.rs`: compiles `core/md_core.rs` + `core/link_core.rs` into a zero-dependency CLI (`render`, `parse`, `scan`, `rename`) + `#[cfg(test)]` suite.
- `test_local_vault.ts`: runs end-to-end verification across a temporary Markdown vault (Rust parse/render -> TypeScript graph/orphans/broken/summary/search/tags -> Rust safe rename verifying fenced & inline code blocks stay untouched).

## Running Tests

```bash
rustc --edition 2021 --test examples/local-vault/rust_cli.rs -o /tmp/local_vault_rust_test && /tmp/local_vault_rust_test
node examples/local-vault/test_local_vault.ts
```

## Verifiable Pipeline Cost (`zhiyi cost examples/local-vault`)

Every Architect, Cold Auditor, and blind Code Builder API call is logged in `units/*/usage.jsonl`, and every unit carries its SHA-256 KP2b `.audit_pass.json` receipt:

| Role | Model | Calls | Prompt Tokens | Output Tokens | Total Tokens | Elapsed | Est. USD |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `architect` | `deepseek/deepseek-chat` (OpenRouter) | 2 | 9,255 | 3,023 | 12,278 | 139.2s | \$0.0058 |
| `auditor` | `deepseek/deepseek-chat` (OpenRouter) | 5 | 18,322 | 1,652 | 19,974 | 69.8s | \$0.0068 |
| `builder` | `deepseek/deepseek-v4.1-flash-1017` (OpenRouter) | 24 | 21,562 | 55,820 | 77,382 | 284.4s | \$0.0673 |
| **TOTAL** | *(mixed DeepSeek slots, logged per call in `usage.jsonl`)* | **31** | **49,139** | **60,495** | **109,634** | **493.5s** | **\$0.0799** |

Reproduce anytime with:
```bash
zhiyi cost examples/local-vault
```

## Maintainer Token Usage (Recorded from Session Transcript)

Recorded directly from the Maintainer session log (`step 1776`–`step 2042`, `2026-12-09T21:43:21Z` to `2026-12-09T22:12:17Z`, wall-clock **28m 56s**):

| Role | Model | Turns / Tool Calls | Uncached Input Tok | Cache Read Tok | Output Tok | New Total (Input + Output) | Wall-Clock |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `maintainer` | `gemini-4-neon-medium` | 85 turns / 158 calls | 260,409 | 15,192,153 | 100,103 | **360,512** | 28m 56s |

Notes on Maintainer overhead in this run:
- Includes writing the neutral Phase 1 prompt, `structure-map`, all 4 units, thin integration (`rust_cli.rs` + `test_local_vault.ts`), and git commit/push.
- Also includes mid-run debugging & fixing 2 Zhiyi framework bugs (`strip_code_fence()` truncating literal triple-backticks in code, and raising `max_tokens` to `8192`) plus multiple `compare-save` iterations to fit Rust `rustfmt` line-count limits.
