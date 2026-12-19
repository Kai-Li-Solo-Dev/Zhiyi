# Zhiyi Layer 3 Role Skills & Builder Prompt

Layer 3 holds all AI role definitions outside the deterministic System (Layer 1 Core + Layer 2 Glue).
Teams customize role behavior here without altering sealed Core invariants.

## Roles & Canonical Artifacts
- `maintainer/SKILL.md` — Interactive partner with Human; owns `structure_map.md`, `spec.md`, `acceptance.json`, and CLI orchestration.
- `architect/SKILL.md` — Designs one unit (`design.md` with Non-Goals, File Scope, Function List Lock, and black-box `cases.json`).
- `co-auditor/SKILL.md` — **Cold Auditor** (canonical role name): cold read-only KP2b unit auditor for `spec.md`, `design.md`, and `cases.json` (`role: "co_auditor"`).
- `overall-auditor/SKILL.md` — Cold read-only system auditor for `gate_map` / `gate_diff` (`role: "overall_auditor"`).
- `code-builder/PROMPT.md` — Single-turn, tool-disabled prompt injected by `zhiyi/runner/model_client.py` in an isolated empty directory.
- `zhiyi-trio/SKILL.md` — Companion 3-tool workflow (`zhiyimap` → `zhiyilink` → `zhiyienv`) for narrowing the working zone before reading source and verifying spec/env boundaries pre-PR.

## Operating Discipline
- **80/20 Boundary Rule**: Routine work inside `structure_map.md` and `[budget]` limits runs autonomously through deterministic gates; boundary changes (new files/units, public APIs, external deps, budget raises, or decision overrides) require `zhiyi decide` and a `structure_map.md` update first.
- **Anti-Expansion Contract**: Every role guards against silent sprawl—unregistered units/files, Glue helper-file sprawl, Layer 1 reverse imports, and unapproved dependencies.
- **Receipt-Only Done**: Completion is never a verbal claim; report the real `zhiyi verify --json` verdict, exit code, and every `unchecked` blind spot.
