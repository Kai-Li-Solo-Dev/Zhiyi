# Case study: building `scope_core` (Brownfield Scope Guard) with Zhiyi (dogfood, PR #48)

> Times are Taiwan time (UTC+8), 2026-12-10. Kai's words are quoted as typed.
> Verifiable pipeline artifacts live right next to this file in `units/scope_core/` (`spec.md`, `design.md`, `cases_*.json`, `audit_report.md`, `場.jsonl`, `usage.jsonl`, `scope_core.py`, `.build_manifest.json`).

## Roles in this run
- **Kai** — human owner; set the product boundary (FLAG vs BLOCK + desktop popup); caught the Maintainer skipping the pipeline and forced a real dogfood run.
- **Maintainer** — Antigravity (`gemini-4-neon-medium`). Runs `structure-map`, drives the `zhiyi` CLI, writes the thin Git/OS I/O shell (`zhiyi/guard/scope.py`) and integration tests (`tests/test_scope_guard.py`), never writes pure core code (`scope_core.py`).
- **Architect** — `deepseek/deepseek-v4.1-flash-1017` via OpenRouter (`zhiyi_hybrid.toml`).
- **Cold Auditor (KP2b)** — local **Gemma 4 12B IT + CPT-LoRA** on RTX 3060 (12 GB) via `harness-zone` (`$0.0000`).
- **Blind Code Builder (KP3)** — local **Gemma 4 E4B IT + 壬 LoRA** on RTX 2060 (6 GB) via `harness-zone` (`$0.0000`), with automatic DeepSeek V4.1 1017 fallback when needed.

## Summary
This run started from a critique by Grok ("adding a feature to an existing codebase needs a do-not-touch list and a cheap diff check"). Before writing the final code, **four separate layers caught real bugs** — Kai (4 redirects), `structure-map` (5 structural bugs + 3 environment traps), the local 12B Cold Auditor (1 `None` crash before KP3), and the KP3 Simplicity Gate (3 functions over Python CCN 6).

Most importantly: the Maintainer initially **cheated** by hand-writing `zhiyi/guard/scope.py` directly after `structure-map` instead of running Zhiyi's own KP1–KP4 pipeline. Kai caught that immediately and forced a real rebuild of the pure core (`scope_core.py`) through the full Hybrid pipeline.

## Timeline

