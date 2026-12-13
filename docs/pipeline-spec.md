# Zhiyi 4-Keypoint Pipeline Specification (`KP1 -> KP4`)

> **English** | [繁體中文](pipeline-spec.zh-TW.md)

Zhiyi enforces **only four deterministic keypoints** at role boundaries and
leaves everything between keypoints free.

Who reads this: the agent building a unit, before it starts; anyone changing
Zhiyi itself, before adding anything. The original Chinese working notes
(2026-11 to 12) are kept in [`judge1.0/做一支py.md`](../judge1.0/做一支py.md).

File names: every file has an English and a Chinese name, and both are
accepted (`structure_map.md` / `結構圖.md`, `acceptance.json` / `產品驗收.json`,
`spec.md` / `原話.md`, `design.md` / `設計.md`, `mode.txt` / `模式.txt`). This
page uses the English names. Which model fills each role is set per slot in
`zhiyi.toml`; see [`models.md`](models.md).

## The Law

> The number of functions is fixed: no splitting, no adding. A function that
> gets stuck or goes over the complexity limit means its data representation
> is not basic enough. Go back and redefine what it receives, what it returns,
> and its data representation. Do not split the function.

`check-design` enforces this with a function-list lock: once a unit's function
list is recorded, any rename, addition or removal is blocked and this rule is
printed.

## Complexity & Readability Targets

Zhiyi enforces per-function simplicity limits in code (`zhiyi/metrics/complexity.py`) across all five supported unit languages:

| Language | Build Gate: Max Cyclomatic Paths | Max Nesting Depth | Max Non-Empty Lines / Function | Measurement |
|---|---:|---:|---:|---|
| **Python** | `6` | `3` | `25` | Python AST (`ast_cyclomatic_complexity`, matching `radon` / `ruff C901`) |
| **Rust** | `10` | `3` | `40` | `measure_rust` (formatted via `rustfmt` when available) |
| **C** | `10` | `3` | `40` | `measure_c` |
| **Go** | `10` | `3` | `40` | `measure_go` |
| **TypeScript** | `10` | `3` | `40` | `measure_ts` |

*(Optional pre-build `compare-save` drafts use a slightly tighter ceiling — `8 / 3 / 35` for Rust, C, Go, and TypeScript — so the blind Builder has headroom to stay within the final `10 / 3 / 40` gate.)*

## The Four Keypoints

### KP1 — Human ↔ Maintainer (`zhiyi check-prep <unit_dir>`)

- **One real case first.** Before cutting units, the Maintainer picks one real
  piece of work that separates different readings of the request, and writes
  in section 3 of `structure_map.md`: what comes in, who gets which result,
  and what they can do next without redoing a judgment. If the next hand would
  still have to redo the judgment, fix the delivered result first. If the
  request still allows two readings that change the product's result, give
  both results to the human to choose before going on.
- **Fixing an existing flow:** replay the case that went wrong before, from its
  original input to the next hand, and compare with the known product answer.
  If the old wrong behavior still passes this case, pick a case that tells
  them apart. If the delivered result is still wrong, stop at the Maintainer.
- Carry the same case across unit seams. When an external program is needed,
  the unit that actually calls it verifies it with the real program during
  integration acceptance.
- The Maintainer writes a standard `structure_map.md` (Core cut from Add-ons;
  every unit simple, with one clear purpose; acyclic unit DAG), and puts
  `spec.md` (Goal, numbered Requirements, Scope & Boundaries), `mode.txt` and
  `外面/` in the unit folder.
- **`acceptance.json`** sits next to the structure map and is shared by its
  units. Example:
  `{"案例":"M18／店家出貨單","方式":"實跑","預期":{"品名":"雞腿"},"交付":{"品名":"妳送"}}`.
  `預期` (expected) comes from the product answer; `交付` (delivered) from
  what the next hand really received. Every expected field is compared; a
  missing field counts as a difference. Read the real output of old code even
  when it exits 0.
  - No implementation yet: record a paper walkthrough with `"方式":"紙上"`;
    passing only means design may start.
  - Ambiguous: `{"案例":"…","待決結果":["first reading","second reading"]}`
    (`pending_decision`).
  - When the product, requirements or design change, replay and update the
    report first. Replace the file in one write; a failed run must leave its
    error or missing-field result.
- **Gate:** delivered ≠ expected, a missing delivery or no report → back to the
  Maintainer. A pending decision → to the human. Only when the case matches
  and preparation is complete does the Architect start.

### KP2 — Architect → Code Builder (`zhiyi architect`, `zhiyi check-design`, `zhiyi audit`)

- **The Maintainer never hand-writes `design.md` or `cases_*.json`.** It hands
  the unit to the Architect slot (`zhiyi architect <unit_dir>`) and records the
  Architect stage's time and cost.
- Between gates the Architect is free: shared types (`import.txt` /
  `型別.rs` / `型別.h`), a standard `design.md`, `cases_<fn>.json`. Use
  `zhiyi compare-save` to compare two drafts only when unsure about a complex
  function's structure. For small fixes to an existing unit, use
  `--only fn1,fn2` so stable functions are not rewritten.
- **System helper:** `zhiyi scaffold-prompts <unit_dir>` fills in standard
  `prompt_<fn>.txt` cards from `design.md`, without overwriting unchanged
  functions.
