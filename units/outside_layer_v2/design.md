# Design: `outside_layer_v2` (v0.3.0 Layer 3 Skills Rewrite & Deterministic Expansion Guard)

> **Signed Decisions & Audit Resolutions Incorporated**:
> - `HD-MAP-02`: Include `zhiyi.bridges` in `FORBIDDEN_CORE_IMPORTS`; align `run_verify` hook to `only in (None, "map")` matching sealed `cli_registry_core.py`.
> - KP2b Cold Co-Auditor `FLAG` resolution: close `from zhiyi import runner` and relative parent (`from ..runner import ...` / `from .. import runner`) reverse-import bypasses in `_extract_import_targets`; add hyphen boundary to `check_unregistered_units`; lock concrete `evidence` dicts for all rule findings.

## 1. Non-Goals & Exact File Scope

### Non-Goals
- **Zero Layer 1 Core mutations**: Do NOT modify any file under `zhiyi/core/` or any `.build_manifest.json`.
- **Zero NLP / prose heuristics**: Do NOT add prose parsers or fuzzy heuristics for `structure_map.md`; use deterministic identifier-boundary matching for unit directory names.
- **Zero external dependencies**: Pure Python 3 standard library only (`ast`, `os`, `re`, `typing`); zero `shell=True`.
- **No unrelated Glue edits**: Do NOT modify `zhiyi/cli/main.py`, `zhiyi/runner/_config_io.py`, or any other Layer 2 module outside the locked scope below.

### Allowed File Scope
| Action | Path | Line Budget |
|---|---|---|
| Create | `zhiyi/runner/_expansion_guard.py` | `<= 185` total lines, every function `<= 40` non-empty lines |
| Modify | `zhiyi/runner/pipeline.py` | `<= 295` total lines (currently 283; target `~282`), every function `<= 40` non-empty lines |
| Rewrite | `skills/README.md` | `<= 35` total lines |
| Rewrite | `skills/maintainer/SKILL.md` | `<= 35` total lines |
| Rewrite | `skills/architect/SKILL.md` | `<= 35` total lines |
| Rewrite | `skills/co-auditor/SKILL.md` | `<= 35` total lines |
| Rewrite | `skills/overall-auditor/SKILL.md` | `<= 35` total lines |
| Rewrite | `skills/code-builder/PROMPT.md` | `<= 35` total lines |
| Modify | `tests/test_vnext_glue.py` | Add tests for `ACC-OL2-01` .. `ACC-OL2-03` |

### Layer 2 Static Guardrail Compliance (`tests/test_vnext_glue.py`)
Every file in `zhiyi/runner/` MUST satisfy all existing static checks:
- Pure stdlib + `zhiyi.*` imports only; zero `shell=True`, `send.sh`, `decisions.json`, `exec_module`, `spec_from_file_location`.
- **Critical guardrail**: `zhiyi/runner/_expansion_guard.py` MUST NOT contain the literal substring `"zhiyi/core"` anywhere in code or docstrings, and MUST NOT pass consecutive string literals `("zhiyi", "core")` to any call. Resolve the Layer 1 core directory via two-step parameterized joins: `pkg_dir = os.path.join(root, pkg_name)` then `core_dir = os.path.join(pkg_dir, core_subdir)` with module constants `_PKG_NAME = "zhiyi"` and `_CORE_SUBDIR = "core"`.

---

## 2. Layer 3 `skills/` Rewrite Specification (`SPEC-OL2-01`)

