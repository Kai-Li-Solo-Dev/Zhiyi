# <Product Name> Structure Map (Template: CLI Tool)

## 0. Usage
- **Who / when**: <who runs this CLI and in what situation>
- **With what**: `<cli-command> <args>` (input format -> stdout/stderr + exit codes)
- **Scale and bounds**: <typical and max input sizes, value ranges>
- **What they value (ranked)**: 1. <top priority> 2. <second> 3. <third>
- **Out of scope**: <what this tool deliberately does not handle>

## 1. Reference Structure
- Reference: `ruff` / `ripgrep` / `gh` (thin CLI argument layer + pure core engine + isolated I/O layer).
- What it buys: Pure core runs millisecond-fast tests without disk/network; CLI layer only owns exit codes, stdout/stderr, and `Next:` guidance.

## 2. Current Structure
- Fresh project initialized; no implementation code yet.

## 3. Target Structure
- **Pure Core (`strict`)**: All parsing, validation, state transitions, and formatting live in pure units produced via Zhiyi `KP1 -> KP4`.
- **Thin CLI Shell (`shell`)**: Handles `sys.argv`, loads config, calls Pure Core, prints result + `Next:` guidance.
- **Seam Dry-Run**: `cli.py` reads input -> calls `core_unit.process(raw)` -> receives normalized dict or `ValueError` -> prints `stdout` (exit 0) or `stderr` (exit 1).

## 3a. Deliberately accepted (wide on purpose)
- <Cases considered and accepted as-is because they stay visible to users and do not silently break results within Usage.>

## 4. Units
1. core_unit (lang: python | deps: none): Pure parsing, validation, and result formatting (zero disk/network I/O)
