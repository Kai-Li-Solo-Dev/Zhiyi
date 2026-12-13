# log-pulse Structure Map

## 1. Reference Structure
- Peer Reference: **Vector** (`vectordotdev/vector` Rust log ingestion & parsing) + **Prometheus** (percentile/error-rate metric aggregation) + **Grafana** (threshold health classification & status cards).
- Layering observed:
  1. Ingestion / Parsing Layer (Rust): strict, zero-allocation-friendly line parsing that rejects malformed records fail-closed before they poison downstream analytics.
  2. Aggregation / Analytics Layer (Python): pure batch statistical computation (nearest-rank percentiles, integer basis-point error rates, latency spike detection) with deterministic sorting.
  3. Presentation / View Layer (TypeScript): pure health-threshold classification (`healthy` / `degraded` / `critical`), card formatting, and dashboard rollup.
  4. Thin E2E Shell: pipes raw log lines through Rust -> JSON -> Python -> JSON -> TypeScript.

## 2. Current Structure
- Fresh multi-language product initialized under `examples/log-pulse/`; no core implementation files exist yet.

## 3. Target Structure
- **Core Unit 1 (`units/parse_core`, Rust)**: pure stdlib log line parser (`parse_log_line`, `is_error_entry`, `filter_valid_logs`) returning `LogEntry`.
- **Core Unit 2 (`units/metrics_core`, Python)**: pure stdlib aggregation (`percentile_ms`, `compute_service_metrics`, `detect_latency_spikes`) consuming `LogEntry` JSON dicts and producing `ServiceMetric` dicts with integer `error_rate_bps`.
- **Core Unit 3 (`units/view_core`, TypeScript)**: pure Node.js native `.ts` view logic (`classifyHealth`, `buildServiceCards`, `summarizeDashboard`) consuming `ServiceMetric[]`.
- **Seam Dry-Run (1 real input end-to-end)**:
  - Input line: `"2026-04-10T12:00:00Z|ERROR|auth|503|1200"`
  - Rust `parse_log_line` -> `Ok(LogEntry { timestamp: "2026-04-10T12:00:00Z", level: "ERROR", service: "auth", status: 503, latency_ms: 1200 })`; `is_error_entry` -> `true`; `filter_valid_logs` -> `(vec![entry], 0)`
  - Python `compute_service_metrics([entry_dict])` -> `[{"service": "auth", "total": 1, "error_count": 1, "error_rate_bps": 10000, "p50_ms": 1200, "p95_ms": 1200}]`
  - TypeScript `classifyHealth(metric)` -> `"critical"`; `buildServiceCards([metric], true)` -> 1 card with `error_rate_pct: "100.00%"`; `summarizeDashboard([metric])` -> `overall_health: "critical"`.
  - Every function fits comfortably inside Zhiyi simplicity limits (Rust <=40 lines/<=10 branches, Python <=25 lines/<=6 branches, TS <=40 lines/<=10 branches).

## 4. Units
1. `parse_core` (lang: rust | deps: none): Pure Rust pipe-delimited log parser and error classifier
2. `metrics_core` (lang: python | deps: none): Pure Python nearest-rank percentile, service metrics, and latency spike detector
3. `view_core` (lang: typescript | deps: none): Pure TypeScript health classifier, service card builder, and dashboard summary