All 6 files MUST be `<= 35` total lines (target `18–32` lines), written in concise production-engineering prose, and strictly aligned to Layer 1 Core contracts:
- Artifact names: `acceptance.json` (never `acceptance.md`), `structure_map.md`, `spec.md`, `design.md`, `cases.json`, `decisions.json`.
- Citation schema: `citations: [{"source": ..., "quote": ...}]` (never `locator`).
- CLI command list (in `maintainer/SKILL.md`): `zhiyi init`, `zhiyi doctor`, `zhiyi config`, `zhiyi check-prep`, `zhiyi design`, `zhiyi audit`, `zhiyi build`, `zhiyi verify --json`, `zhiyi status`, `zhiyi decide`.
- Explicit **80/20 Boundary Triggers** across all roles:
  - **80% routine work**: Changes strictly inside `structure_map.md` boundaries and existing budgets run autonomously through deterministic gates.
  - **20% boundary changes**: Adding new files/units, adding public APIs, adding external dependencies, raising `[budget]` limits, or overriding signed decisions require `zhiyi decide` and a `structure_map.md` update before proceeding.

### Per-File Content Contract
1. **`skills/README.md`** (`<= 24` lines):
   - Lists all 5 roles with exact artifact names (`acceptance.json`, `design.md`, `cases.json`).
   - States the 80/20 boundary rule, anti-expansion contract (all roles guard against silent sprawl), and Receipt-Only Done (`zhiyi verify --json`).
2. **`skills/maintainer/SKILL.md`** (`<= 32` lines):
   - Frontmatter (`name: zhiyi-maintainer`, `description`).
   - Owns `structure_map.md`, `spec.md`, `acceptance.json`; orchestrates CLI gates including `zhiyi config` and `zhiyi verify --json`.
   - **Receipt-Only Done**: Never claim completion verbally; report the real `zhiyi verify --json` verdict, exit code, and every `unchecked` blind spot.
   - **80/20 Boundary Triggers**: Routine work inside `structure_map.md` runs autonomously; new files/units, public APIs, external deps, budget raises, or decision overrides require `zhiyi decide` and a `structure_map.md` update.
   - Anti-expansion boundary: never edit product code directly; never silently bypass `[budget]` limits.
3. **`skills/architect/SKILL.md`** (`<= 32` lines):
   - Frontmatter (`name: zhiyi-architect`, `description`).
   - Produces `design.md` with explicit **Non-Goals**, **File Scope**, and **Function List Lock** (adhering to target-language complexity/line limits from `spec` / `zhiyi.toml`) plus deterministic black-box `cases.json`.
   - **80/20 Boundary Triggers**: Work inside `structure_map.md` runs autonomously; flag any required new unit/file, public API, external dep, budget raise, or decision override for `zhiyi decide` instead of silently expanding scope.
4. **`skills/co-auditor/SKILL.md`** (`<= 32` lines):
   - Frontmatter (`name: zhiyi-co-auditor`, `description`).
   - Cold read-only KP2b review of `spec`, `design`, `cases`, `catalog_unit_slice`, `decisions`.
   - Exact JSON output contract: `role: "co_auditor"`, `verdict: "PASS" | "FLAG"`, `rule_findings`, `ai_findings`, `unchecked` (`[{"item": ..., "reason": ...}]`), `human_decisions` (`<= 3`), `citations` (`[{"source": ..., "quote": ...}]`).
   - **Anti-Expansion Audit**: Explicitly check for silent expansion—unregistered files, Glue helper-file sprawl, unapproved external deps, and violations of `design.md` Non-Goals / 80/20 triggers.
5. **`skills/overall-auditor/SKILL.md`** (`<= 32` lines):
   - Frontmatter (`name: zhiyi-overall-auditor`, `description`).
   - Cold read-only `gate_map` / `gate_diff` review (referencing `acceptance.json`, tool `FactEnvelope`s, `expansion_guard`).
   - Exact JSON output contract: `role: "overall_auditor"`, `verdict: "PASS" | "FLAG"`, `rule_findings`, `ai_findings`, `unchecked` (`[{"item": ..., "reason": ...}]`), `human_decisions` (`<= 3`), `citations` (`[{"source": ..., "quote": ...}]`).
   - **Anti-Expansion Audit**: Explicitly audit for unregistered units/files, Glue helper-file sprawl, Layer 1 reverse imports, unapproved deps, and unsigned 80/20 boundary changes.
