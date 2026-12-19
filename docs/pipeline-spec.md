# Zhiyi 4-Keypoint Pipeline Specification (`KP1 -> KP4`, v0.2)

> **English** | [繁體中文](pipeline-spec.zh-TW.md) · For the 1-page quick reference table, see [AI Agent Playbook](agent-playbook.md).

Zhiyi enforces **only four deterministic keypoints** at role boundaries and leaves everything between keypoints free.

Who reads this: the agent building a unit, before it starts; anyone changing Zhiyi itself, before adding anything. For CLI flags and project layout, see [Quickstart & CLI Contract](quickstart.md). For model/preset setup, see [3 Modes & Model Setup](models.md).

## The Law

> The number of functions is fixed: no splitting, no adding. A function that gets stuck or goes over the complexity limit means its data representation is not basic enough. Go back and redefine what it receives, what it returns, and its data representation. Do not split the function.

`zhiyi design --unit <u>` enforces this with `function_lock.json`: once a unit's function list is locked, any rename, addition, or removal is blocked.

## Complexity & Readability Targets

Zhiyi enforces per-function simplicity limits in code (`zhiyi/core/complexity_core.py`) across all five built-in unit languages:

| Language | Build Gate: Max Cyclomatic Paths | Max Nesting Depth | Max Non-Empty Lines / Function |
|---|---:|---:|---:|
| **Python** | `6` | `3` | `25` |
| **Rust** | `10` | `3` | `40` |
| **C** | `10` | `3` | `40` |
| **Go** | `10` | `3` | `40` |
| **TypeScript** | `10` | `3` | `40` |

## The Four Keypoints

### KP1 — Human ↔ Maintainer (`zhiyi check-prep --unit <u>`, `zhiyi audit --mode map`)

- **One real case first.** Before cutting units, the Maintainer picks one real case that separates different readings of the request and records what comes in, who gets which result, and what they can do next without redoing a judgment.
- **Map & Spec.** The Maintainer writes `structure_map.md` (cleanly separating Core from System/Glue/Supply; acyclic unit DAG), `units/<u>/spec.md` (Goal, numbered `SPEC-*` requirements, Scope & Boundaries, `[OPEN_AMBIGUITY: ...]` markers), and `units/<u>/acceptance.json`.
- **Resolving ambiguity.** Any `[OPEN_AMBIGUITY]` blocks `zhiyi check-prep --unit <u>` until the human resolves it with `zhiyi decide <DEC-ID> confirm|reject --reason "..."` (recorded in `.zhiyi/decisions.json`).
- **Map audit.** Optionally (and recommended before building new architectures), run the cross-vendor **Overall Auditor** with `zhiyi audit --mode map`.
- **Gate:** Only when `zhiyi check-prep --unit <u>` passes (exit `0`) does the Architect start.

### KP2 — Architect → Cold Auditor (`zhiyi design --unit <u>`, `zhiyi audit --unit <u> --mode unit`)

- **Maintainer never hand-writes `design.md` or `cases.json`.** Dispatch **Architect** with zero conversation history (only `spec.md`, signed `decisions.json`, and the minimal unit slice).
- **Architect deliverables:** `design.md`, `function_lock.json`, black-box `cases.json`, and per-function `prompt_<fn>.txt` cards.
- **KP2a (`zhiyi design --unit <u>`), hard gate:** verifies `function_lock.json` (The Law), requirement coverage, complexity budget, and `cases.json` contract.
- **KP2b (`zhiyi audit --unit <u> --mode unit`), Cold Auditor:** zero-history, read-only semantic review of `spec.md` + `design.md` + `cases.json`. Produces `audit_report.json` (`VERDICT: PASS` or `VERDICT: FLAG`), synchronously verified by `report_verify_core` (verbatim citations, no relitigation of unchanged signed decisions).

### KP3 — Blind Code Builder (`zhiyi build --unit <u>`)

- **One function per session:** Code Builder implements **one function at a time** from its `prompt_<fn>.txt` card in an isolated, zero-history, tool-disabled session.
- **Blind to `cases.json`:** Code Builder never sees `cases.json`.
- **Sandboxed exam & seal:** `zhiyi build --unit <u>` runs `cases.json` and complexity checks inside the Tier-1 sandbox (`bwrap` / `seatbelt`) and seals `.build_manifest.json` with SHA-256 hashes.
- **Fail-stop, no retry loops:** On repeated failure or complexity breach, stop and fix the upstream `spec.md` / `design.md` data representation. Never grind retries or hand-write unit code as Maintainer.

### KP4 — Repo Verification & Pre-PR Audit (`zhiyi verify`, `zhiyi audit --mode diff`, `zhiyi status`, `zhiyi board`)

- **Per-unit alignment check:** After every sealed unit, Maintainer confirms the unit stayed inside its `structure_map.md` zone (and runs `zhiyimap` / `zhiyilink` / `zhiyienv` as needed).
- **Pre-PR gates:** Run `zhiyi verify --preset strict` (enforces `expansion_guard`, sealed manifests, companion tool bridges, and executable acceptance proofs — `paper` acceptance items work for KP1 only, never as PR proof).
- **Cross-vendor Overall Auditor:** Run `zhiyi audit --mode diff` using a **different model vendor/family** from the author to write `.zhiyi/reports/_repo_audit.json`.
- **Receipt-only closeout:** Report real `zhiyi verify --json` exit codes, sealed unit counts, `zhiyi status`, and any `unchecked` blind spots.
