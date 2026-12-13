# zhiyi-precheck Structure Map

Zhiyi issue #30: `precheck_all` (`zhiyi/pipeline/kp_precheck.py`) is one function with cyclomatic complexity 59,
five languages in one body. This map was argued with Kai on 2026-12-10 (notes:
`research/2026-12-10_language-knowledge.md`). Scope agreed: **language knowledge only**, one round at a time.
Gate-rule duplication and unrecorded gate results (board and failure owner guess from files / error text) were
found too and are left for later rounds.

## 1. Reference Structure

Start from what Zhiyi needs, then the concept that serves it, and why that concept is a fair reference.

| Our need | Reference concept | Where it is proven (files read) | Why it is a reference for us |
|---|---|---|---|
| Many languages, the centre must not grow with each one | Orchestrator + one plugin per language behind a narrow contract | Exercism: website knows no language, only a runner's `results.json` with `pass` / `fail` / `error` (`docs/building/tooling/test-runners/interface.md`); pre-commit: `languages` table + `Language` protocol (`pre_commit/all_languages.py`, `lang_base.py`) | 70 tracks on one website: growth stays inside each runner |
| Know the cases are usable before the blind Builder starts | Check through the same path the real run uses, not a copy | Exercism `generic-track/bin/verify-exercises`: copy the example solution over the stub and run the real tests; the only per-language holes are `run_tests` / `unskip_tests` | one way of running cases = nothing to drift; Zhiyi's precheck and exam already drifted |
| Language facts (signature, stub) | The one who knows the language writes it | Exercism stubs and examples are written per exercise by track maintainers (`docs/building/tracks/practice-exercises/add.md`); test generators: "code-based approach will lead to fairly complex Test Generator code, whereas the template-based approach is simpler" (`tooling/test-generators.md`) | a central tool that assembles every language's syntax must know every language |
| Scores, compared within one language | Shared measuring tool; a new language is a data entry plus tests | Exercism LoC counter = tokei, add a language by an entry in `languages.json` + tests (`tooling/lines-of-code-counter.md`); lizard: one counting rule (`lizard_languages/code_reader.py`), ~30 language readers of 100-250 lines | someone else maintains the language details; Zhiyi's own benchmarks already use lizard |

Where the reference does not fit Zhiyi:
1. Exercism proves tests with a known-good **example solution**. Zhiyi's Builder is blind and has no example; we can
   only prove a case **reaches** the function, not that it is **achievable**. Achievability stays with audit and Kai.
2. Exercism has maintainers per language; Zhiyi has one person. The per-language part must be tiny and lean on
   existing tools (compiler, runtime, lizard).
3. Exercism tests are written in the language; Zhiyi cases are JSON plus language strings. Case format is a
   separate question, not touched here.

## 2. Current Structure

Language knowledge in Zhiyi `main` 9533e63 — the same fact kept in several places, already drifting:

| Fact | Places | Drift found |
|---|---|---|
| language name / alias | `kp_prep.VALID_LANGS`, `kp_design.VALID_LANGS`, `exam.language_of`, `kp_precheck.VALID_LANGS`, `init_product`, `send.sh` (grep for rust / c) | 6 copies |
| case -> program | `exam` (`rust_program`, `c_case`, TS runner, `_go_program`, Python `INNER`) and `precheck_all` (its own stub + `let _ = got == (...)`) | `差多少以內`, C `看` vs `預期`, `-std=gnu11` only in exam; TS / Go precheck never compiles cases |
| signature | `kp_design._canonical_def_sig` | — |
| shared types file | `exam.types_text`, `builder_direct._shared_text`, `precheck_all`, `init_product`, `send.sh` | `型別.h` looked up in parent by Builder, not by precheck |
| score | `complexity.measure`, `measure_rust`, `measure_c`, `measure_ts`, `measure_go`; dispatch in `kp_design._measure_code_for_lang`, `server`, `fact_report` | `fact_report` only knows Rust / C; `server` only Rust / C / Python |
| limits | `complexity.COMFORT`, `COMFORT_RUST`, `kp_design._compare_draft_limit`, `docs/pipeline-spec.md` | hard-coded, not user-editable (unlike `[guard]` with `zhiyi rules reset`) |
| build per language | `server.run_build` (Go imports patched by regex) | — |

