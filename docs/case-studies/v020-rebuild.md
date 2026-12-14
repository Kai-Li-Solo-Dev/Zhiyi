# Case Study: Rebuilding Zhiyi `v0.1` → `v0.2.0` (Cutting the Harness in Half)

> **English** | [繁體中文](v020-rebuild.zh-TW.md)

**Date:** 2026-12-14 · **PR:** [#162](https://github.com/Kai-Li-Solo-Dev/Zhiyi/pull/162)  
**Thesis tested:** When a codebase accumulates structural debt, stop patching the old skeleton — redraw `structure_map.md`, throw the old code away, rebuild from the map, and close every seam with real-machine testing.

---

## Before vs. After (`zhiyi/` Product Code)

| Metric | `v0.1` (`main` before #162) | `v0.2.0` (after #162) | Delta |
|---|---|---|---|
| **Files in `zhiyi/`** | 92 files | **52 files** | **-43%** |
| **Total lines in `zhiyi/`** | 18,574 lines | **9,292 lines** | **-50%** |
| **Core complexity** | 37 functions `CC > 10` (CI ratchet) | **14 Core units, all `CC <= 6`, `<= 25` lines/fn** | Eliminated ratchet |
| **Runtime Python dependencies** | `ruff>=0.8.0` | **0 (pure Python 3.11+ stdlib)** | Zero deps |
| **Core blind test cases** | Scattered legacy tests | **853 blind cases + 21 E2E glue tests** | Manifest-hashed |
| **Open structural issues** | 13 open issues (`#17`–`#160`) | Core & sandbox converged; 3 companion bridges live | — |

Despite cutting product code in half, `v0.2.0` **added** native `api` and `local_zone` model transports, 5 built-in language presets + `[lang.<name>]` TOML overrides, unified CLI/MCP (`13` commands), `expansion_guard`, and live JSON → `FactEnvelope` bridges for `Zhiyimap`, `Zhiyilink`, and `Zhiyienv`.

---

## Why Rebuild Instead of Patch?

By `v0.1`, Zhiyi had grown to 92 files carrying mixed English/Chinese filenames, hardcoded personal `$HOME` defaults, `send.sh` + `prlimit --as=2GB`, and 37 functions above `CC 10`. Patching those 13 open issues on top of the old layout would have made it heavier and harder to reason about.

Instead, we froze `v0.1` as a requirements reference and redrew [`structure_map.md`](../../structure_map.md) around a **three-tier dichotomy**:
1. **Layer 1 — System Core**: 14 zero-I/O, pure-stdlib units in a strict DAG.
2. **Layer 2 — System Glue**: Thin I/O shells (`<= 300` lines/file, `<= 40` lines/fn) delegating every verdict to Core.
3. **Layer 3 — Outside System**: 5 swappable role skills + Human sign-off.

---

## Real-Machine Verification Loop (`r1` → `r7`)

A critical lesson from this rebuild: **Layer 1 Core (853 blind cases) had zero regressions across all 7 iterations.** Every real bug surfaced in **Layer 2 Glue seams** when tested against real models, real `bwrap`, and real companion binaries:

| Round | What real-machine testing caught | Root cause & fix |
|---|---|---|
| **r1** (All-Cloud DeepSeek + Hybrid RTX 3060 Gemma 4 12B) | 1. `bwrap` failed inside `/tmp` (`Can't chdir`) and didn't hide `$HOME` filesystem.<br>2. `local_zone` `reset_slot` hit HTTP `501` without `--slot-save-path`.<br>3. Raw `/completion` had no `n_predict`/`stop`, timing out at 60s.<br>4. `model_client` lacked native `api`/`local_zone` transports.<br>5. 5 CLI commands were registered but unwired. | Fixed `bwrap` mount order (`--tmpfs /tmp` & `--tmpfs $HOME` before `--bind <cwd>`), added `n_predict`/`stop` + `501` hint, implemented native `api`/`local_zone` transports, wired all CLI commands (`r2`: 11/11 pytest). |
| **r2** (Native `model_client` + full CLI in `/tmp`) | 1. `zhiyi decide` → `zhiyi audit` crashed (`exit 3: effective_status is invalid`).<br>2. `zhiyi build` ran `importlib` on host and hardcoded `zhiyi/core/<unit>.py`.<br>3. Gemma 4 degraded to `000000...` on raw `/completion` without its native `<\|turn>` template. | Unified ledger I/O + reconcile in `_config_io.py`, extracted sandboxed `_exam_runner.py` reading `target_src_root`, added `POST /apply-template` to `local_zone` (`r3`: 14/14 pytest). |
| **r5 → r6** (Live `Zhiyimap` v2.1.0 + `Zhiyilink` + `Zhiyienv` v0.3.1) | 1. Bridges passed `--format json` instead of each tool's real CLI flags and lacked native JSON → `FactEnvelope` adapters.<br>2. `doctor --strict` test assumed a missing tool and failed once all 3 tools were installed (`unchecked=0`). | Added native JSON adapters for all 3 bridges and fixed the environment-dependent test (`r6`: 20/20 pytest, `doctor --strict` exit `0`). |
| **r7** (Pre-PR polish + Cross-Vendor Audit + Multi-OS CI) | 1. Non-`--json` terminal output printed single-line JSON.<br>2. **DeepSeek cold audit** caught Python `3.14` in CI matrix missing from `pyproject.toml` classifiers.<br>3. **Windows CI** caught two real truths: native Windows correctly enforced Tier-2 fail-closed (`exit 3`), and git CRLF broke `.build_manifest.json` SHA-256 checks. | Added `_text_render.py` (`21/21` pytest), added Python `3.14` classifier, asserted Windows `exit 3` in CI, and added `.gitattributes` (`* text=auto eol=lf`) → **7/7 CI green across Linux, macOS, and Windows**. |

---

## Takeaways for Maintaining Real Projects

1. **Small, contract-locked units let strong models move safely at high speed.** Zero-history subagents on 14 small DAG units rebuilt the core cleanly without long-chat drift.
2. **Unit tests alone miss Glue seams.** Running real DeepSeek API, real local `llama-server`, real `bwrap` in `/tmp`, and real `Zhiyimap`/`Zhiyilink`/`Zhiyienv` binaries caught every integration bug before merge.
3. **Cross-vendor pre-PR audit pays for itself.** Running a cold DeepSeek audit on a Gemini-authored PR immediately caught a packaging/CI mismatch (`pyproject.toml` missing Python 3.14).
4. **Deleting code is maintenance.** Cutting 18.5k lines down to 9.3k lines with zero runtime dependencies is the clearest sign that rebuilding from a better map beat patching the old one.
