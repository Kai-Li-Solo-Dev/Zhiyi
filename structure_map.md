# Zhiyi Scope Guard Structure Map

## 1. Reference Structure
- Reference: GitHub `CODEOWNERS` + Git `pathspec` boundary enforcement.
- Three layers:
  1. Rule source layer: evaluated from base branch (outside the PR's editable working tree), preventing self-tampering.
  2. Path matching layer: strictly case-sensitive POSIX globs where `*` stays within one directory segment and `**` crosses `/`, plus explicit precedence (`forbid` / last-match).
  3. Change expansion layer: evaluates both source and destination paths on `R` (rename) and `C` (copy) entries from `git diff --name-status -z -M -C`.

## 2. Current Structure
- `zhiyi/guard/guard.py` already inspects `git diff --name-status -z -M -C` in `changes()` and collects both `src` and `dst` in `evaluate()`, and blocks unverified edits to static `strict` paths.
- Gaps found during comparison:
  1. `load_guard_toml()` reads working-tree `zhiyi.toml` (modifiable by an agent and overwritten by `zhiyi/rules.py`).
  2. `fnmatch.fnmatchcase()` allows `*` to cross `/` (`src/*.py` matches `src/legacy/auth.py`).
  3. `PurePosixPath.full_match()` is Python 3.13+ only (CI runs Python 3.12).
  4. `--git-common-dir` would collide across `git worktree`s; per-worktree scope belongs in `--git-dir`.
  5. Existing brownfield repos without `product-guard.sqlite` must still run `zhiyi scope check`.

## 3. Target Structure
- Pure core unit `scope_core` (built via Zhiyi KP1–KP4, zero filesystem/subprocess I/O, Python 3.12+ compatible):
  - `match_scope_pattern(path, pattern) -> bool`
  - `check_paths(touched, allow, forbid) -> dict`
  - `parse_name_status_z(raw_text) -> list[str]`
  - `extract_recent_alerts(jsonl_lines, limit) -> list[dict]`
  - `format_violation_msg(prefix, result) -> str`
- Thin I/O shell `zhiyi/guard/scope.py`:
  - Resolves `<git-dir>/zhiyi-scope.json` and `<git-dir>/zhiyi-scope-events.jsonl` via `git rev-parse --git-dir`.
  - Runs `git diff` / `git ls-files`, records `FLAG`/`BLOCK` events, triggers best-effort desktop notifications (`notify-send` / `osascript`), and delegates all matching/parsing/formatting to `scope_core`.
- Seam dry-run:
  - Input: `allow=["units/sync_core/**", "src/*.py"]`, `forbid=["src/legacy/**"]`, `touched=["src/app.py", "src/sub/helper.py", "src/legacy/auth.py"]`.
  - `check_paths` returns `{"ok": False, "forbidden": ["src/legacy/auth.py"], "out_of_scope": ["src/sub/helper.py"]}`.
  - `format_violation_msg("[BLOCK]", res)` returns `"[BLOCK] Scope boundary violated (forbidden: src/legacy/auth.py; out-of-scope: src/sub/helper.py)"`.

## 4. Units
1. scope_core (lang: python | deps: none): Pure POSIX path glob matching, allow/forbid boundary evaluation, git name-status -z parsing, alert extraction, and violation message formatting
2. architect_guards (lang: python | deps: none): Pure preflight, truncation, usage-detail, and case-file validation helpers for `architect_direct.py`
3. product_audit_core (lang: python | deps: none): Pure cross-unit contract drift, classification end-to-end flow, E2E coverage/isolation audit, and audit summary formatting for `zhiyi/pipeline/product_audit.py`
4. guard_proof_core (lang: python | deps: none): Pure single-source-of-proof manifest hash verification, test/meta exemption, touched-file classification, and remote-sync detection for `zhiyi/guard/guard.py`
5. ts_typecheck_program (lang: python | deps: none): Pure TypeScript typecheck program generator supporting exact cases, throw cases, and union-aware property checks (性質) for `exam.py`
6. cli_contract_core (lang: python | deps: none): Pure CLI argv parsing and unified CommandResult normalization and text/JSON rendering for `zhiyi/cli/`
7. cli_status_core (lang: python | deps: none): Pure manifest-backed unit stage reconciliation, read-only run-log parsing, runnable Next-command calculation, and ordered fail-closed gear planning for `zhiyi/cli/` and `zhiyi/status_io.py`
8. cli_verify_core (lang: python | deps: none): Pure KP2b audit PASS verdict detection and subcommand JSON/text single-line summary extraction for `zhiyi/status_io.py` and `zhiyi/cli/commands_v2.py`