- **KP2a (`check-design`), hard gate:** checks only what this role must
  deliver: the Law (function-list lock), requirement coverage, no references
  to private helpers that do not exist, `compare` records within limits, the
  `cases_*.json` contract, and the empty-shell precheck. It does not police the
  wording of prose.
- **KP2b (`audit`), semantic review:** a cold, read-only audit of
  `structure_map.md` + `spec.md` + `design.md` with zero conversation history.
  It looks for spec drift, redundancy, logic gaps and missing counterexamples,
  emits `VERDICT: PASS` or `VERDICT: FLAG`, and writes `審查報告.md`.

### KP3 — Blind Code Builder (`zhiyi build-unit <unit_dir>`)

- Implements **one function at a time** from its `prompt_<fn>.txt` card, and
  only functions that changed, failed or went over the limit.
- **Blind to `cases_*.json`**, **zero tool-use loop**. Each function is tested
  against its cases and the complexity limits.
- **Fail-stop, no retry loops.** On the first failure or limit breach, stop.
  Use the diagnosis to find whether the Maintainer did not cut the unit simple
  enough or the Architect's design missed it. Never grind through retries with
  an outer script.

### KP4 — Report, Assembly & Product Guard (`zhiyi py`, `zhiyi build`, `product_guard`)

- `zhiyi py <unit_dir>` lists, per function,
  `[compare 對照] estimate → actual | Δ` with drift warnings, so the human and
  the Maintainer can improve `compare` and the standard prompts.
- When everything passes within limits, `zhiyi build` assembles the product
  module, verifies all unit tests together, and writes `.build_manifest.json`
  hashes.
- **Closing a unit, the Maintainer reports these four together:**
  1. the `zhiyi py` report and complexity scores;
  2. where the built and wired code actually is;
  3. how it was tested for real, and the result;
  4. model cost (USD, Architect and Code Builder) and total time (`zhiyi cost`).
- The `product_guard` Git hook enforces the `[guard]` layers
  (`strict` / `guarded_limit` / `shell` / `sandbox`) on every commit. See below.

## Product Guard: Direct Changes to a Product

In a product Git repo, each accepted commit counts once; saves and failed
commits do not. A flag means *not structurally verified*; no flag means
verified. The guard speaks only twice:

- the first time a flag is set: `[FLAG] … has no structure review (not verified)`;
- edits 1 to 3 are counted quietly;
- the 4th (over `guarded_limit`, default 3):
  `[BLOCK] this is now over adding up layers`. The Maintainer stops, discusses
  a redesign with the human, and rebuilds through the standard pipeline.

Core files are registered in `zhiyi.toml` `[guard].strict` or with
`git config --local --add productGuard.core <path or glob>`. Changing a Core
file needs verification the first time. Sources, files, counts and
verification results live in the repo's Git common directory.

- `zhiyi product-status <product_repo>` shows the current commit's verdict, all
  unverified add-ons with their edit counts, and the working tree.
  `python -m zhiyi.guard.guard status --staged`, run inside the product repo,
  shows which staged files this verification covers.
- Tracking follows file history. Renames, and files split out together with
  the original, keep counting. To extend the same feature with a brand-new
  file in another commit, add the trailer `Product-Addon: <original path>`.
  Features in the same file share one count.

### Releasing a flagged change (`zhiyi product-review <product_repo> <unit_dir>`)

1. Re-check which unit owns the work, adjust the design if needed, and run the
   real product case.
2. Stage the change, and add to the same `acceptance.json`:
   `"structure_review":{"unit":"<unit folder>","changed_files":["<sorted real paths>"],"reason":"<why this unit owns it>"}`,
   with `"method":"real_run"`. If the add-on already hit the limit, first discuss
   a redesign with the human and also fill in `"owner_decision":"…"`.
   The Chinese keys work too (`結構驗證` / `單元` / `變更檔案` / `歸屬理由` /
   `kai討論決議`, `真模型實跑`, `盲測`).
3. Run `zhiyi product-review`. It checks:
   - **No smuggled hand-written code:** every staged unit `.py` listed in
     `structure_map.md` must match the `zhiyi build` output and its
     `.build_manifest.json` hashes, and pass the ready-to-build check. A new
     production `.py` module not in the structure map is blocked (tests and
     replay scripts excepted) unless it goes through Zhiyi or is registered as
     a thin I/O shell (`[guard].shell` or `productGuard.shell`).
   - **Thin-shell limits:** a shell `.py` may not import `fcntl` to lock files,
     and is limited to 120 lines per embedded string, 120 lines per function and
     500 lines in total (`productGuard.shellMaxStringLines`, `shellMaxFnLines`,
     `shellMaxLines`). Over the limit: move static content out or make it a unit.
   - **Real-run acceptance:** a product with a local-model Core (or
     `productGuard.requireRealModel=true`) must fill
     `"real_model_run":{"model":"…","not_mocked":true,"result":"…"}`. Mocks alone cannot
     close it. An interactive or conversational product (or
     `productGuard.requireBlindTest=true`) must fill
     `"blind_test":{"cases":>=1,"scenes":[…],"fallback_check":"…"}`, proving a user who does
     not know the rules does not get stuck in a loop.
   - **Core purity:** files registered as Core are scanned for hard-coded phone
     numbers, industry-background prompts (such as 「這是一家賣…」) and words
     listed in `productGuard.coreForbid`.
4. Commit only after acceptance, scope and the staged version pass. Changing
   the verified staged content cancels the release.