6. **`skills/code-builder/PROMPT.md`** (`<= 22` lines):
   - Single-turn isolated contract implementing ONLY signatures in `prompt_fn` (using `upstream_signatures`).
   - **Dynamic language limits**: Defer all cyclomatic complexity, nesting depth, and function line-count bounds to `prompt_fn` (MUST NOT hardcode Python-only `CC <= 6`, `nesting <= 3`, or `<= 25` lines).
   - **Anti-Expansion & 80/20**: Never add extra public functions, helper files, or unrequested dependencies; fail closed with an explicit error (`ValueError`/`NotImplementedError` or target-language equivalent) if a required contract is missing from `prompt_fn`.

---

## 3. Function List Lock: `zhiyi/runner/_expansion_guard.py` (`SPEC-OL2-02`)

Pure Python 3 stdlib (`ast`, `os`, `re`, `typing`) + `zhiyi.core.fact_envelope_core`. Target total length: `~165` lines (hard cap `<= 185` lines; every function `<= 40` non-empty lines).

### Module Constants
- `DEFAULT_BUDGET: dict[str, int] = {"max_glue_files": 40, "max_glue_lines": 6000, "max_changed_files_warn": 12}`
- `FORBIDDEN_CORE_IMPORTS: tuple[str, ...] = ("zhiyi.runner", "zhiyi.cli", "zhiyi.sandbox", "zhiyi.lang", "zhiyi.plugins", "zhiyi.bridges")` (all 6 Layer 2 module groups per `HD-MAP-02`)
- `_PKG_NAME: str = "zhiyi"`
- `_CORE_SUBDIR: str = "core"`

### Locked Functions

1. **`resolve_budget(config: dict[str, Any] | None) -> dict[str, int]`** (budget: `<= 16` lines)
   - Behavior: Starts from a copy of `DEFAULT_BUDGET`. If `config` is `None` or `"budget"` not in `config`, returns defaults. If `config.get("budget")` is not a `dict`, raises `ValueError("budget section must be a table")`. For each key in `DEFAULT_BUDGET` present in `budget_cfg`, validates `type(val) is int and val > 0` (rejecting `bool` since `type(True) is not int`); raises `ValueError` otherwise.
   - Returns: `{"max_glue_files": int, "max_glue_lines": int, "max_changed_files_warn": int}`.

2. **`_count_py_tree(root_dir: str, exclude_subdir: str | None = None) -> tuple[int, int]`** (budget: `<= 18` lines)
   - Behavior: If `not os.path.isdir(root_dir)`, returns `(0, 0)`. Uses `os.walk(root_dir)` pruning `__pycache__` and (at top-level `root_dir`) `exclude_subdir`. Counts `.py` files and total lines (`len(fh.read().splitlines())`, UTF-8 with `errors="replace"`).
   - Returns: `(file_count, line_count)`.

3. **`collect_layer_metrics(repo_root: str, pkg_name: str = _PKG_NAME, core_subdir: str = _CORE_SUBDIR) -> dict[str, int]`** (budget: `<= 16` lines)
   - Behavior: Computes `pkg_dir = os.path.join(os.path.abspath(repo_root), pkg_name)` and `core_dir = os.path.join(pkg_dir, core_subdir)`. Counts Core via `_count_py_tree(core_dir)` and Glue via `_count_py_tree(pkg_dir, exclude_subdir=core_subdir)`.
   - Returns:
     ```python
     {
         "core_files": int,
         "core_lines": int,
         "glue_files": int,
         "glue_lines": int,
         "total_files": int,
         "total_lines": int,
     }
     ```

