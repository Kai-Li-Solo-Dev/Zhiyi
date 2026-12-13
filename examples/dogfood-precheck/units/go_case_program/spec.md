# go_case_program Specification

## Goal
- Build the text of the Go test program (`main.go`) that Zhiyi's exam runner compiles and runs for one function
  and its cases. It replaces `exam._go_program`. Two things change on purpose: a panic inside one case is reported
  as that case's result and the remaining cases still run (so a stub that panics with `ZHIYI_STUB` is seen per
  case by precheck), and imports follow Go's own naming rules (the old code dropped aliased imports such as
  `m "math"`).
- Done when `go_program` passes its cases; the runner reads the output lines unchanged.

## Requirements
1. **`go_program(name: str, types_txt: str, front: str, code: str, cases: list[dict]) -> str`** — required entry point.
   Each case has `參數` (list of Go expression strings or JSON values) and `預期` (Go expression string or value).
2. **Why imports need care (the need):** the program is one `package main` file. Go refuses to compile when an
   import is missing **or** when an import is not used. So the program must import exactly the packages that the
   type lines, `front` and `code` use: `fmt` and `reflect` (always used by the case blocks), every import written in
   `types_txt` that is used, and the standard packages `sort`, `strings`, `strconv`, `math`, `regexp`, `slices`,
   `maps` when they are used but nobody imported them.
3. **Reading `types_txt` (Go's own grammar):** it may contain a `package <name>` line (drop it: the program is
   `package main`), import declarations in either Go form — one per line `import <spec>` or a block `import (` …
   `)` with one spec per line — and everything else, which are type lines kept as written, in order. An import spec
   is an optional name followed by a quoted path, for example `"math"`, `m "math"`, `_ "embed"`, `. "fmt"`.
   A `//` comment after a spec is not part of it. Blank lines inside an import block are ignored.
4. **Which name an import is used by (Go's rule):** if the spec has a name, the code uses that name (`m "math"` ->
   `m`). Without a name, the code uses the last element of the path (`"math/rand"` -> `rand`). A spec named `_`
   (imported for its side effects) or `.` (names used without a prefix) cannot be seen as `<name>.` in the code;
   keep these always. Every other spec is kept only if `<name>.` appears as a whole word (regex `\b<name>\.`) in
   `body = type lines joined by "\n" + "\n" + front + "\n" + code`.
5. **Standard packages nobody imported:** for each of `sort`, `strings`, `strconv`, `math`, `regexp`, `slices`,
   `maps`, in this order, add `"<pkg>"` when `\b<pkg>\.` appears in `body` and no kept spec already has that path.
6. **Import block text:** `"fmt"`, `"reflect"`, then the kept specs from `types_txt` (written as in the source, without
   comments), then the added standard packages; a spec that appears twice is written once (first place wins).
   Text: `import (\n` + one line per spec as `\t<spec>` joined by `\n` + `\n)`.
7. One block per case, numbered from 1 as `idx`, with `args` = the case's `參數` items turned into text with `str()`
   and joined by `", "`, and `want` = `str(case["預期"])`:
   ```
   \tfunc() {
   \t\tdefer func() {
   \t\t\tif r := recover(); r != nil {
   \t\t\t\tfmt.Printf("JUDGE1\t<idx>\tfalse\tpanicked: %v\n", r)
   \t\t\t}
   \t\t}()
   \t\tgot := <name>(<args>)
   \t\twant := <want>
   \t\tok := reflect.DeepEqual(got, want)
   \t\tfmt.Printf("JUDGE1\t<idx>\t%v\t%#v\n", ok, got)
   \t}()
   ```
   (`\t` at the start of a line is a tab character; inside the two `Printf` format strings `\t` and `\n` are written
   as the two characters backslash-t / backslash-n, because they are Go escapes.)
8. Program = these parts, skipping empty ones, joined by `"\n\n"`, plus a final `"\n"`: `package main`; the import
   block; the type lines joined by `"\n"` and stripped; `front` stripped; `code` stripped;
   `func main() {\n` + case blocks joined by `"\n"` + `\n}`.

## Scope & Boundaries
- Every function must stay within the Python limits checked at build: cyclomatic complexity (paths) <= 6, nesting <= 3, <= 25 non-empty lines. Each `and` / `or` and each comprehension `if` counts as a path; prefer a more basic data representation (sets, dicts, lists of fixed parts) over chains of conditions.
- Pure text building, standard library only (`re`); does not run Go or touch files.
- The output line format `JUDGE1<TAB>number<TAB>true|false<TAB>shown value` must not change; the runner parses it.
