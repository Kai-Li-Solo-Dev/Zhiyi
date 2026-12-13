# Benchmark: `mini-tokei` Phase 1 — Zhiyi vs. Plain Agent vs. Agent + Structure Map

> **English** | [繁體中文](README.zh-TW.md)

**Question**: Starting from the same mid-level request ("make a tool like tokei" plus the rules it must follow), does the full Zhiyi pipeline produce better code than an AI coding agent working alone?

Unlike [`log-pulse`](../log-pulse-phase1/), the request ([`prompt.md`](prompt.md)) does **not** fix function names, data shapes or every edge case. Each group had to design its own API.

## Groups

| | A — Zhiyi | B — Plain agent | C — Agent + structure map |
|---|---|---|---|
| Code | [`examples/mini-tokei/`](../../examples/mini-tokei/) | [`baseline-b/`](baseline-b/) | [`baseline-c/`](baseline-c/) |
| Input | `prompt.md` | `prompt.md` | `prompt.md` + A's [`structure_map.md`](../../examples/mini-tokei/structure_map.md) |
| Process | Full Zhiyi (structure-map → KP1 → KP4) | One fresh Claude agent | One fresh Claude agent, no KP pipeline |

B and C could not read Zhiyi files, the tests, or each other's work.

**Zhiyi version**: A was committed at 05:13 (UTC+8), **before** commit `fffdaec` added true AST complexity enforcement, the KP2b spec-contradiction check, and cost logging. This run measures Zhiyi **before** those fixes.

## How Scoring Works

Because each group chose its own API, the tests are **language-neutral JSON fixtures** plus a thin adapter per group ([`tests/adapters/adapter.py`](tests/adapters/adapter.py)). The adapter builds tiny Go / Rust / TypeScript harnesses that call each group's **own** functions; it only translates formats.

| Part | Fixtures | Where the expected answers come from |
|---|---|---|
| Go `.gitignore` filter | 215 scenarios, 1,167 file checks | **Real git** (`git status --ignored=matching`; a file is ignored if it or any parent is). 15 hand-written scenarios cover every rule in the request; 200 are random with a fixed seed. |
| Rust line counter | 30 cases + 2 `policy` | Hand-computed, then cross-checked against an independently written reference counter (identical). |
| TS aggregator | 27 scenarios, 81 checks (order, totals, share) | Computed directly. Share must be within ±1 basis point, since the request fixes neither rounding rule nor format. |

`policy` cases cover conventions the request does not fix (blank lines inside block comments, CRLF) and are not counted as bugs. The fixtures were checked against a deliberately naive `.gitignore` matcher, which fails 77 file checks — exactly on parent-directory exclusion, anchoring and `*` crossing `/`.

**Test integrity**: SHA-256 fingerprints of the fixtures, generators and checker were recorded at 05:18 (UTC+8), before any group's code was opened ([`tests/SHA256SUMS.original`](tests/SHA256SUMS.original)); all still match. The adapter was written afterwards, as it must be.

## Results

| | A — Zhiyi | B — Plain agent | C — Agent + map |
|---|---|---|---|
| `.gitignore` (1,167 checks vs. real git) | **1,167** | **1,167** | **1,167** |
| Line counter (30) | **30** | **30** | **30** |
| Aggregator (81) | **81** | **81** | **81** |
| Policy (2) | 1 | 2 | 2 |
| Max complexity — Go / Rust / TS (lizard) | 8 / **24** / 5 | 19 / 17 / 4 | 8 / 21 / 9 |
| Functions over 10 | 2 | 4 | 3 |
| Own tests | 31 cases across 9 functions + 1 Go test | Go 11, Rust 16, TS 8, e2e diff | Go 6, Rust 12, TS 10, e2e |
| Effort | Not recorded (built before cost logging) | ~79k tokens, 23 tool calls, ~4.6 min | ~75k tokens, 18 tool calls, ~3.6 min |

## Findings

**1. Correctness is a three-way tie — and these tests cannot tell the groups apart.** All three pass every hard check, including 1,167 `.gitignore` decisions against real git. That says the request was clear enough for any careful implementation; it does not say the groups are equally maintainable. A phase-2 change request is needed to separate them.

**2. A's own structure map contains a wrong dry-run that nothing caught.** It predicts `lines: 2, blanks: 0` for `"…; // ok\n/* /* nested */ */\n\n"`, next to an unfinished note: *"(wait: `str::lines()` drops trailing empty after final `\n`…)"*. All three implementations, A's included, return `lines: 3, blanks: 1`, which is correct. So A's code is right but its design document is wrong, and neither KP1 nor KP2b flagged it. Group C, which received that map, caught the error and corrected it in its tests.

**3. A's Rust counter exceeds Zhiyi's own limit again.** `classify_line` measures 24 (Rust cap: 10). This build predates the AST complexity enforcement in `fffdaec`, so it is a known, already-addressed gap. B and C are not bound by Zhiyi limits; both also have functions over 10.

**4. Differences are in scope, not correctness.** B and C both added `.gitignore` syntax the request did not ask for (`?`, `[...]`, `**`), which makes their Go code larger. A stayed closer to the requested scope.

**5. The structure map did not visibly help C.** C ≈ B on correctness; C's one clear contribution was catching the map's own error.

## What to Do Next

1. **Phase 2 is the real test.** Give all three the same change requests (for example: nested `.gitignore` files; a new language with `--` comments; `'...'` strings in Python) and measure lines touched, regressions against these fixtures, and cost. These fixtures become the regression suite.
2. **Re-run A after `fffdaec`** to see whether the new complexity check and spec-contradiction check change anything, with cost logged this time.
3. **Check structure-map dry-runs mechanically**: a dry-run value in `structure_map.md` could be executed against the built unit at KP4, and fail the build if it does not match.

## Limits

- One run per group (n = 1).
- A's cost and time were not recorded.
- No mutation testing (the AST mutator handles Python only).
- C's code was moved from `examples/mini-tokei/` to `baseline-c/` in this folder to avoid a confusing duplicate path; no file was changed.

## Re-run

```bash
pip install lizard   # optional, for complexity
bash benchmarks/mini-tokei-phase1/run.sh
```

Needs Go 1.22+, `rustc`, Node 22+ and git.
