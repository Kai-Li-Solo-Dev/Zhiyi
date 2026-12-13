---
name: zhiyi-gate
description: Thin integration contract for upper coding agents (Claude Code, Cursor, Codex, Antigravity, CI) calling Zhiyi gates via CLI.
---

# Zhiyi Gate Contract (`zhiyi-gate`)

Call `zhiyi` with `--json` whenever you want a fail-closed, machine-readable gate verdict:

```bash
zhiyi status <repo_or_unit> --json        # read-only progress & drift summary
zhiyi run <unit_dir> --json               # ordered KP1 -> KP4 execution (fail-closed)
zhiyi verify <repo> --no-llm --json       # deterministic pre-PR checks (scope, check-repo, audit-product)
zhiyi check-prep <unit_dir> --json        # single gear (also: check-design, audit, build-unit, build)
```

## Exit Codes
- `0` — Passed (or read-only query succeeded).
- `1` — Gate blocked (normal protection; route upstream by `owner`).
- `2` — Usage or environment error (missing arg, bad flag, missing tool/config).
- `3` — Internal harness error.

## Reading `--json` & Routing by `owner`
Every gate and v2 command returns:
`{"command", "target", "passed", "exit_code", "owner", "llm", "headline", "errors", "blind_spots", "report_path", "next"}`

- `owner == "MAINTAINER"` -> Fix `structure_map.md`, `spec.md`, or `acceptance.json` (ask the human on `[HUMAN_DECISION]`).
- `owner == "ARCHITECT"` -> Run `next` (usually `zhiyi architect <unit> --only <fn> "<reason>"`).
- `owner == "ENV"` / `"GUARD"` -> Fix setup (`zhiyi setup` / `zhiyi doctor`) or scope boundary (`zhiyi scope`).

**Hard rule:** Never hand-patch generated unit code downstream to bypass a `BLOCK`. Always fix upstream and re-run the gate.
