# `mini-just` — 3-Language `casey/just`-Inspired Flagship Example (Rust + Python + TypeScript)

A zero-external-dependency, 3-language task runner planner built end-to-end through Zhiyi's **fully locked pipeline** (`KP1 -> KP2a -> KP2b SHA-256 lock -> KP3 true-AST CC gate -> KP4`, zero hand-written core code, with verifiable `usage.jsonl` ledgers):

- **`core/parse_core.rs` (Rust)**: Justfile parser and `{{var}}` interpolator (`is_valid_ident`, `expand_vars`, `parse_justfile`)
- **`core/plan_core.py` (Python)**: DAG dependency validator, DFS cycle detector, and diamond-deduplicated topological planner (`validate_graph`, `plan_order`, `build_execution_plan`) — **average true AST cyclomatic complexity: 4.0 (Grade A)**
- **`core/view_core.ts` (TypeScript)**: plan summary, dry-run formatter, and recipe-prefix filter (`summarizePlan`, `formatDryRun`, `filterStepsByRecipe`)

## Run Tests & Verify Cost Ledger

```bash
# Rust unit tests
rustc --edition 2021 --test examples/mini-just/rust_cli.rs -o /tmp/mini_just_rust_test && /tmp/mini_just_rust_test

# TypeScript unit tests (Node.js native TypeScript)
node examples/mini-just/test_view_core.ts

# Python unit tests + full 3-language E2E pipeline (Rust -> Python -> TypeScript)
pytest -q examples/mini-just

# Verify pipeline token & USD ledger from committed usage.jsonl files
zhiyi cost examples/mini-just
```