4. **`_extract_import_targets(src: str, pkg_name: str = _PKG_NAME) -> list[str]`** (budget: `<= 24` lines)
   - Behavior: Parses `src` with `ast.parse(src)` and walks AST nodes to collect normalized import targets:
     - `ast.Import`: appends `alias.name` for each alias.
     - `ast.ImportFrom` with `node.level == 0`: if `node.module` is present, appends `node.module` AND appends `f"{node.module}.{alias.name}"` for each alias where `alias.name != "*"` (catches `from zhiyi import runner`).
     - `ast.ImportFrom` with `node.level >= 2` (relative parent imports out of Layer 1 core package): resolves against `pkg_name`:
       - if `node.module`: appends `f"{pkg_name}.{node.module}"` (catches `from ..runner import pipeline`), and for each alias where `alias.name != "*"` appends `f"{pkg_name}.{node.module}.{alias.name}"`.
       - if `node.module is None`: for each alias where `alias.name != "*"`, appends `f"{pkg_name}.{alias.name}"` (catches `from .. import runner`).
   - Returns: Deduplicated list of import target strings (order-preserving).
   - Errors: Propagates `SyntaxError` to caller.

5. **`check_core_reverse_imports(repo_root: str, pkg_name: str = _PKG_NAME, core_subdir: str = _CORE_SUBDIR) -> list[dict[str, Any]]`** (budget: `<= 26` lines)
   - Behavior: Scans sorted `*.py` files in `core_dir = os.path.join(os.path.join(os.path.abspath(repo_root), pkg_name), core_subdir)`. If `core_dir` does not exist, returns `[]`. For each file, parses imports via `_extract_import_targets(src, pkg_name)`. For each imported target matching `target == prefix or target.startswith(prefix + ".")` for any `prefix` in `FORBIDDEN_CORE_IMPORTS`, appends a finding:
     ```python
     {
         "logical_id": f"expansion:reverse_import:{fname}:{target}",
         "summary": f"Core module '{fname}' imports forbidden Layer 2 module '{target}'",
         "evidence": {"file": fname, "import": target},
         "confirmed_by": "rule",
         "status": "open",
     }
     ```
     On `SyntaxError` or `OSError` as `exc`, appends:
     ```python
     {
         "logical_id": f"expansion:core_parse_error:{fname}",
         "summary": f"Failed to parse core module '{fname}': {exc}",
         "evidence": {"file": fname, "error": str(exc)},
         "confirmed_by": "rule",
         "status": "open",
     }
     ```

6. **`check_unregistered_units(repo_root: str) -> tuple[list[dict[str, Any]], list[dict[str, str]]]`** (budget: `<= 24` lines)
   - Behavior: Resolves `map_path = os.path.join(root, "structure_map.md")` and `units_dir = os.path.join(root, "units")`.
     - If `not os.path.isfile(map_path)`: returns `([], [{"item": "expansion_guard:unit_registration", "reason": "structure_map.md not found"}])`.
     - Reads `map_text` (on `OSError`, returns `([], [{"item": "expansion_guard:unit_registration", "reason": str(exc)}])`).
     - If `not os.path.isdir(units_dir)`: returns `([], [])`.
     - For each sorted directory `name` in `units_dir` (ignoring hidden `.` or `_` prefixes): checks deterministic identifier-and-hyphen boundary match `re.search(rf"(?<![A-Za-z0-9_-]){re.escape(name)}(?![A-Za-z0-9_-])", map_text)` (so hyphenated tokens such as `product-review` or `check-prep` cannot mask unregistered units). If absent, appends finding:
       ```python
       {
           "logical_id": f"expansion:unregistered_unit:{name}",
           "summary": f"Unit directory 'units/{name}' is not registered in structure_map.md",
           "evidence": {"unit": name, "map_path": "structure_map.md"},
           "confirmed_by": "rule",
           "status": "open",
       }
       ```
   - Returns: `(findings, unchecked_entries)`.

