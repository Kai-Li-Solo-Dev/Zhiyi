# AI Agent Playbook (v0.2)

> **English** | [繁體中文](agent-playbook.zh-TW.md)

**Read this page first before running Zhiyi as an AI agent.**  
Zhiyi enforces **4 deterministic keypoints (`KP1` → `KP4`)** at role boundaries so human intent stays intact and drift surfaces immediately.

---

## 1. The 4-Keypoint Pipeline (Single Source of Truth)

| Keypoint | Role | Input Whitelist | Outputs | CLI Command (v0.2) | Hard Forbidden |
|---|---|---|---|---|---|
| **KP1** | **Maintainer** + Human (+ **Overall Auditor** `--mode map`) | User request, throwaway prototype (oracle only) | `structure_map.md`, `units/<u>/spec.md`, `acceptance.json` | `zhiyi check-prep --unit <u>` · `zhiyi audit --mode map` · `zhiyi decide <id> ...` | Never copy-paste prototype structure into `structure_map.md`; never proceed with unresolved `[OPEN_AMBIGUITY]` |
| **KP2a** | **Architect** (zero-history) | `spec.md`, signed `decisions.json`, minimal unit slice | `design.md`, `function_lock.json`, `cases.json`, `prompt_<fn>.txt` | `zhiyi design --unit <u>` | Never write implementation code; never violate function-list lock or complexity caps |
| **KP2b** | **Cold Auditor** (zero-history, independent model) | `spec.md`, `design.md`, `cases.json` | `audit_report.json` | `zhiyi audit --unit <u> --mode unit` | Never inherit chat history; never audit with the same base model that authored the design |
| **KP3** | **Code Builder** (zero-history, no tools, **1 function / session**) | **Only** `prompt_<fn>.txt` | Single function implementation + `.build_manifest.json` | `zhiyi build --unit <u>` | **Never see `cases.json`**; Maintainer must **never** hand-write unit code to bypass Builder |
| **KP4** | **Maintainer** + **Overall Auditor** (`--mode diff`, cross-vendor) | Git diff, `FactEnvelope`, sealed manifests | `.zhiyi/reports/_repo_audit.json`, `.zhiyi/board.html` | `zhiyi verify --preset strict` · `zhiyi audit --mode diff` · `zhiyi status` | Never claim "done" verbally without real command exit codes and `unchecked` blind spots |

---

## 2. Canonical Role Names

Use these exact names everywhere:

- **Maintainer** — Lives in the main conversation with the human. Owns `structure_map.md`, `spec.md`, `acceptance.json`, `zhiyi decide`, and per-unit architectural alignment checks.
- **Architect** — Zero-history designer for one unit (`design.md`, `function_lock.json`, `cases.json`, per-function `prompt_<fn>.txt`).
- **Cold Auditor** — Zero-history KP2b unit auditor (`zhiyi audit --unit <u> --mode unit`). *(Note: the Layer-3 skill directory is `skills/co-auditor/SKILL.md` for backward compatibility, but the canonical role name is **Cold Auditor**.)*
- **Code Builder** — Zero-history, tool-disabled single-function implementer (`prompt_<fn>.txt` → one function per session).
- **Overall Auditor** — Zero-history system auditor that runs **only at KP1 (`--mode map`) and KP4 (`--mode diff`)** using a **different model vendor/family** from the author.

---

## 3. Model Preset & Zero-History Rules (No Cheating)

1. **Always check the user's configured preset first** (`zhiyi config show` or the user's stated `[models]` / `local_zone` preset).
2. **Never silently fall back to your own host subagents** or hand-write unit code as Maintainer because it feels faster. If a preset model fails or struggles, **stop and report the diagnosis to the human**.
3. **One function per session for Code Builder**: Architect writes one `prompt_<fn>.txt` per function; Code Builder implements one `def` per isolated turn. If a function is too hard for Code Builder, the problem is upstream (`spec.md` / `design.md` data representation is not simple enough) — **fix upstream, do not loop retries or split functions behind the lock**.
4. **Cold Auditor & Overall Auditor independence**: Use a different model brand/family (or an independently trained CPT-LoRA model explicitly verified by the human) so the auditor does not share the author's blind spots.

---

## 4. Prototype vs. Structure Map

- **Prototype** is throwaway discovery code. Build it fast to learn real inputs, edge cases, and failure modes.
- **Structure Map (`structure_map.md`)** is cut from the **product concept** (clear Core / System / Supply or Glue zones). **Never** copy-paste the prototype's layout into `structure_map.md`; keep the prototype only as an oracle to compare outputs against.

---

## 5. Maintainer's Per-Unit Anti-Drift Checklist

After **every** unit is sealed by `zhiyi build --unit <u>`:

1. **Zone purity check**: Verify the unit stayed strictly within its intended boundary in `structure_map.md` (no Supply logic leaking into System/Glue, no I/O or reverse imports leaking into pure Core).
2. **Use the companion trio** (see [`skills/zhiyi-trio/SKILL.md`](../skills/zhiyi-trio/SKILL.md)):
   - `zhiyimap` — confirm module boundaries and dependency graph;
   - `zhiyilink` — confirm Spec ↔ Code has no silent drift;
   - `zhiyienv` — confirm env/config boundaries are clean.
3. **Receipt-only reporting**: Report real CLI output (`zhiyi verify --json`, exit code, passing counts, and any `unchecked` blind spots).

---

## Related Docs

- [Quickstart & CLI Contract](quickstart.md) — Install, canonical layout, all 13 v0.2 CLI commands, exit codes, MCP.
- [3 Modes & Model Setup](models.md) — Host Agent, Cloud API, and Hybrid `local_zone` (`llama-server`) wiring.
- [Daily Workflow](using-zhiyi.md) — Problem cutting, 80/20 cooperative mode, and the 5 non-overridable invariants.
- [4-Keypoint Pipeline Spec](pipeline-spec.md) — Complexity limits, The Law, and detailed gate semantics.
