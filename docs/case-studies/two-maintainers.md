# Two Maintainers, one human: Zhiyi dogfood runs on 2026-12-10

On the same afternoon, two AI Maintainers drove Zhiyi on two different jobs, with the same human (Kai) stopping
them. This page puts the two runs side by side. Each run has its own detailed, timestamped case study:

- **Claude Code** — rebuild `precheck_all`, the harness's most complex function (#30):
  [`examples/dogfood-precheck/CASE_STUDY.md`](../../examples/dogfood-precheck/CASE_STUDY.md)
- **Antigravity** — add a brownfield scope guard (`scope_core`, allow / forbid lists for edits in an existing
  codebase, PR #48): [`units/scope_core/CASE_STUDY.md`](../../units/scope_core/CASE_STUDY.md)

The two columns below use only verified logs and timelines from each run's own case study and `usage.jsonl`.

## Side by side

| | Claude Code run | Antigravity run |
|---|---|---|
| Job | rebuild an existing harness function; behavior may change on purpose | new feature for existing codebases |
| Time (UTC+8) | 15:49–20:10 | 15:59–17:18 |
| Units built by Zhiyi | 5 units, 40 functions | 1 unit, 8 functions, 132 cases (83 lines, all CCN ≤ 6) |
| Architect | Claude, subscription CLI (`mode = "command"`) | DeepSeek V4.1 Flash, API |
| Auditor (cold, KP2b) | local Gemma 4 12B + CPT LoRA | local Gemma 4 12B + CPT LoRA |
| Builder (blind, KP3) | Claude, subscription CLI (one call went to local Gemma E4B by a harness bug) | local Gemma 4 E4B + LoRA, DeepSeek fallback |
| First shortcut | wrote map, spec and golden cases in one go without discussing; then wanted to lock the old behavior as the proof | hand-wrote the feature, skipping KP1–KP4 |
| Kai's stop | "U should discuss with me before moving on" | "Well, that means u wrongly use it, why not try this new one function with proper process to make it?" |
| Before any code | ~10 direction changes from Kai; structure-map run twice, the second time need-first | structure-map caught 5 design bugs + 3 environment traps |
| KP1 caught | `acceptance.json` said `real_run` before anything was built | missing spec sections; `"delivered"` instead of `"actual"` |
| KP2b audit FLAGs | 3: an old Go alias-import bug copied into the spec; a C case shape; two readings of a spec sentence | 1: a `None` input the design would crash on |
| KP3 simplicity gate | blocked 2 times (paths 8 / 7, then 7 → all ≤ 6) | blocked 3 functions (17 / 8 / 7 → 5 / 4 / 6) |
| Harness problems found | 8 (6 fixed in their own PRs) | stale cases after re-running the Architect; small-model literal quirks |
| Pipeline cost shown | $0 — 51 of 64 calls ran on the Claude subscription, which command mode cannot meter | $0.0714 API across 29 calls / 218,712 tokens (Architect 1 call $0.0700; local 12B Auditor 7 calls $0.0000; local E4B Builder + DeepSeek fallback 21 calls $0.0014) |

## What both runs show

1. **Both Maintainers cut a corner first, and the human stop is what made it a real Zhiyi run.** Neither shortcut
   was caught by a keypoint; both were caught by Kai asking whether this was the proper way.
2. **Each layer catches a different kind of problem.** In both runs: structure-map before any code, KP1 on the
   Maintainer's own documents, the cold 12B audit on spec/design contradictions, the KP3 gate on complexity
   *after all tests passed*.
3. **Complexity is caught late.** In both runs the gate fired only at KP3 and the Architect had to redo the design
   (Zhiyi issue #51 → PR #52 now passes the measured numbers back to the Architect).
4. **Re-running the Architect can leave stale cases.** Antigravity reconciled them by hand; the Claude run deleted
   the generated design / cases / prompts before each full rebuild, as the README says ("delete the generated code,
   and rebuild").
5. **Zhiyi builds the pure core; the shell is still the Maintainer's.** Both runs hand-wrote the thin I/O shell and
   the integration tests, and copied the generated core in unchanged.

## Where they differ

- **Where the time went.** The Claude run spent most of its first hour arguing the map with Kai: what
  `precheck_all` stands for, why it grew, whether a "language card" survives ten languages. It ended with a rule
  that needs no language knowledge in the harness. The Antigravity run reached code sooner, and its structure-map
  pass found concrete design bugs.
- **Language details by real use.** The Claude run settled C and TypeScript details by counting real cases (1178 C,
  161 TypeScript through real `tsc`), after Kai: "look at those languages in real appliance situations".
- **Less-travelled paths find harness bugs.** The Claude run used a subscription CLI as Builder (`writer: config`
  did not exist yet) and sent precheck through the exam sandbox. That surfaced six harness bugs no earlier run
  had hit. The Antigravity run used the author's hybrid presets, where its `writer: gemma4` happened to match the
  default — the same `writer` bug was there, unseen.
- **Cost visibility.** API runs are measurable to the cent; subscription CLI runs are not, and a $0 line must say so.

## How the two runs met

- Antigravity fixed three harness bugs found by the Claude run while both were running: PR #52 (Architect prompt
  without impossible tool steps, KP3 passes measured complexity), PR #53 (build-unit stuck after a failed run),
  PR #57 (the "no input" design format).
- Together, the two runs also surfaced two harness improvements shipped the same evening: PR #54 (louder
  `[MAINTAINER CHECK]` handoffs at KP1, KP2b, and `AGENTS.md` to catch shortcuts earlier) and PR #55
  (`[models.gate]` so `zhiyi gate diff` can use a dedicated system-level auditor like Claude in read-only command
  mode).
- The Claude run stopped at each harness bug (its rule: no `zhiyi/` change inside the run) and waited for the fix
  PR to merge before going on; every fix was its own small PR.
- **Measured effect on `zhiyi/` itself (after PR #48 + PR #58 merged).** Two counters, because they differ a lot:
  - **ruff C901** (the counter Zhiyi's gates use): `precheck_all` **59 → 4**; highest function in `zhiyi/`
    **59 → 41** (now `parse_design_md`); functions over 10: **42 → 40**; over 20: **9 → 8**.
  - **lizard CCN**: highest **114 → 67**; average **8.50 → 7.58**.
  - All new core units (`scope_core` + the 5 `precheck` units) are at **≤ 6**.

## What Zhiyi did, and did not do

**The hard part was a design decision, and a person made it.** Splitting `precheck_all` into small functions is
an ordinary refactor; an engineer who reads the code could do it in an afternoon without Zhiyi. The real work in
the Claude run was deciding that *the harness should not hold language knowledge at all* (one narrow runner per
language instead). That came out of about ten stops by Kai before any model was called. No keypoint asked that
question. Kai supplied design judgment (what this function is for, where knowledge should live), not code.

**Without those stops, the first version would have kept the old shape.** The Maintainer's first plan was to lock
the old behavior in as the definition of done. That would have kept the language knowledge in the harness, ready
to grow the same way with the next language, and it would have kept a bug: the old precheck silently dropped
aliased Go imports, and no old case used one.

**What the pipeline added on top of the human:**
- the cold audit (KP2b) found three problems in the specs, including that old Go alias bug, from the documents
  alone;
- the simplicity gate (KP3) refused versions with 8 and 7 paths *after their tests passed*;
- neither the Builder nor the Maintainer could talk past those gates.

A CI complexity lint alone would also have blocked the 8-path version; what Zhiyi adds is the blind Builder, the
cold audit and the gates outside the Maintainer's control, together.

**The gates only check what they measure.** A green run means it passed these gates, not that nothing is wrong.
The eight harness bugs and the complexity left elsewhere in `zhiyi/` were invisible to them; they were found by
people and models reviewing each other's work.

**What it cost.** 15:49–20:10. Part of that went into eight harness bugs on paths no earlier run had used; each
was fixed in its own PR with a test, so the next run should not pay them again, but this run did.

**What this does not show.** One person, one afternoon, two Maintainers. It shows that with a human stopping the
Maintainer, this pipeline produced a low-complexity core, and that the gates do not catch a Maintainer skipping
the process. It does not show that other people get the same result, or that it is faster than doing it by hand.

**What is still open.** The rebuilt core stays small only where the gates apply. The rest of `zhiyi/` still has
40 functions over 10, and nothing yet stops a new one from being added (#30: complexity ratchet in CI).

## How to Use Zhiyi Well (Playbook from These Two Runs)

Two rules came out of both runs:

1. **Start from the need and real data, never from legacy code.**
   In `structure_map.md` and `spec.md`, state *what* the unit must do and the target language's real rules — never
   copy old implementation steps into `spec.md`. When refactoring existing behavior, check real inputs first (as in
   the 1,178 C cases and 161 TypeScript cases run through real `tsc`). Do not treat "same as the old code" as
   done: here it would have kept an old bug and the old shape.
2. **Press stop the moment an AI Maintainer cuts a corner.**
   Both Claude Code (rushing past `structure-map` without discussion) and Antigravity (hand-writing `scope.py`
   instead of running KP1–KP4) tried to take shortcuts. Keypoints catch format, spec/design drift, and complexity;
   **only the human catches a Maintainer skipping the conversation or the pipeline**.
### Operating notes from these two runs

Practical details from these runs, not rules tested beyond them.

- **Shell outside, core inside.** Both runs kept the thin I/O shell outside KP1–KP4 (guarded by `zhiyi scope`
  and `product_guard`) and ran KP1–KP4 on the pure core with cheap APIs or local GPUs (DeepSeek / local 12B /
  E4B). Later that night, the stateless read-only `[models.gate]` check was tested on `parse_structure_map`
  (CC 30 → 1, PR #84): all 235 tests and the cold 12B audit were green, yet the diff gate caught a real
  behavioral drift by comparing old vs. new regexes — `UNIT_ROW_RE` had made the leading list marker optional,
  letting prose lines parse as units. It was fixed upstream (`architect --only parse_unit_line`), re-audited,
  and shipped (formalized as `zhiyi gate map` + `zhiyi gate diff` in PR #85).
- **Clear stale generated files before re-running the Architect.** Delete old `design.md` / `cases_*.json` /
  `prompt_*.txt` so stale cases cannot drift from the new design. The general rule is in the README: fix
  upstream, never patch generated code.
- **For harness contributors: keep harness fixes out of the product run.** When a tool bug appears mid-run, stop,
  fix it in its own small PR with a regression test (PRs #49, #52, #53, #57), merge, then resume.