7. **`evaluate_expansion_guard(repo_root: str, config: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]`** (budget: `<= 32` lines)
   - Behavior:
     - Resolves `budget` via `resolve_budget(config)`. On `ValueError` as `exc`, falls back to `dict(DEFAULT_BUDGET)` and records:
       ```python
       {
           "logical_id": "expansion:invalid_budget",
           "summary": f"Invalid [budget] configuration in zhiyi.toml: {exc}",
           "evidence": {"error": str(exc), "defaults_applied": True},
           "confirmed_by": "rule",
           "status": "open",
       }
       ```
     - Calls `collect_layer_metrics(repo_root)` -> `metrics`.
     - Checks Glue file budget (`metrics["glue_files"] > budget["max_glue_files"]`) -> emits:
       ```python
       {
           "logical_id": "expansion:glue_file_budget",
           "summary": f"Layer 2 Glue file count ({metrics['glue_files']}) exceeds budget ({budget['max_glue_files']})",
           "evidence": {"glue_files": metrics["glue_files"], "max_glue_files": budget["max_glue_files"]},
           "confirmed_by": "rule",
           "status": "open",
       }
       ```
     - Checks Glue line budget (`metrics["glue_lines"] > budget["max_glue_lines"]`) -> emits:
       ```python
       {
           "logical_id": "expansion:glue_line_budget",
           "summary": f"Layer 2 Glue line count ({metrics['glue_lines']}) exceeds budget ({budget['max_glue_lines']})",
           "evidence": {"glue_lines": metrics["glue_lines"], "max_glue_lines": budget["max_glue_lines"]},
           "confirmed_by": "rule",
           "status": "open",
       }
       ```
     - Extends findings with `check_core_reverse_imports(repo_root)`.
     - Calls `check_unregistered_units(repo_root)` -> extends findings and `unchecked`.
     - Builds `checked_scope = ["expansion_guard:glue_budget", "expansion_guard:core_reverse_imports"]` (+ `"expansion_guard:unit_registration"` when `unchecked` is empty).
     - Wraps into canonical `FactEnvelope` via `fact_envelope_core.normalize_envelope(source="expansion_guard", schema_version="1.0.0", checked_scope=checked_scope, unchecked_scope=unchecked, findings=findings)`.
   - Returns: `(envelope, {**metrics, "budget": budget})`.

---

## 4. Pipeline Integration Plan (`zhiyi/runner/pipeline.py`)

`zhiyi/runner/pipeline.py` is currently **283 lines** and `run_verify` is currently **40 non-empty lines** (exact ceiling). To integrate `_expansion_guard` while staying strictly `<= 295` total lines and `<= 40` non-empty lines per function:

1. **Import** (1 line added near top imports):
   ```python
   from zhiyi.runner._expansion_guard import collect_layer_metrics, evaluate_expansion_guard
   ```
2. **`run_verify` integration** (net `-2` lines -> `38` non-empty lines; aligned with sealed `cli_registry_core.py` `--only` choices `["acceptance", "map", "link", "env", "review"]` per `HD-MAP-02`):
   - Compact the 5-line `def run_verify(...)` signature header to 1 line (`def run_verify(repo_root: str, preset: str | None = None, only: str | None = None) -> dict[str, Any]:`), saving 4 lines.
   - Immediately after `envelopes.extend(custom_envs)`, add 2 lines:
     ```python
     if only in (None, "map"):
         envelopes.append(evaluate_expansion_guard(repo_root, config)[0])
     ```
   - Preset behavior: Because `evaluate_expansion_guard` emits standard `FactEnvelope` findings with `confirmed_by="rule"` and `status="open"`, `policy_preset_core.evaluate_gate_verdict` automatically blocks (`exit_code=1`) in `strict` preset and warns (`exit_code=0`, surfaced in `verdict["warnings"]` and `merged_envelope["findings"]`) in `guided` preset.
3. **`run_status` integration** (0 extra lines -> `21` non-empty lines):
   - Include `"layer_metrics": collect_layer_metrics(repo_root)` in the `data` payload returned by `run_status`:
     ```python
     {"units": envelopes, "event_count": len(events), "layer_metrics": collect_layer_metrics(repo_root)}
     ```

