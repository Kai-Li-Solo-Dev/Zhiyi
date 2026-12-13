# Origin Story: The 448-Line Function I Could No Longer Steer

> **English** | [繁體中文](origin-story.zh-TW.md)

I started learning programming in September 2026 and built my first harness (`judge` v0) with commercial AI coding assistants and no structural gates.

It worked at first. Then each feature request stacked one more branch, one more fallback, and one more special case onto the existing code. Nothing broke all at once — until basic functions stopped working reliably and I could no longer read, steer, or safely change what the AI had built.

When I finally ran a cyclomatic-complexity scan on that predecessor harness, the scar was obvious:

- **One single function** (`stage_run.py::ask_bolt_tools`): **448 lines**, **cyclomatic complexity 274**.
- **The whole predecessor harness**: 178 Python files, 22,371 non-empty lines, **267 functions over CC 10** (20% of all functions).

By that point, neither I nor the AI could touch it without breaking something else. That is what "AI expansion" looks like in practice.

## What Zhiyi Is

Zhiyi is the mechanical ban on that shape, applied to product units:

1. **The map is the source of truth; generated unit code is disposable.** When the structure drifts, fix `structure_map.md` / `spec.md`, throw the generated unit away, and rebuild instead of patching a 448-line function.
2. **Complexity is enforced by code, not prompts.** Mechanical gates (`check-design`, `compare-save`, `build-unit`, `build`) reject oversized functions before they land.
3. **Reading, auditing, and writing are separated.** A cold Auditor with zero chat history checks for spec contradictions; a blind Builder writes one function at a time without seeing the test cases.
4. **The human stays the stop button.** Zhiyi surfaces drift signals early enough for a human to press stop before a CC-274 function forms.

For controlled, same-task evidence (including runs where Zhiyi lost), see [`benchmarks/`](../benchmarks/).

## Honest Status: The Harness Itself, Measured

When this page was first written, Zhiyi's own code (then under `tools/`) had
**not** passed through its own gate: about 12,169 non-empty lines in 56 Python
files, 110 functions over CC 10 (22%), and the worst function was
`precheck_all` (225 lines). Those figures came from an earlier counter and are
kept here as the starting point.

Since then:

- **The package refactor is done** ([Issue #15](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/15)):
  `tools/` became the `zhiyi/` package with a standard entry point and tests
  in `tests/`.
- **`precheck_all`, `parse_structure_map`, `parse_design_md`, `scope_core` and `gate_core` were rebuilt through Zhiyi's own KP1–KP4 pipeline**
  ([`examples/dogfood-precheck/`](../examples/dogfood-precheck/), [`examples/dogfood-parse-map/`](../examples/dogfood-parse-map/), PR #107, PR #108). By ruff C901, all three core functions over 30 (`precheck_all` 59, `parse_design_md` 41, `parse_structure_map` 30) are gone.
- **A CI complexity ratchet is active** (`scripts/complexity_ratchet.py`): no new function may exceed CC 10, and no existing function may grow more complex than its committed baseline.

Measured with ruff C901 on `zhiyi/` today (2026-12-12): 12,234 non-empty
lines in 69 Python files, 583 functions, **38 over CC 10** (6.5%), 5 over CC 20,
**0 over CC 30**. The highest remaining are `build_product_facts` (26),
`run_build` (24), `parse_words_md` (22), `run_direct` (22) and `grade_response` (21).

We stopped splitting there on purpose ([Issue #30](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/30)
closed). Zhiyi's own rule is 20% load-bearing pure core through KP1–KP4 and 80%
thin orchestration/support kept manageable. The remaining functions are mostly
linear CLI/orchestration shells or stable helper scripts; the CI ratchet keeps
them from ever getting worse, and they will be split opportunistically when
touched for real work rather than rewritten purely for a metric.