`precheck_all` itself (lines 90-314): shared case-file checks, then one block per language, CC 59.

## 3. Target Structure

Side by side:

| Need | Reference | Current | Target |
|---|---|---|---|
| centre stays the same size | orchestrator knows no language | language words in ~10 files | centre has no language words; each language = one runner + one small data entry |
| cases usable before Builder | same path as the real run | precheck has its own copy | precheck runs the **exam runner** on a stub |
| signature | the one who knows writes it | harness assembles it | Architect writes the full signature line in `design.md` (later round) |
| score | shared tool | 5 hand-written measurers | lizard (later round) |
| limits | user owns, factory reset | hard-coded | `zhiyi.toml` per language, editable without restriction, factory reset (later round) |

Basic programming ideas used: one fact has one source; the one who knows writes it; depend only on a narrow
interface; reuse a mature tool instead of rebuilding it; check at the boundary.

**The precheck rule, language-free.** A stub enters the function body and immediately stops with a fixed marker
`ZHIYI_STUB`. Precheck asks one question per case: *did the call reach the body?*
- runner could not load / compile the program -> the case file is broken (message = what the runner reported);
- a case ended with something other than the marker (wrong argument count, wrong type, bad literal) -> that case is broken;
- every case ended with the marker -> cases are usable.
Reaching the body proves the call itself is valid in that language; nothing else in precheck needs to know the language.

**Runner contract** (exists today as `exam.check(code, cases_path, front, fakes)`):
returns `{"過了", "題數", "題": [{"名字", "對", "給了", ...}], "載入"?}` — `載入` present = could not load / compile.
Each runner must report every case separately, including the stop text. Read in the code:
- Python `INNER`: `"raised " + type(e).__name__ + ": " + str(e)` per case — OK.
- Rust: `catch_unwind` -> `panicked: <message>` per case — OK.
- TypeScript: `threw <name>: <message>` per case — OK.
- Go `_go_program`: no `recover`; the first panic ends the program, later cases are not reported — runner must change.
- C `c_case`: C has no exception; a stub cannot report a marker per case yet — runner must change.
These two gaps are exactly what the shared runner verification cases must show.

**Baseline (Kai 12/10): the new precheck must catch at least everything the old one caught.** The "reach the body"
rule depends on the language rejecting a bad call before the body runs. Rust, C, Go (compiler) and Python argument
count do; two old checks are lost without more work, both about reading the signature's grammar:
- TypeScript: too many arguments (JavaScript drops extras; node only strips types, never checks them);
- Python: a parameter annotated with a type JSON cannot carry (`date`, `datetime`, `datetime.date`,
  `datetime.datetime`, `Path`, `re.Pattern` — the old list).
Fix: the grammar is read by **the language's own tool, inside that language's runner**, never by the centre:
- TypeScript runner: type-check with **tsc** (`--noEmit`) before node runs. tsc only sees calls written in source,
  so a TypeScript file is generated with one literal call per case and each expected value typed as the function's
  return type (catches too many / too few arguments and wrong argument or expected types). Kai approved: the real
  exam type-checks too (same path), and tsc becomes a required tool for TypeScript units, reported by `zhiyi doctor`
  like a missing rustc.
- Python runner: read the signature with Python's own parser (`ast`) and report a parameter whose annotation is on
  the old non-JSON list. Same list as before, so no new false blocks (e.g. a `TypedDict` name stays allowed).

**Per-language data entry** (only text that truly differs): stub body that stops with the marker —
Python `raise NotImplementedError("ZHIYI_STUB")`, Rust `panic!("ZHIYI_STUB")`, TypeScript
`throw new Error("ZHIYI_STUB")`, Go `panic("ZHIYI_STUB")`, C to be decided with the C runner change.

**Shared runner verification cases** (every runner, same table; a runner that cannot do a row must say so):
good case reaches the stub; too many / too few arguments are caught; wrong expected type is caught (Rust, C, Go,
TypeScript via tsc); broken literal is caught; Python non-JSON parameter type is caught; a missing compiler / tsc is
an error; a missing shared types file is reported, not ignored. Every situation the old precheck caught must appear
as a row (baseline).