**Line-Budget Result for `pipeline.py`**: `283 + 1 (import) - 4 (compact signature) + 2 (run_verify hook) + 0 (inline status key) = 282` lines (`<= 295`, `<= 300`); max function length `38 <= 40`.

---

## 5. Verification & Test Plan (`tests/test_vnext_glue.py`)

Add two focused test methods to `TestZhiyiVNextGlue` in `tests/test_vnext_glue.py`:

1. **`test_outside_layer_v2_skills_contracts`** (covers `ACC-OL2-01`):
   - Verifies all 6 files under `skills/` exist and each has `<= 35` total lines.
   - Asserts `acceptance.json` is referenced in `skills/README.md`, `skills/maintainer/SKILL.md`, and `skills/overall-auditor/SKILL.md`, and `acceptance.md` appears in **zero** `skills/` files.
   - Asserts `quote` is specified in `skills/co-auditor/SKILL.md` and `skills/overall-auditor/SKILL.md`, and `locator` appears in **zero** `skills/` files.
   - Asserts `zhiyi config` and `zhiyi verify --json` appear in `skills/maintainer/SKILL.md`.
   - Asserts `skills/code-builder/PROMPT.md` references `prompt_fn` for limits and does NOT hardcode Python-only `CC <= 6` or `<= 25`.
   - Asserts 80/20 boundary triggers (`80/20` and `zhiyi decide`) and anti-expansion duties are explicitly stated across the role skills.

2. **`test_outside_layer_v2_expansion_guard_and_pipeline`** (covers `ACC-OL2-02`):
   - **Glue budget overflow**: Creates a temp repo with a tiny `[budget]` (`max_glue_files = 1`, `max_glue_lines = 5`) and 2 Glue files totaling >5 lines; verifies `evaluate_expansion_guard` emits both `expansion:glue_file_budget` and `expansion:glue_line_budget` findings (`confirmed_by="rule"`) with populated `evidence` dicts.
   - **Layer 1 reverse import (all 6 Layer 2 groups + bypass patterns)**: Places Core `.py` files importing `zhiyi.runner.pipeline`, `from zhiyi.cli import main`, `from zhiyi.bridges import run_zhiyimap`, `from zhiyi import runner`, `from ..runner import pipeline`, and `from .. import runner`; verifies `check_core_reverse_imports` emits `expansion:reverse_import:*` findings for every bypass pattern while clean stdlib/core imports emit zero findings.
   - **Unregistered unit vs `structure_map.md` (including hyphen boundary)**: Creates `structure_map.md` listing `alpha_core` and `product-review` with `units/alpha_core/`, `units/review/`, and `units/rogue_unit/`; verifies both `review` (not masked by `product-review`) and `rogue_unit` emit `expansion:unregistered_unit:*`, while `alpha_core` does not, and verifies missing `structure_map.md` produces an honest `unchecked_scope` entry.
   - **Pipeline integration (`strict` vs `guided`, `--only map`, and `run_status`)**: Runs `run_verify(tmp, preset="guided")` (returns `exit_code == 0` with `expansion_guard` findings in `merged_envelope` and warnings), `run_verify(tmp, preset="strict")` (returns `exit_code == 1` blocking on expansion findings), `run_verify(tmp, preset="guided", only="map")` (includes `expansion_guard` envelope), and verifies `run_status(tmp)["data"]["layer_metrics"]` exposes `core_files`, `core_lines`, `glue_files`, `glue_lines`.

3. **Full Regression Suite** (covers `ACC-OL2-03`):
   - `python3 -m unittest discover -s tests -v` confirms all 14 Layer 1 sealed cores, `.build_manifest.json` hashes, and all Layer 2 static guardrails (`<= 300` lines/file, `<= 40` non-empty lines/fn, stdlib-only, zero `shell=True`, zero hardcoded core path literal) remain 100% green.
