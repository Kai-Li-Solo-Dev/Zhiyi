#!/usr/bin/env bash
# Re-run the whole log-pulse phase-1 benchmark for groups A, B and C.
# Needs: rustc, node 22+, python3 with pytest + hypothesis (pip install -e ".[dev]"), radon (pip install radon).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
A="$ROOT/examples/log-pulse"; B="$HERE/baseline-b"; C="$HERE/baseline-c"
MUT="$ROOT/benchmarks/sub-ledger-phase1/mutate.py"
T="$HERE/tests"

score() { echo "######## $1"; bash "$T/run_eval.sh" "$2" "$3" "$4" 2>&1 | grep -E "^==|^FAILED|hard:|policy\]|COMPILE"; }
score "A (Zhiyi)"        "$A/core/parse_core.rs"            "$A/core/metrics_core.py"             "$A/core/view_core.ts"
score "B (brief only)"   "$B/rust/parse_core/src/lib.rs"    "$B/python/metrics_core.py"           "$B/ts/view_core.ts"
score "C (brief + map)"  "$C/units/parse_core/src/lib.rs"   "$C/units/metrics_core/metrics_core.py" "$C/units/view_core/view_core.ts"

echo "######## Python metrics_core: complexity (radon) and mutation score with each group's own tests"
if command -v radon >/dev/null; then
  for g in "A:$A/core/metrics_core.py" "B:$B/python/metrics_core.py" "C:$C/units/metrics_core/metrics_core.py"; do
    echo "$g" | sed 's/:.*//' | tr '\n' ' '; radon cc -a "${g#*:}" | tail -1
  done
fi
echo "-- A (cases_*.json + test_log_pulse.py)"
(cd "$A" && python3 "$MUT" core/metrics_core.py . -- sh -c "python3 '$T/run_cases_generic.py' core/metrics_core.py units/metrics_core && python3 -m pytest -q -x -p no:cacheprovider test_log_pulse.py")
echo "-- B (python/tests)"
(cd "$B/python" && python3 "$MUT" metrics_core.py . -- python3 -m pytest -q -x -p no:cacheprovider tests)
echo "-- C (units/metrics_core/tests)"
(cd "$C/units/metrics_core" && python3 "$MUT" metrics_core.py . -- python3 -m pytest -q -x -p no:cacheprovider tests)
