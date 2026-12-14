# Benchmark: `Zhiyimap` — Zhiyi Lightweight Mode vs. Three Single Agents Given the Same Map

> **English** | [繁體中文](README.zh-TW.md)

**Question**: [Zhiyimap](https://github.com/Kai-Li-Solo-Dev/Zhiyimap) (`v2.0.0`) was built with Zhiyi from one structure map and one governing principle. How much of the result comes from the map and the principle, and how much from Zhiyi's gates?

Zhiyimap is a zero-LLM Python CLI that maps a repository before work starts. It scans the repo into a catalog of facts, lets an agent pull only the slices it needs, and checks the agent's report against the catalog afterwards.

## How Zhiyimap was built

- **Mode**: lightweight mode, all-cloud, Gemini on every role. $0 pipeline API; about 1% of the weekly plan limit.
- **Structure**: 10 pure stdlib units under `units/` (no I/O, complexity cap CC ≤ 10), each through Architect → cold Auditor (KP2) → blind Builder (KP3), then joined by one thin CLI shell, `intake.py`. The shell is not gated.
- **Governing principle**, named before building, in three stages:
  1. **Deterministic extraction** (code, no LLM): full scan, 5-state path scope, cross-source reconciliation, fingerprinted `fact_id`s, and `unknown` for anything it cannot parse.
  2. **Selective reasoning** (AI, through swappable skills): the agent pulls 2–5 slices with `list`, `get` and `importers` instead of reading whole files.
  3. **Deterministic verification** (code, no LLM): `verify-report` fails if the report cites a `fact_id` that does not exist.
- **Map**: [`structure_map.md`](structure_map.md) (v0.4, mostly in Chinese). §0 lists the needs; §0b is the rule for deciding what the system does and what the AI does.

### Calibration on real repos (v1.0 → v2.0)

After v1.0, Zhiyimap was run on five real repos (Zhiyi, Aider, SWE-agent, browser-use, Celery). Each noisy result changed a rule in a unit:

| Problem found | Rule changed | Effect |
|---|---|---|
| `.hypothesis`, `.jsonl`, `.mmd`, `.traj` filled `unknown` on Zhiyi | Explicit code/script suffix table, `#!` shebang detection, ignore `.hypothesis` | Zhiyi `core_unknowns` 278 → 8 |
| Blank `KEY=` in `.env.example` gave false `""` vs. `None` conflicts | Blank keys in `.env.example` / `.sample` / `.template` mean "unset" | False conflicts gone |
| Bash local variables and bare `$VAR` gave false env conflicts on SWE-agent | Ignore script-local variables; bare `$VAR` means "unset" | The real `WEB_BROWSER_PORT` mismatch (`19321` vs. `8009`) left on its own |
| PEP 735 `[dependency-groups]` missed on browser-use | `build_ci_core` reads `[dependency-groups]` | `build_ci.drift` 2 → 0 |
| `__main__.py` and modules imported by core flagged as unreferenced | Exempt `__main__.py`; pass `core_imported_modules` | Unreferenced: SWE-agent 26 → 3, browser-use 8 → 2 |
| One audit skill wasted queries on architecture overviews | Split into `SKILL_REPORT.md` (overview) and `SKILL_TASK.md` (PR or bug); `verify-report` checks only for invented IDs by default | browser-use 35 → 18 queries (75 citations, 0 invented); Celery 24 queries (129 citations, 0 invented) |

Three of these five repos are the ones used for scoring below.

## Groups

| | A — Zhiyi | B — Plain v1.0 | C — Plain v2.0 | D — Fair Plain v2.0 |
|---|---|---|---|---|
| Code | [Zhiyimap](https://github.com/Kai-Li-Solo-Dev/Zhiyimap) `v2.0.0` | Not kept | Not kept | Not kept |
| Input | `structure_map.md`, then calibration on real repos | `structure_map.md` only | `structure_map.md` + a checklist of every v2.0 feature | `structure_map.md` + explicit v2.0 schema rules (one import fact per module, a strict rule for `status="conflict"`, cross-source port mismatch detection) + the three-stage principle |
| Process | Lightweight Zhiyi pipeline, Gemini on every role | One fresh Gemini sub-agent | One fresh Gemini sub-agent | One fresh Gemini sub-agent |

B, C and D each worked in their own directory. None could read Zhiyimap's code or tests, and none had a complexity cap.

- **A vs. B**: what does Zhiyi add on top of the map?
- **C and D**: what is left once the agent also gets the v2.0 requirements, and then the rules and the principle?

## How measuring works

- **Code structure**: [`measure_compare.py`](measure_compare.py) parses every group's Python with `ast` and counts lines, functions and cyclomatic complexity (CC). Its CC counter is close to Zhiyi's gate but not the same; the differences are listed at the top of the script.
- **Tests**: each group's own tests, run by that group. There is no shared test suite, unlike the other benchmarks here.
- **Real repos**: the same script runs `intake.py scan` from each group on SWE-agent, browser-use and Celery (463 `.py` files), and counts catalog size, facts, `core` conflicts, `env` conflicts and unreferenced modules.
- **Known answers**: one real env conflict in SWE-agent (`WEB_BROWSER_PORT`), one complexity hotspot in browser-use (`stats.py`), and whether `importers` works.

## Results

### Code structure

| | A — Zhiyi | B — Plain v1.0 | C — Plain v2.0 | D — Fair Plain v2.0 |
|---|---:|---:|---:|---:|
| Product lines / non-blank non-comment lines | 4,742 / 4,068 | 2,433 / 2,063 | 2,978 / 2,500 | 2,932 / 2,513 |
| Product functions | 257 | 52 | 74 | 95 |
| Highest CC | 9 in the 10 units; 50 in the shell (`_scan_repo`) | 41 | 32 | 29 |
| Functions over CC 10 | 1 / 257 (0.4%), the shell | 21 / 52 (40%) | 26 / 74 (35%) | 18 / 95 (19%) |
| Own test files / passing tests | 10 / 908 (0.89 s) | 5 / 27 | 3 / 18 | 2 / 18 |
| Test non-blank non-comment lines | 5,756 | 426 | 464 | 390 |

### Real repos

| Repo · group | Scan time | Catalog / facts | `core` conflicts | `env` conflicts | Unreferenced | Known answer |
|---|---:|---:|---:|---:|---:|---|
| SWE-agent · A | 0.46 s | 718 KB / 544 | 12 | 12 | 3 | Found `WEB_BROWSER_PORT` |
| SWE-agent · B | 0.64 s | 381 KB / 381 | 0 | 0 | 28 | Missed `WEB_BROWSER_PORT` |
| SWE-agent · C | 0.32 s | 885 KB / 1,083 | 62 | 4 | 8 | Found `WEB_BROWSER_PORT` |
| SWE-agent · D | 0.28 s | 373 KB / 393 | 1 | 0 | 4 | Missed `WEB_BROWSER_PORT` |
| browser-use · A | 0.68 s | 773 KB / 488 | 16 | 16 | 2 | Found `stats.py`; `ci_drift=0` |
| browser-use · B | 0.78 s | 796 KB / 752 | 2 | 2 | 6 | Found `stats.py` |
| browser-use · C | 0.95 s | 2,290 KB / 2,604 | 40 | 5 | 2 | Found `stats.py` |
| browser-use · D | 0.81 s | 693 KB / 537 | 2 | 2 | 3 | Found `stats.py`; `ci_drift=0` |
| Celery · A | 1.74 s | 1,617 KB / 1,164 | 12 | 8 | 6 | `importers` works |
| Celery · B | 1.94 s | 2,083 KB / 1,543 | 0 | 0 | 34 | No `importers` |
| Celery · C | 2.32 s | 4,407 KB / 4,995 | 166 | 1 | 19 | `importers` works |
| Celery · D | 2.15 s | 1,309 KB / 1,293 | 0 | 0 | 16 | `importers` works |

Only one conflict per repo has a known answer. The other conflict counts were not checked one by one, so a higher count is not by itself better or worse.

## Findings

**1. The complexity cap held only where it was applied.** All 10 gated units stayed at CC ≤ 9. The CLI shell, written outside the gate, reached CC 50 in `_scan_repo`, higher than any function in B, C or D. Gates hold where you put them, and nowhere else.

**2. Explicit rules fixed noise; they did not fix the miss.** C wrote one fact per `import` statement (3,803 import facts on Celery, 4.4 MB) and marked 165 cross-category observations (`reconcile.core_gaps`) as `status="conflict"`. D, given rules against both, dropped to 1.3 MB and 0 such false conflicts on Celery. D was also told to detect cross-source port mismatches, yet it reported 0 env conflicts on SWE-agent and Celery and missed `WEB_BROWSER_PORT`. All 18 of its own tests passed. When the same agent writes the code and the tests, the tests check what the agent thought of, not what it missed.

**3. The catalog pattern still worked for a targeted bug hunt on C's noisy output.** A fresh agent got Celery PR #10970 (short-lived threads colliding on RPC reply queues) and only C's catalog (4.4 MB, 166 conflicts). It found the cause (`Celery.thread_oid`: `oid_from` → `uuid()`) after 7 catalog queries (56–68 ms each), opening 2 of 463 files. A also localized it to 2 files. C's text output left out symbol names, so the agent had to use `--json` with `grep`; `--path` filtered out the false conflicts and import edges. A single-agent build hurts more on whole-repo audits, where `--path` cannot filter the noise and missed conflicts stay missed.

**4. A small change on C grew complexity in every function it touched.** Two v2.1 change requests were applied to a copy of C: parse extensionless Python scripts with `#!` through `ast`, and track `from pkg import submod` in `importers`. That was 59 net product lines. The 18 old tests stayed green and 4 new ones passed (22/22, 0.12 s). All three modified functions were already over CC 10, and together they gained 21:

| Function | CC before → after |
|---|---|
| `intake_tool/io_shell.py::scan_repository` | 34 → 36 |
| `intake_tool/python_ast.py::find_importers` | 15 → 25 |
| `intake_tool/python_ast.py::_extract_imports_with_context._walk` | 15 → 24 |

No tests failed, so nothing flagged this. A per-unit cap is what would have stopped it.

**5. The map and the principle carried a large part of the result.** B, C and D all built a working scanner from the map alone, and with the principle, D's catalog was the smallest on all three repos. What they lacked was mostly in edge cases: the cross-source env conflicts that a cold audit and blind tests are there to catch. How large a part, in numbers, this run cannot say.

## Limits

- One run per group (n = 1).
- **A was calibrated on three of the scoring repos.** `WEB_BROWSER_PORT` was found and the env rules tuned during A's calibration on SWE-agent; B, C and D never saw those repos before scoring. The real-repo table is a check on known cases, not a blind test.
- All four groups used Gemini, so the model is the same; what differs is the pipeline and the input.
- B, C and D ran as sub-agents. Their prompts and code were not kept, so they cannot be re-run from this folder; their inputs are described under Groups.
- No shared test suite: test counts are each group's own and measure how much each group tested, not how correct it is. A's 908 tests include many repetitive defensive checks; where the returns stop is not measured.
- Conflict counts have one known answer per repo. Precision was not measured.
- A's run in finding 3 is not recorded here.
- B, C and D had no CC cap, so part of the size gap is by design. A is about 1.6–2× their size because the cap split the logic into 257 small functions. Whether that is easier to maintain over months is not known.
- The human was in the loop for A's calibration; B, C and D had none.

## Re-run

```bash
python3 benchmarks/zhiyimap-phase1/measure_compare.py \
    --impl "Zhiyimap:/path/to/zhiyimap" --impl "Plain:/path/to/plain" \
    --repo "SWE-agent:/path/to/SWE-agent" --repo "browser-use:/path/to/browser-use" \
    --repo "Celery:/path/to/celery"
```

Each `--impl` directory needs an `intake.py` that accepts `scan <repo> --out <file>`.
