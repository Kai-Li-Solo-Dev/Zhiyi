# c_case_program Specification

## Goal
- Build the text of the C test program (`main.c`) that Zhiyi's exam runner compiles and then runs once per case
  (`./main <k>` runs case k). It replaces `exam.c_program` / `exam.c_case`. Each case calls the function, compares
  what it returned (or the watched expressions `看`) with `預期`, and prints one `JUDGE1` line the runner parses.
  Two things change on purpose: a function `judge1_stub_reached()` that a stub body can call (it reports the
  current case as stopped with the marker `ZHIYI_STUB` and ends the process; C has no exceptions, so this is how
  precheck sees a stub per case), and a case written in any shape other than the two real ones below fails to
  compile with a clear message, instead of being checked only partly (the old code silently skipped extra items).
- Real use (1178 cases in the 7 C units in the author's history, checked 2026-12-10) has exactly two shapes:
  no `看` (missing or `null`) with `預期` one C expression string (352 cases), and `看` a list with `預期` a list of the
  same length (826 cases). A single-string `看`, unequal lengths, or a non-string `預期` never occurred.
- Done when `c_program` passes its cases; the runner reads the output lines unchanged.

## Requirements
1. **`c_program(head: str, name: str, types: str, front: str, code: str, cases: list[dict]) -> str`** — required
   entry point. `head` is the runner's fixed C header text (passed in by the runner). Each case may have
   `參數` (list), `預期`, `看` (list of C expression strings, or missing / `null`), `準備` (string), `差多少以內`
   (number, or missing / `null`).
2. Stub support text, placed right after `head`:
   ```
   static int judge1_case = 0;
   static void judge1_stub_reached(void) __attribute__((noreturn));
   static void judge1_stub_reached(void) { printf("JUDGE1\t%d\tfalse\tstopped: ZHIYI_STUB\n", judge1_case); fflush(stdout); exit(0); }
   ```
   (`\t` and `\n` inside the C string are the two-character C escapes.)
3. Program = these parts, each with leading/trailing newlines stripped, empty ones skipped, joined by `"\n\n"`, plus
   a final `"\n"`: `head`; the stub support text; `types`; `front`; `code`;
   `int main(int argc, char **argv) {\n    int k = argc > 1 ? atoi(argv[1]) : 0;\n    judge1_case = k;`;
   one case block per case (numbered from 1); `    return 0;\n}`.
4. Case block for case number `n` (lines joined by `"\n"`), with `arguments` = the case's `參數` items turned into
   text with `str()` and joined by `", "`, `looks = case.get("看")`, `wants = case.get("預期")`, and
   `tol = case.get("差多少以內")`, -1 when it is None. A case has one of two shapes:
   - **value shape**: `looks` is None and `wants` is a string — the returned value is compared with `wants`;
   - **watch shape**: `looks` is a list and `wants` is a list of the same length — the function is called, then each
     watched expression is compared with the `預期` item at the same position.
   Any other case cannot be judged: its block is the line `    if (k == <n>) {`, then
   `#error "case <n>: use either no 看 with one 預期 string, or 看 and 預期 lists of the same length"`, then `    }`,
   so the program does not compile and the problem is reported. Otherwise:
   - `    if (k == <n>) {`
   - if `case.get("準備")` is truthy: `        <準備>`
   - value shape:
     `        __typeof__(<name>(<arguments>)) got = <name>(<arguments>);`;
     if `tol < 0`: `        int ok = (got == (<wants>)) || (got != got && (<wants>) != (<wants>));`
     else: `        int ok = judge1_same((double)got, (double)(<wants>), <tol>);`;
     then `        JUDGE1_SHOW(got);`
   - watch shape: `        <name>(<arguments>);`, `        int ok = 1;`, and for each pair `(look, want)` at
     position j: `same` = `((got == (<want>)) || (got != got && (<want>) != (<want>)))` if `tol < 0` else
     `judge1_same((double)got, (double)(<want>), <tol>)`; line
     `        { __typeof__(<look>) got = <look>; ok = ok && <same>; <put>JUDGE1_SHOW(got); }` where `<put>` is
     `judge1_put(", "); ` when j > 0 and empty otherwise.
   - `        printf("JUDGE1\t<n>\t%s\t%s\n", ok ? "true" : "false", judge1_buf);` (C escapes as above)
   - `    }`

## Scope & Boundaries
- Every function must stay within the Python limits checked at build: cyclomatic complexity (paths) <= 6, nesting <= 3, <= 25 non-empty lines. Each `and` / `or` and each comprehension `if` counts as a path; prefer a more basic data representation (sets, dicts, lists of fixed parts) over chains of conditions.
- Pure text building, standard library only; does not run gcc or touch files.
- The output line format `JUDGE1<TAB>number<TAB>true|false<TAB>shown value` must not change; the runner parses it.
- A normal (non-stub) function never calls `judge1_stub_reached()`, so real exams behave exactly as before.
