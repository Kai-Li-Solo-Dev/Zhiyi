# Quickstart & CLI Contract (v0.2.0)

## Install

```bash
pip install zhiyi
# or from source:
pip install -e .
```

Python `>= 3.11`, zero third-party runtime dependencies.

## Canonical Project Layout

```text
your-repo/
├── zhiyi.toml                      # preset (guided/strict), target_src_root, [gates]
├── structure_map.md                # architectural blueprint
├── src/<unit>.py                   # target_src_root (default "src")
├── .zhiyi/
│   ├── decisions.json              # fingerprint-bound human decision ledger
│   ├── events.jsonl                # append-only drift & gate event stream
│   └── board.html                  # read-only HTML status board
└── units/<unit>/
    ├── spec.md                     # SPEC-* IDs and [OPEN_AMBIGUITY: ...] markers
    ├── acceptance.json             # executable / paper acceptance contract
    ├── design.md                   # unit design
    ├── function_lock.json          # locked function list & complexity budget
    ├── cases.json                  # blind unit test cases
    ├── audit_report.json           # cold auditor report verified by report_verify_core
    └── .build_manifest.json        # SHA-256 sealed build proof
```

## Full CLI Workflow (KP1 → KP4)

```bash
# 0. Bootstrap, inspect config & verify environment
zhiyi setup
zhiyi doctor --json
zhiyi config show
zhiyi config set harness.preset guided

# 1. KP1: Check spec & acceptance (blocks if [OPEN_AMBIGUITY] exists)
zhiyi check-prep --unit url_guard
zhiyi decide DEC-01 confirm --reason "Preserve URL path case"

# 2. KP2a & KP2b: Validate locked design & synchronously verify auditor citations
zhiyi design --unit url_guard
zhiyi audit --unit url_guard --mode unit

# 3. KP3: Run sandboxed exam + complexity gate + seal .build_manifest.json
zhiyi build --unit url_guard

# 4. KP4: Pre-PR gates, status, and read-only board
zhiyi verify --preset guided        # local exploration (warns on unchecked/rule failures)
zhiyi verify --preset strict        # pre-PR (blocks on any missing tool or rule failure)
zhiyi status
zhiyi board --output .zhiyi/board.html
```

## Machine-Readable Contract & MCP

Every command supports `--json` and uses one shared registry (`cli_registry_core`) with standard exit codes:

| Exit code | Meaning |
|---|---|
| `0` | Passed (or `warn` under `guided` preset) |
| `1` | Gate blocked (ambiguity, design/audit/exam/complexity violation, or `strict` block) |
| `2` | Usage or contract error (bad flags, missing required files) |
| `3` | System, environment, config corruption, or sandbox error |

To expose all Zhiyi commands directly to an MCP-compatible agent:

```bash
zhiyi mcp
```
