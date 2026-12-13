# Models, Slots and the Author's Setup

> Moved out of the main README. All slots are model-agnostic; this page is guidance, not a requirement.

## Models and Cost

Each pipeline role is a slot in `zhiyi.toml`. Any slot can use:

- **an OpenAI-compatible API** (DeepSeek, OpenRouter, OpenAI, …),
- **a subscription CLI** (`mode = "command"`, e.g. `claude -p`) run in an empty temp dir, or
- **a local `llama-server`**, e.g. the companion [Gemma 4 CPT-LoRA adapters](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA) (Apache 2.0).

> **Local results depend on the CPT-LoRA training.** Every local-model run in this repo (for example [`local-vault-hybrid`](../examples/local-vault-hybrid/) and [`focus-log`](../examples/focus-log/)) uses these continued-pretraining adapters, not stock Gemma 4. In the author's runs, the untrained base models behaved differently in Zhiyi's roles: they got caught in thinking loops and did not follow the role formats reliably. Expect different results if you plug in an untrained local model.

Pipeline cost (Architect + Auditor + Builder) is typically **a few cents per unit**; `zhiyi cost` reports the exact figure from committed `usage.jsonl` files. **Most of the real cost is your Maintainer agent session**, which Zhiyi does not run or bill (in the `local-vault` benchmark it used about 3× the pipeline's tokens). Training notes for the local adapters are in [`lora-data-concept.md`](lora-data-concept.md).

## Switching Models (`zhiyi models`)

You do not need to edit the `[models.*]` tables by hand. Running `zhiyi models use <preset>` without `--slot` switches **all three pipeline roles** (`architect`, `auditor`, `builder`) at once; add `--slot all` to include the optional Overall Auditor (`gate`).

### All-Cloud One-Line Presets

| Goal | Command | Auth |
|---|---|---|
| **All Claude** (subscription CLI) | `zhiyi models use claude-cli` | Claude Code subscription (no API key) |
| **All Claude** (API via OpenRouter) | `zhiyi models use openrouter --model anthropic/<claude-model>` | `export OPENROUTER_API_KEY=...` |
| **All Gemini** (subscription CLI) | `zhiyi models use gemini-cli` | Gemini CLI login (no API key) |
| **All Gemini** (Google API) | `zhiyi models use gemini --model <gemini-model>` | `export GEMINI_API_KEY=...` |
| **All Grok** (xAI API) | `zhiyi models use xai --model <grok-model>` | `export XAI_API_KEY=...` |
| **All OpenAI** (API / Codex CLI) | `zhiyi models use openai --model <gpt-model>` or `zhiyi models use codex-cli` | `export OPENAI_API_KEY=...` / Codex login |
| **All DeepSeek** (API) | `zhiyi models use deepseek` | `export DEEPSEEK_API_KEY=...` |
| **Any cloud model** (OpenRouter) | `zhiyi models use openrouter --model <vendor/model>` | `export OPENROUTER_API_KEY=...` |

```bash
zhiyi models                                        # each role, what it uses, ready or not
zhiyi models use claude-cli --slot all              # architect, auditor, builder, AND gate -> `claude -p`
zhiyi models use ollama --model <name> --slot builder   # only the Builder -> local Ollama
zhiyi models use custom --url <https://.../v1/chat/completions> --model <name> --key-env MY_KEY
zhiyi models use claude-cli --slot gate             # only the optional Overall Auditor
```

Each role can use a different provider. Set them one by one with `--slot`, or all in one line with
`role=preset[:model]`:

```bash
zhiyi models use architect=deepseek builder=ollama:qwen3 auditor=gemini-cli gate=claude-cli
```

Roles: `architect` (Architect), `builder` (Code Builder), `auditor` (KP2b spec audit), `gate` (Overall Auditor).
Every role is checked before anything is written, so one wrong item changes nothing. For `--url` / `--key-env`,
use the one-role form. A slot that names its key (`api_key_env`) only ever gets that key, never another
provider's.

Presets: `claude-cli`, `codex-cli`, `gemini-cli` (no API key), `deepseek`, `openai`, `gemini`, `xai`, `openrouter`,
`ollama`, `custom`. `--slot` takes a comma list of `architect,auditor,builder,gate`, or `all` (default: the first
three). Only the tables being switched are rewritten; other settings and comments stay, and the old file is kept as
`zhiyi.toml.bak`. A Builder set this way is used by units whose `mode.txt` says `writer: deepseek` or
`writer: config`. The rest of this page explains what the presets write.

## Slot Modes

Every model slot in `zhiyi.toml` supports one of three modes:

- **Standard (cloud, no GPU)**: point the slot at any OpenAI-compatible API (DeepSeek, OpenRouter, OpenAI, an Anthropic proxy, …).
- **Subscription CLI (`mode = "command"`)**: for example `command = ["claude", "-p", "--tools", ""]`, or the Codex / Gemini CLI non-interactive flags (see `zhiyi.toml.example`). Zhiyi pipes the prompt via `stdin`, runs every call in a fresh empty temp directory with `shell=False` so the Builder stays blind to `cases_*.json`, and reads `stdout`. *Check your subscription's terms of service and rate limits before automated use.*
- **Hybrid local**: run `auditor` and `builder` on local `llama-server` endpoints (e.g. Gemma 4 12B / E4B CPT-LoRA) for $0 marginal cost and offline use.

When `zhiyi build-unit` sends a function, the unit's `mode.txt` `writer` picks the Builder:
- `writer: config` — use exactly the `[models.builder]` slot (any mode above: a subscription CLI, an OpenAI-compatible url, a local server). If the slot is missing, the send stops with an error instead of using another model. Use this for any Builder that is not one of the presets below.
- `gemma4` / `gemma4-e4b` / `gemma4-base` — the author's local presets.
- `deepseek` — the cloud path (the name is historical; any model works): the `[models.builder]` slot. If the slot is missing, the send stops and points at `zhiyi models`; it no longer falls back to a built-in endpoint. A local preset that cannot get its GPU falls back to this path. `init-unit` writes this value.

The run record (`場.jsonl`) names the model that was actually used.

## Linking Your Own Subscription CLI (`mode = "command"`)

Any AI CLI works in `mode = "command"` as long as its command satisfies **three rules**:
1. **Non-interactive stdin → stdout**: reads the prompt from `stdin` and prints the plain reply to `stdout`.
2. **All tools disabled**: file/shell tools MUST be turned off so the Builder stays blind to `cases_*.json` and the Auditor stays read-only.
3. **No personal global rules/hooks**: disable user-level memory or `CLAUDE.md`-style overrides so the slot runs neutral.

**Tested Claude Code config** (used in `examples/dogfood-precheck/` and `[models.gate]`):
```toml
[models.gate] # also works for architect, auditor, or builder (set `writer: config` in mode.txt)
mode = "command"
command = ["claude", "-p", "--tools", "", "--setting-sources", "project"]
```

**1-second smoke test before editing `zhiyi.toml`** (for Claude, Codex, Gemini, or any custom CLI):
```bash
printf "Reply with exactly: OK\n" | <your-cli-command>
```
If it prints `OK` cleanly with exit code 0 and does not touch disk, drop that exact argv list into `command = [...]` and run `zhiyi doctor`.

## Recommended Presets by Role

| Role | Recommended | Why |
|---|---|---|
| **Lead / Maintainer** | Frontier long-context model (Gemini, Claude, GPT) | Needs long-context comprehension for `structure-map` reviews and CLI orchestration. Never spends tokens hand-writing unit code. |
| **Architect** | High-value reasoning API (e.g. DeepSeek) | Needs clean decomposition and JSON test-case design, not long chat history. |
| **Auditor (KP2b)** | Local Gemma 4 12B CPT-LoRA, or a separate cloud model | Must be cold and independent (no chat history). No flagship needed. See [12B Base vs. CPT A/B note](../benchmarks/cpt-auditor-ab/README.md). |
| **Builder (KP3)** | Local Gemma 4 E4B CPT-LoRA, or DeepSeek fallback | Narrow, single-function, blind execution. No flagship needed. |
| **Overall Auditor (`[models.gate]`)** | Stateless read-only frontier CLI (e.g. `claude -p --tools ""`) | Runs `zhiyi gate map` (before KP1, `PASS / BLOCK` with optional notes) and `zhiyi gate diff` (before PR, `PASS / FAIL / UNSURE`) with no chat history and no rewrite proposals — checks overall fit and major problems only. |
| **Scout / Log Gate** | Local 12B or a cheap fast cloud model | Mechanical AST compression and failure-log filtering (`zhiyi gate log`); keeps the Maintainer's context lean. |

## Author's Daily Setup

Hardware: AMD Ryzen 5 3500X (6-core), 32 GB RAM, RTX 3060 (12 GB) + RTX 2060 (6 GB), Linux (Omarchy / Arch-based).

| Role | Model | Where | Marginal cost |
|---|---|---|---|
| Lead / Maintainer | Gemini 4 Neon (Antigravity CLI) | Cloud subscription | Subscription |
| Architect | DeepSeek V4.1 (`deepseek/deepseek-v4.1-flash-1017`) | OpenRouter | ~$0.004–$0.01 / unit |
| Cold Auditor | Gemma 4 12B CPT-LoRA (`Q4_K_M`) | RTX 3060 via `llama-server` (on demand, 5 min idle unload) | $0 |
| Builder | DeepSeek V4.1 (or Gemma 4 E4B CPT-LoRA `Q4_K_M` on RTX 2060) | OpenRouter / local `llama-server` | Cents per run / $0 |
| Overall Auditor (`[models.gate]`) | Claude CLI (`claude -p --tools "" --setting-sources project`) | Cloud subscription | Subscription |
| Scout / Log Gate | Gemma 4 12B (or DeepSeek) | Local / cloud | $0 |

### Also tested: Claude Code as Maintainer (2026-12-10)

The `precheck_all` rebuild ([case study](../examples/dogfood-precheck/CASE_STUDY.md)) ran with Claude on every
cloud role, to show the setup works with Claude too:

| Role | Model | Where | Marginal cost |
|---|---|---|---|
| Lead / Maintainer | Claude Code | Cloud subscription | Subscription |
| Architect | Claude, `mode = "command"` (`claude -p --tools "" --setting-sources project`) | Same subscription | Not metered |
| Cold Auditor | Gemma 4 12B CPT-LoRA | RTX 3060, local | $0 |
| Builder | Claude, `mode = "command"`, unit `mode.txt`: `writer: config` | Same subscription | Not metered |

What it was like:
- **It works**: 5 units, 40 functions, `precheck_all` CC 59 → 4. Architect calls took 69–264 s.
- **Keep the CLI neutral.** A bare `claude -p` still loads your personal `CLAUDE.md` and hooks.
  `--setting-sources project` removes them; `--bare` would switch billing to an API key. Setup: see *Linking Your Own Subscription CLI* above.
- **Cost is not visible.** 51 of 64 pipeline calls ran on the subscription, so `zhiyi cost` shows `sub (n/a)`, not
  a price. API slots are measurable to the cent.
- **The Maintainer still needed stopping.** Claude Code first wrote the map, spec and golden cases in one go without
  discussing them, then wanted to lock the old behavior as the proof. About ten stops from the human came before any
  model was called. The same afternoon, Antigravity (Gemini) cut a different corner: it hand-wrote the feature and
  skipped KP1–KP4. Side by side: [two Maintainers](case-studies/two-maintainers.md).
- **A new path finds harness bugs.** Using a subscription CLI as Builder hit bugs no earlier run had: `writer:` was
  ignored (now `writer: config`, PR #50) and `build-unit` ignored `[models.builder]` (PR #49).

### Also tested: Claude on every role, a TypeScript game (2026-12-12)

A canvas game for young children (one legacy HTML file) was rebuilt as 6 TypeScript units with
Claude on **every** role: Maintainer (Claude Code), Architect, cold Auditor, Builder and Overall
Auditor (all `claude -p --tools "" --setting-sources project`). The owner stopped the run after
2 of 6 units were fully built (5 and 19 functions, every Builder call passed in one shot).

What it showed — role fit matters more than model strength:
- **Checking roles fit Claude well.** The cold audit and the Overall Auditor caught real design
  gaps: an event without the colour the map requires, a keyboard rule the Architect invented,
  a spec clause no case could detect, a hit window tested on one side only.
- **Producing roles did not.** The Maintainer over-specified (input checks in every function,
  exact values for visual effects), so each audit found new gaps: about 12 rounds for 4 units.
  The Architect still split functions when told not to and miscomputed one reference value.
- **Builder:** no evidence against Claude, but nothing gained either; command mode cannot meter cost.
- **Harness bugs found:** a same-named function pulled in an earlier TypeScript unit without its
  types; a locked function list blocks renaming; `init-unit` has no language option.

This matches the table above: a frontier model on the checking roles, fast models on the producing ones.

All-cloud examples and benchmarks (`bill-split`, `env-lint`, `semver-check`, `local-vault`) deliberately skip local GPUs so anyone can reproduce them with an API key alone.

## Choosing a Maintainer Model (Author's Experience, YMMV)

For the Maintainer, benchmark scores matter less than **how easily you can spot the model's failure mode**:

- **Gemini** (author's default): strong long-context comprehension; when it gets overconfident, it tends to be visible enough to catch quickly.
- **Claude**: very capable and articulate; its strong sense of "what is right" can occasionally steer a design away from the user's intent in a way that sounds reasonable enough to be hard to notice early.
- **GPT**: strong in general workflows; in the author's strict role-separated runs it was more prone to deciding "this is enough", crossing role boundaries, or not surfacing silent failures.

Pick whichever model's failure modes you read best.

## Other Local Builders the Author Tried

**Flint 40B (terse, less-reasoning variant)** and **Inkling 2 Mini** both work as Code Builders, but take **several minutes per function**, while Gemma 4 E4B and DeepSeek finish in **20–70 seconds**. Their built-in presets were removed in the package refactor (#15); to use them or any other local model, point the `builder` slot in `zhiyi.toml` at its OpenAI-compatible endpoint (e.g. a `llama-server` on `http://127.0.0.1:8081/v1`).

## Companion LoRA Adapters

GGUF LoRA adapters: [`Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA`](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA) — `gemma4-e4b-cpt-lora-level1.gguf` (Builder) and `gemma4-12b-cpt-lora-level12.gguf` (Auditor). Apache 2.0. Read [`lora-data-concept.md`](lora-data-concept.md) before training or forking your own.
