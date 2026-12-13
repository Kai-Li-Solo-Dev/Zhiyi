# env-lint Structure Map

## 1. Reference Structure
- **Reference Product**: **dotenv-linter** (`dotenv-linter/dotenv-linter`, open-source `.env` file linter; public Rust architecture).
- **Reference Layering**:
  1. **Line Parser**: parses `KEY=VALUE` lines, ignoring blank lines and `#` comments, rejecting malformed lines.
  2. **Rule Checkers**: pure stateless checks over parsed entries (duplicate keys, missing keys compared against `.env.example`).
  3. **CLI Reporter**: reads files from disk and prints findings.

## 2. Current Structure
- Fresh Go project initialized via `zhiyi init-product` (`units/env_core/`).

## 3. Target Structure
- **Keep**: pure line parser, duplicate-key detector, and `.env.example` missing-key diff in zero-I/O Go (`env_core`).
- **Omit**: auto-fix file rewriter and multi-file glob walker — keep it tiny and forkable.
- **Concrete Dry-Run Trace (entry-function granularity)**:
  - Input: `"API_KEY=abc123"`, lines `["A=1", "B=2", "A=3"]`, example `["A", "B", "C"]`.
  - `ParseEnvKey(line string) string` -> trims spaces; returns `""` for empty or `#` comment lines; splits on first `=`; returns trimmed key if non-empty and valid, else `""` (~12 lines, <=4 branches).
  - `FindDuplicateKeys(lines []string) []string` -> parses keys via `ParseEnvKey`, tracks seen counts, returns sorted unique slice of keys appearing > 1 time (empty slice `[]string{}` if none) (~14 lines, <=4 branches).
  - `FindMissingKeys(envLines []string, exampleLines []string) []string` -> collects present keys from `envLines`, returns sorted unique keys present in `exampleLines` but absent in `envLines` (`[]string{}` if none) (~15 lines, <=4 branches).

## 4. Units
1. env_core (lang: go | deps: none): Pure .env key parsing, duplicate-key detection, and missing-key diff against .env.example (zero I/O)