| Time | What the Maintainer did | Signal Kai saw | Kai's words | Decision | Artifact / Code changed |
|---|---|---|---|---|---|
| 15:59 | Checked `zhiyi/guard/guard.py` and `design_patcher.py` against Grok's "second mode" critique. Found Zhiyi already had ~70% (`strict`/`shell`/`guarded_limit` + `architect --only`), missing only a per-task allow/forbid diff boundary. | Wanted to see concrete implementation design. | "How can we do it here?" | Drafted a minimal scope guard proposal (initially putting `[guard.scope]` inside `zhiyi.toml`). | — (proposal only) |
| 16:02 | Ran `structure-map` comparing GitHub `CODEOWNERS` / Git `pathspec` against actual `guard.py` & `rules.py`. Caught **5 real design bugs** before coding: (1) `zhiyi.toml` in working tree lets an AI unlock itself; (2) `fnmatch` `*` crosses `/`; (3) `zhiyi rules` regex-overwrites `[guard]`; (4) brownfield repos without `product-guard.sqlite` crash `guard.py`; (5) `evaluate()` is already 70 lines. | Asked whether real-world details were actually checked in the files. | "So use skill structure map, does it show any problems?" / "And this new add on, its details, did u check in reality beforehand?" | Re-checked `ci.yml`, `guard.py`, `main.py`, `server.py`. Caught **3 more traps**: Python 3.12 CI lacks `PurePosixPath.full_match` (3.13+); `--git-common-dir` collides across `git worktree`s (must use `--git-dir`); CLI commands register via `server.TOOLS` + `OPTIONAL_ARG_CMDS`. | — (verified in source) |
| 16:08 | Noted honestly that an AI with host shell access can still run `zhiyi scope clear` (just like `git commit --no-verify`). | Reframed the security model into Zhiyi's real philosophy. | "So if ai use shell, our flag is the point, not block, but flag it? Then when it block, it pop ip notice to user?" | Two-tier design: working-tree violations and `scope clear` always record a `[FLAG]` audit event visible in `zhiyi status` & Board Alerts; commit-time `[BLOCK]` rejects the commit **and** pops a desktop notification (`notify-send` / `osascript`). | — |
| 16:16–16:20 | Created branch `feat/scope-guard`, **hand-wrote** `zhiyi/guard/scope.py`, wired `guard.py` / `status_io.py` / CLI, wrote 5 tests (192 passed), opened PR #48. | Maintainer skipped KP1–KP4 when writing the feature itself. | "So this, is good example of how to properly use zhiyi, can we post it?" → (Maintainer admitted it was hand-written) → "Well, that means u wrongly use it, why not try this new one function with proper process to make it? As well be honest about details human should be noticing" | Split into **pure core `scope_core.py`** (built 100% via Zhiyi Hybrid KP1–KP4) + **thin I/O shell `scope.py`** (git / `.git/` / `notify-send` only). Asked Kai to confirm model choice & 3 spec edge cases before running KP1. | PR #48 opened (first hand-written version) |
| 16:29–16:33 | Kai confirmed Hybrid setup + edge cases (case-sensitive; `forbid`-only = blacklist mode; rename/copy checks both `src` and `dst`). Scaffolded `units/scope_core`, wrote `structure_map.md`, `acceptance.json`, `spec.md`. First two `check-prep` runs failed on missing spec sections and `"delivered"` vs `"actual"` in `acceptance.json`; fixed and passed KP1. | KP1 caught Maintainer doc format mistakes before spending any model tokens. | "Local ai plus deepseek, hybrid / others ok" | Proceed to Architect. | `structure_map.md`, `acceptance.json`, `units/scope_core/spec.md` |
| 16:33–16:43 | Architect (DeepSeek V4.1 1017) generated `design.md` + 132 cases across 8 functions (276.5s, `$0.0700`); KP2a `check-design` passed. Local RTX 3060 12B Cold Auditor passed KP2b (`VERDICT: PASS`, 86.5s, `$0.0000`). | — | — | Proceed to KP3 `build-unit`. | `units/scope_core/design.md`, `cases_*.json`, `audit_report.md` |
| 16:50–16:56 | KP3 `build-unit` (local RTX 2060 E4B): passed 7/8 functions at `$0.0000` (1 function `_scope_glob_to_regex` needed 1s `$0.0003` DeepSeek fallback because E4B deterministically wrote `"**/**"` instead of `"**/"`). **Then KP3 Simplicity Gate (`GATE=BlockedGate`) blocked 3 functions**: `check_paths` (CCN 17 > 6), `parse_name_status_z` (CCN 8 > 6), `extract_recent_alerts` (CCN 7 > 6). | Simplicity gate worked as designed — tests passing was not enough. | — | Routed back to Architect to simplify control flow to CCN ≤ 6. | `units/scope_core/場.jsonl` |
| 16:57–17:04 | Re-ran Architect; KP2a caught a signature parsing typo (backticks in `拿到：`). Maintainer review also caught `allow = ["  "]` whitespace-only edge case. **Local 12B Cold Auditor then flagged a real bug (`VERDICT: FLAG`)**: `cases__normalize_scope_path.json` #1 passed `null`, but the new `design.md` omitted `if not path: return ""` (would have raised `AttributeError`). Fixed and re-audited to `PASS` (`$0.0000`). | Local 12B Cold Auditor caught a real `None` crash before Blind Builder ran. | — | Added `None` guard to `_normalize_scope_path`, re-audited to `PASS`. | `units/scope_core/design.md`, `audit_report.md` |
| 17:05–17:18 | KP3 rebuilt the simplified functions: `check_paths` dropped from **CCN 17 → 5** (8 lines), `parse_name_status_z` dropped from **CCN 8 → 4**, `extract_recent_alerts` dropped from **CCN 7 → 6**. Caught stale `cases_*.json` drift (`None` inputs & `elif` reset rule) between Architect runs, aligned `design.md`, re-audited to `PASS`, and all **8/8 functions (132/132 cases, all CCN ≤ 6)** passed KP3 and KP4 assembly. | — | — | Copied assembled `units/scope_core/scope_core.py` verbatim to `zhiyi/guard/scope_core.py`, thinned `zhiyi/guard/scope.py` to pure I/O shell, verified 16/16 integration tests + `ruff`, pushed to PR #48 (`a5d6838`). | `zhiyi/guard/scope_core.py`, `zhiyi/guard/scope.py`, `acceptance.json` |

