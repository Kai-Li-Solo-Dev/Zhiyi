---
name: zhiyi-trio
description: 3-tool workflow (zhiyimap -> zhiyilink -> zhiyienv) for navigating, auditing, and pre-PR checking repositories alongside Zhiyi. Use before opening source files in unfamiliar, multi-language, or large codebases to narrow down the working zone first, then verify spec-to-code links and environment variable boundaries.
---

# Zhiyi Trio Workflow (`zhiyimap` → `zhiyilink` → `zhiyienv`)

Use these three deterministic, zero-LLM companion tools as a set around the Zhiyi pipeline (`structure_map.md` → KP1–KP4 → `zhiyi verify` / `zhiyi gate diff`):

1. **`zhiyimap`** (`pip install zhiyimap`) — Library catalog: map the whole repo in seconds, surface blind spots (`unchecked`), and narrow to 1–5 target files before opening source or drafting `structure_map.md` / `zhiyi scope`.
2. **`zhiyilink`** (`pip install zhiyilink`) — Spec ↔ code alignment: verify normative rules, contracts, and drift before `zhiyi gate diff` or PR.
3. **`zhiyienv`** (`pip install zhiyienv`) — Boundary-aware env checker: audit `app_runtime` vs `ci` env vars and missing declarations.

---

## When to Use

| Situation | Recommended Flow |
|---|---|
| Unfamiliar, medium, or large repo (before `structure_map.md`, `zhiyi scope`, debugging, or refactoring) | **Full Trio**: `zhiyimap` → narrow zone → `zhiyilink` (if baseline/specs) + `zhiyienv` (if runtime/CI/config) → open source only in that zone |
| Pre-PR / pre-review check alongside `zhiyi verify` & `zhiyi gate diff` | `zhiyilink check` (if `.zhiyilink.json` exists) + `zhiyienv check` (when env/CI/deploy touched) |
| Trivial single-file edit where exact file & lines are already known | Skip `zhiyimap`; run `zhiyilink` / `zhiyienv` pre-PR if relevant |

---

## Step 1: Orient & Narrow the Zone (`zhiyimap`)

Always write `catalog.json` outside the repository (e.g., `/tmp/zhiyimap/<name>.json`) so `git status` stays clean.

```bash
mkdir -p /tmp/zhiyimap
zhiyimap scan <repo> -o /tmp/zhiyimap/<name>.json
zhiyimap packs /tmp/zhiyimap/<name>.json
```

1. **Read `packs` first** (a few KB total): check `files`, `complexity`, `git_history`, `env_vars`, `build_config`, `specs`, and every section's `status` / `unchecked`.
2. **Handle `unchecked` shelves honestly**:
   - If the target zone is in a non-Python language listed under `unchecked` (e.g., `no_language_provider:.rs` / `.c` / `.cpp` / `.cu`), feed upstream data before concluding anything is absent:
     - `compile_commands.json` at repo root or `build/` is read automatically.
     - Universal Ctags: `ctags --output-format=json -R <repo> > /tmp/zhiyimap/<name>.ctags.json` → `zhiyimap scan <repo> --intake /tmp/zhiyimap/<name>.ctags.json -o /tmp/zhiyimap/<name>.json`.
     - Custom tool output: `--intake <bundle.json>`.
   - Report any remaining `unchecked` blind spots explicitly to the human.
3. **Drill up to a narrow zone** (use `--path-prefix` to bypass noise directories like generated artifacts or caches):
   ```bash
   zhiyimap get /tmp/zhiyimap/<name>.json complexity --path-prefix <dir>/ --limit 20
   zhiyimap search /tmp/zhiyimap/<name>.json symbols --path-prefix <dir>/ --query <keyword> --limit 20
   zhiyimap importers /tmp/zhiyimap/<name>.json <module_or_suffix>
   ```
4. **Only now open source files** — restricted to the narrowed zone, or feed the narrowed zone into `structure_map.md` / `zhiyi scope`.
5. **When writing an audit/brief**: cite facts as `[type:fact_id]` and verify fail-closed:
   ```bash
   zhiyimap verify-report /tmp/zhiyimap/<name>.json <report.md> --min-citations 1
   ```

---

## Step 2: Spec ↔ Code Details (`zhiyilink`)

- If `<repo>/.zhiyilink.json` exists:
  ```bash
  zhiyilink check <repo>
  ```
  - Use `zhiyilink check <repo> --json` for structured drift details.
  - Use `zhiyilink guide <repo> --top-k 3` to locate candidate code symbols for unlinked high-value spec rules.
- If `<repo>/.zhiyilink.json` does **not** exist (`error: no_baseline`):
  - Do not run `zhiyilink scan` directly on a repo you do not intend to add a baseline to. Skip Step 2, or run `zhiyilink scan` + `guide` on a temporary `/tmp` copy for read-only spec-to-code mapping.

---

## Step 3: Environment Boundaries (`zhiyienv`)

Choose `--mode` based on the repository type to avoid false positives on optional defaults:
- `--mode service` (default): daemons, web services, servers (all env vars must be declared).
- `--mode cli`: CLI tools, scripts, harnesses (allows optional env vars with defaults).
- `--mode library`: reusable libraries.

```bash
zhiyienv check <repo> --mode <service|cli|library>
zhiyienv inventory <repo> --mode <service|cli|library> --json
```

Inspect:
- **`drift` (`missing_declaration`, etc.)**: concrete env contract bugs to fix or declare.
- **`vars` by boundary** (`app_runtime`, `ci`, etc.): confirm runtime vs CI secrets are separated.
- **`undecided` (`blind_spot`)**: dynamic `os.environ` patterns that static analysis refused to guess.
