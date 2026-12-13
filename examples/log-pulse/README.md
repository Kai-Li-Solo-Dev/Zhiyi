# `log-pulse` — 3-Language Zhiyi Example (Rust + Python + TypeScript)

A zero-dependency, 3-language log diagnostic pipeline built end-to-end through Zhiyi (`KP1 -> KP4`, zero hand-written core code):

- **`core/parse_core.rs` (Rust)**: strict pipe-delimited log parser (`parse_log_line`, `is_error_entry`, `filter_valid_logs`)
- **`core/metrics_core.py` (Python)**: nearest-rank percentiles, integer basis-point error rates, and latency spike detection (`percentile_ms`, `compute_service_metrics`, `detect_latency_spikes`)
- **`core/view_core.ts` (TypeScript)**: health threshold classification, sorted service cards, and dashboard summary (`classifyHealth`, `buildServiceCards`, `summarizeDashboard`)

## Run Tests

```bash
# Rust unit tests
rustc --edition 2021 --test examples/log-pulse/rust_cli.rs -o /tmp/log_pulse_rust_test && /tmp/log_pulse_rust_test

# TypeScript unit tests (Node.js native TypeScript)
node examples/log-pulse/test_view_core.ts

# Python unit tests + full 3-language E2E pipeline (Rust -> Python -> TypeScript)
pytest -q examples/log-pulse
```