**Seam dry-run 1** — locked case `python_case_missing_keys_and_bad_args`, case `too_many` (`add(a, b)`, `參數 [1, 2, 3]`):
1. shell: `design.md` -> `fns = [{"name": "add", "sig": "def add(a, b)"}]`; stub code
   `def add(a, b):\n    raise NotImplementedError("ZHIYI_STUB")`.
2. shell: `exam.check(stub_code, "cases_add.json")` -> Python `INNER` calls `add(1, 2, 3)` ->
   row `{"名字": "too_many", "給了": "raised TypeError: add() takes 2 positional arguments but 3 were given"}`.
3. core: `"ZHIYI_STUB"` not in `給了` -> problem `cases_add.json 第 3 題 too_many 沒有走到函式本體：raised TypeError: ...`.
4. shell: raise `ValueError` -> `check-design` blocks before the Builder.

**Seam dry-run 2** — locked case `rust_compile_error_bad_expected` (`add(a: i32, b: i32) -> i32`, `預期 "\"three\""`):
1. stub `pub fn add(a: i32, b: i32) -> i32 { panic!("ZHIYI_STUB") }`.
2. `exam.check` -> `rust_program` writes `let ok = got == ("three");` -> rustc fails -> result has
   `載入 = "rustc 編不過：\nerror[E0308]: mismatched types ..."`.
3. core: `載入` present -> problem `cases_add.json 編不過：rustc 編不過：...`.

**What changes for users** (intended; the new behavior is defined by this map and its spec, and proven through the
Zhiyi pipeline, not by the old behavior): messages are new; TypeScript and Go cases are now really checked; a missing
`rustc` / `node` / `go` is an error instead of a silent structure-only PASS; the legacy `harness_core` path is gone;
precheck runs in the sandbox (slower: one compile per function). Kai 12/10: the rule may still fail in situations
not seen yet; that is acceptable, it is now one visible rule instead of five hidden ones.

**As built (Zhiyi PR #58), where it differs from the plan above:**
- The Python non-JSON parameter check runs in precheck, not in the Python runner: the runner only sees code and
  cases, while the declared types live in `design.md`. It is an optional `design_check` entry in the shell's
  `LANGUAGES` table, so the shell still names no language.
- `tsc` runs outside the sandbox (it only reads a file); real exams type-check too.
- Shared verification table: `tests/test_precheck_languages.py`. Known gaps by language nature: a wrong expected
  type is not caught in Python (dynamic), C (gcc only warns) and Go (`reflect.DeepEqual`). The old precheck did
  not catch them either.
- Baseline: `tests/test_precheck_baseline.py` (the 46 situations of the old precheck).

**Rounds** (one at a time, Kai's order):
1. this round: precheck through the runner + stub marker; the Go and C runners changed so they report every case;
   TypeScript runner type-checks with tsc; Python runner checks non-JSON parameter types (pure parts built through
   Zhiyi; running tsc and the runner wiring are shell, done by the Maintainer in step 3).
2. limits into `zhiyi.toml` with reset; scores through lizard.
3. signature written by the Architect.
4. remaining tables (aliases, file names, Builder rules, build) into the per-language data entry; delete each old table as it moves.

## 4. Units
1. precheck_core (lang: python | deps: none): Language-free precheck rules: case-file checks (exists, JSON, function name, at least 2 cases, item keys) and the verdict from runner results (load error, case did not reach the ZHIYI_STUB marker); zero I/O, the shell builds stubs and calls the exam runner
2. go_case_program (lang: python | deps: none): Builds the Go test program text for one function and its cases so a panic in one case is reported as that case's result and the remaining cases still run (replaces `exam._go_program`; same JUDGE1 output lines)
3. c_case_program (lang: python | deps: none): Builds the C test program text for one function and its cases so a stub that stops with ZHIYI_STUB is reported as that case's result (replaces `exam.c_case` / `exam.c_program`; same JUDGE1 output lines)
4. ts_typecheck_program (lang: python | deps: none): Builds a TypeScript source file for tsc only: shared types, upstream code, the function, then one literal call per case with the expected value typed as the function's return type, so tsc catches wrong argument count and wrong argument / expected types
5. python_param_types (lang: python | deps: none): Reads a Python function signature with the ast parser and returns the parameters whose annotation is a type JSON cannot carry (date, datetime, datetime.date, datetime.datetime, Path, re.Pattern)
