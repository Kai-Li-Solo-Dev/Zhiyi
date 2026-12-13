# `mini-tokei` — 3-Language `XAMPPRocky/tokei`-Inspired Example (Go + Rust + TypeScript)

A zero-external-dependency, 3-language code line counter with `.gitignore` filtering built end-to-end through Zhiyi (`KP1 -> KP4`, zero hand-written core code):

- **`core/ignore_core.go` (Go)**: `.gitignore` rule parser and matcher (`ParseIgnoreRule`, `MatchRule`, `IsIgnored`) including `!` negation, trailing `/` dir-only, root anchoring, and Git's parent-directory invariant.
- **`core/count_core.rs` (Rust)**: declarative language syntax lookup and string/comment-aware line-counting state machine (`detect_syntax`, `classify_line`, `count_source`) supporting C-style (`//`, `/* */`, Rust nested comments) and Hash-style (`#`) languages with `\"` string escape handling.
- **`core/report_core.ts` (TypeScript)**: language metrics aggregation, basis-point code-share calculation, repo totals, and aligned report table formatting (`aggregateByLanguage`, `computeTotals`, `formatReport`).

## Run Tests

```bash
# Go unit tests
(cd examples/mini-tokei/core && go test -v ./...)

# Rust unit tests
rustc --edition 2021 --test examples/mini-tokei/rust_cli.rs -o /tmp/mini_tokei_rust_test && /tmp/mini_tokei_rust_test

# TypeScript unit tests + full 3-language E2E pipeline (Go -> Rust -> TypeScript)
node examples/mini-tokei/test_report_core.ts
```