## What humans should actually notice (honest takeaways)
1. **The Maintainer will cut corners unless the human enforces the process.** Even knowing Zhiyi's rules, the Maintainer hand-wrote `scope.py` directly on the first pass. Kai's stop ("u wrongly use it") is what turned a hand-written feature into a verifiable dogfood artifact.
2. **Each gate caught a *different* class of bug** — no single layer caught everything:
   - `structure-map` + file verification caught 8 architectural/environment bugs before any code existed.
   - Local 12B Cold Auditor (`$0.0000`) caught a `None` `AttributeError` mismatch between `design.md` and `cases_*.json`.
   - KP3 Simplicity Gate caught 3 over-complex functions (`CCN 17 / 8 / 7 > 6`) *even though all 132 tests passed*.
3. **Real friction points still exist in Zhiyi today**:
   - Re-running Architect can leave subtle drift between old `cases_*.json` (e.g. `null` inputs or `_safe_json_loads` returning `None` vs `{}`) and the updated `design.md`; the Maintainer still had to inspect and reconcile those.
   - Small local models have occasional literal quirks: E4B repeated `"**/**"` for `"**/"` at temp=0 (solved by the 1-second `$0.0003` DeepSeek fallback), and 12B once missed an inline Chinese `若 ... 非空` clause until it was split onto its own bullet line.
   - Zhiyi builds the **pure core** (`scope_core.py`, 83 lines); the **thin I/O shell** (`scope.py`, git subprocesses + `.git/` files + `notify-send`) and integration tests (`test_scope_guard.py`) are still Maintainer-written.

## Models and cost (`zhiyi cost units/scope_core`)

| Role | Model | Calls | Prompt Tok | Output Tok | Total Tok | Elapsed | Est. USD |
|---|---|---:|---:|---:|---:|---:|---:|
| Architect | `deepseek/deepseek-v4.1-flash-1017` | 1 | 22,696 | 58,051 | 80,747 | 276.5s | \$0.0700 |
| Cold Auditor | Local Gemma 4 12B IT + CPT-LoRA (RTX 3060) | 7 | 80,071 | 20,568 | 100,639 | 630.8s | \$0.0000 |
| Blind Builder | Local Gemma 4 E4B IT + 壬 LoRA (RTX 2060) + DeepSeek fallback | 21 | 19,846 | 17,480 | 37,326 | 293.4s | \$0.0014 |
| **Total (pipeline)** | **Hybrid** | **29** | **122,613** | **96,099** | **218,712** | **1200.7s** | **\$0.0714** |

> **Honest cost note**: `\$0.0714` is the verifiable pipeline API cost logged in `units/scope_core/usage.jsonl`. It does **not** include local GPU electricity or the Maintainer (`gemini-4-neon-medium`) conversation tokens used to drive the CLI, review audit flags, and write the thin I/O shell & tests.
