# Research notes 2026-12-10 (draft, for discussion with Kai — not decisions)

## Current: where language facts live in Zhiyi (main 9533e63)
| Fact | Where | Drift seen |
|---|---|---|
| language name aliases | kp_prep.VALID_LANGS, kp_design.VALID_LANGS, exam.language_of alias, kp_precheck.VALID_LANGS (py/rust/c only, shadowed by `import *`), init_unit ("ts") | 4-5 copies |
| shared types file | python import.txt / rust 型別.rs / c 型別.h / ts types.ts / go types.go | builder_direct reads 型別.h in unit or parent, precheck only unit; init_unit creates python/ts/go files only |
| signature | kp_design._canonical_def_sig | one place |
| case -> code | exam: rust_program, c_case, TS runner, _go_program, python INNER; precheck: own simplified copy | exam has 差多少以內, C 看 compared to 預期; precheck not |
| compiler command | rust: exam `--edition 2021 -A dead_code`, precheck `--crate-type lib --emit=metadata`, build `-O`; c: exam C_FLAGS (-std=gnu11 …), precheck `-fsyntax-only -O1 -mavx2 -mfma` (no -std), build C_BUILD; ts: exam node run.ts, precheck node types.ts; go: exam go run, precheck nothing | precheck TS/Go never compile cases |
| complexity limit/measure | complexity.COMFORT / COMFORT_RUST; kp_design._comfort_for_lang, _measure_code_for_lang (if-chain), _compare_draft_limit; complexity.over (per-lang branches); server.py | 3 tables |
| file extension | kp_design ext_map line 327 (py/rs/c) vs line 606 (all 5) | ts/go missing at 327 |
| builder rules / upstream sig regex | kp_design lang_rule dict (558-562), builder_direct regex dict (60-64), _shared_text if-chain | already data, but separate tables |
Observation: half the knowledge is already data tables, but every file has its own table with its own keys; nothing defines "a language = these facts".

## Reference 1: Compiler Explorer (github compiler-explorer, sparse clone)
- lib/languages.ts: one data entry per language (name, monaco, extensions, alias, formatter…)
- etc/config/<lang>.defaults.properties: compilers, flags, compilerType, stubRe/stubText (rust: `pub fn main() {/*stub…*/}`) — stub is data (base-compiler.ts:342, 4800)
- lib/compilers/<type>.ts extends BaseCompiler, overrides hooks only where data can't express (python.ts 190 lines, ~8 overrides)
- docs/AddingALanguage.md: ~10 places to touch per language
- cost: base-compiler.ts 5190 lines — common flow grew huge
## Reference 2: Exercism
- problem-specifications/exercises/<x>/canonical-data.json: language-neutral cases {uuid, description, property, input, expected}; immutable — a fix is a new case with `reimplements`
- each language track: .meta/template.j2 turns cases into its test file (leap: 14 lines); .meta/tests.toml lists which case uuids it implements; configlet sync flags missing ones
- test runner per language (code, own repo), one output contract results.json: status pass|fail|error, message (error = compile failed) — docs/building/tooling/test-runners/interface.md

## Second pass (structure-map again, after need clarified)
Reference 3: lizard 1.x (sdist, lizard_languages/): one tool, ~30 languages; per-language reader 100-250 lines
(rust.py 194, go.py 119, python.py 206, typescript.py 243) = keyword sets (data) + tokenizer quirks (code);
counting rule shared in code_reader.py (_build_conditions); nesting via lizard_ext/lizardnd.py.
Rust reader counts `?` as a condition (Zhiyi measure_rust does not) -> numbers would differ.
Zhiyi already uses lizard in benchmarks (benchmarks/mini-tokei-phase1/run.sh, local-vault-phase1/README.md).
Idea under discussion: ask the authority for each fact — compiler (via exam runner) for case validity,
Architect (writes signature verbatim) for signatures, lizard for scores, zhiyi.toml for limits.
Only irreducible per-language part: the runner that turns cases into a program in that language.

## Full-harness pass, step 1: reference = Exercism whole chain (files read 12/10)
1. problem-specifications/exercises/<x>/canonical-data.json — language-neutral, immutable cases (uuid, reimplements); README "Changing Tests"
2. track data: config.json, exercises/<x>/.meta/config.json files.solution/test/example (docs building/tracks/practice-exercises/README.md "Exercise files")
3. per-exercise artifacts written by maintainer in the language: stub (minimal, must fail tests), example impl (must pass), tests (practice-exercises/add.md)
4. test generator: per-exercise template recommended; "code-based approach will lead to fairly complex Test Generator code, whereas the template-based approach is simpler"; minimize pre-processing, reduce coupling (tooling/test-generators.md)
5. maintenance tooling: configlet lint (structure rules), sync (tests.toml vs canonical), verify-exercises = copy example over stub, run tests (generic-track/bin/verify-exercises: shared flow, only run_tests/unskip_tests are per-track holes)
6. production per-language: test runner (own program, input dir -> results.json pass|fail|error) (tooling/test-runners/interface.md); analyzers/representers optional
7. production shared: Lines of Code Counter = tokei fork; new language = entry in languages.json + tests (tooling/lines-of-code-counter.md)
8. website orchestrates, knows no language — from docs only (test-runners/README.md); website code: TODO unread

## Full-harness pass, step 2: current structure by need (files read 12/10)
N1 signals visible: board status_io._scan_unit (70-120) marks KP1 pass if spec file exists, arch pass if design+cases exist,
  KP2a pass if prompt_*.txt exist — file existence, not gate results; KP2b reads audit_report first line; KP3 from 場.jsonl.
N2 gates: check_prep (kp_prep 301), check_design (kp_precheck 406: prep again, design parse, function lock, traceability,
  prompt cards, compare limit, precheck_all), audit (audit_kp), check_single_send (kp_build 184: prep, design parse, prompt,
  compare limit, >=2 cases again), check_ready_to_build (kp_build 232). Same rules re-implemented: >=2 cases in precheck_all,
  check_single_send, architect_direct._valid_case_fns; compare-limit check in check_design and check_single_send.
N3 blind builder: send.sh (267 lines bash; greps mode.txt for rust/c = 6th language detection) -> builder_direct -> exam.
N4 cases valid: precheck_all (own case->code) vs exam (rust_program/c_case/...).
N5 languages: see table above + send.sh + server.run_build (rust/ts/go/python branches, go import patch-up by regex).
N6 score: complexity (5 measurers), limits hard-coded (COMFORT, COMFORT_RUST, _compare_draft_limit).
N7 attribution: harness_status.ERROR_TABLE has kp1 MAINTAINER, kp2b/kp3 ARCHITECT, no kp2a/arch/kp4 -> default ENV;
  kp_build.diagnose_failure routes by substring match on error text.
