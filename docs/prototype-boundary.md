# Prototype Before the Map: Finding Real Boundaries

> **English** | [繁體中文](prototype-boundary.zh-TW.md)

`docs/using-zhiyi.md` explains *why* you should prototype before handing work to Zhiyi. This guide covers *how* to run that prototype so it produces clean boundaries instead of wasted code—and how to recognize when to re-scope or stop.

---

## When You Need a Real-Data Prototype

Skip the prototype and go straight to `structure_map.md` when the rules are already clear and the inputs are clean (for example, a fixed file format or pure calculation).

Run a **real-data prototype** first when:

- the input comes from messy external systems (mailboxes, third-party APIs, multi-language repositories);
- you do not yet know how many edge cases live in the long tail; or
- you are not sure whether the work left over for the human after automation is actually manageable.

---

## Three Rules for a Zhiyi Prototype

1. **Run it on real data, not five toy fixtures.** Toy examples never expose long-tail volume. If your real problem is a 180,000-email inbox or a messy production repo, run the prototype on a real slice of it.
2. **Time-box it and ignore structure.** Spend 1–3 hours, skip KP1–KP4, skip clean abstractions. The prototype only exists to test where deterministic rules break.
3. **The output is a Boundary Sheet, not code.** Do not promote prototype code into production units. Archive it under `prototype/` (or delete it) as a reference and let Zhiyi rebuild the real core from `structure_map.md`.

---

## The 4-Box Boundary Sheet

Before you write `structure_map.md`, fill out these four boxes using what the prototype showed on real data:

| Box | Question to Answer | Where It Goes in Zhiyi |
|---|---|---|
| **YES** | What can be decided deterministically with high confidence? | Core units in `structure_map.md` |
| **NO** | What is high-risk, irreversible, or impossible for rules to judge safely? | Fail-closed guards (hard block / refuse) |
| **UNDECIDED** | What falls in the gray zone—and **how many items** remain on real data? | Human review queue (`DECISIONS.md` or interactive prompts) |
| **STOP CHECK** | Can a human realistically process the remaining `UNDECIDED` volume? And if you clean the backlog once, does the source just refill it tomorrow? | If **no** → re-scope the product or stop before building |

The **STOP CHECK** is the box most teams skip. Without it, Zhiyi will build a clean, green-tested tool that still fails in real life because the leftover human work is too large.

---

## Two Real Examples

### Example 1: Prototype → Rebuild (`Zhiyilink`)

- **Prototype:** A small, rough Python script (`v0.1`) tested against real repositories to see how Spec ↔ Code drift actually shows up.
- **Boundary found:** Deterministic parsing and diffing could handle the core (`YES`), ambiguous prose stayed outside the tool (`NO`), and the leftover alerts per commit were small enough for a developer to review (`STOP CHECK` passed).
- **Result:** Threw the prototype code away, wrote `structure_map.md`, and rebuilt it with Zhiyi as 7 Rust units.

### Example 2: Prototype → Re-scope and Stop (`Zhiyimail`)

- **Original goal:** Clean a 180,000-email Gmail inbox and keep it clean.
- **What the real-data prototype exposed:**
  - **YES:** Deterministic header mapping (`BIG_MAP.md`), deduplicated sender/subscription lists (`SUBS.md`), and safe reversible labeling via an `fsync` JSONL Write-Ahead Log.
  - **NO:** Permanent delete (`EXPUNGE` / `messages.delete`), touching 2FA codes, bank/invoice threads, `.gov` domains, starred items, or threads the user replied to (`SENT` anchors) → locked behind a zero-LLM Rust hard-protection core.
  - **UNDECIDED:** Even after aggressive deterministic filtering, tens of thousands of gray-zone messages remained.
  - **STOP CHECK (failed for the original goal):** Cleaning historical backlog (180k old emails) is a different problem from stopping future inflow (new promotional mail arriving every day), and Gmail's API / `List-Unsubscribe` cannot reliably stop every sender.
- **Result:** Instead of pouring weeks into a full consumer inbox cleaner that still would not feel good to use, the product was re-scoped to a **local fail-closed email guardrail for AI agents** (2 Rust units + 5 Python units, 26/26 E2E) and stopped there.

---

## Copy-Paste Prompt for Your Maintainer Agent

Paste this into Claude Code, Cursor, or any Maintainer agent before starting `structure_map.md`:

```text
Before we write structure_map.md, run a disposable Step 0 prototype in prototype/.

Rules:
- Do NOT design a full architecture or run Zhiyi KP1-KP4 yet.
- Run the prototype against real data (read-only / dry-run only; never mutate live data).
- Your deliverable is NOT production code. Stop once you can fill out a 4-box Boundary Sheet:
  1. YES: What deterministic rules handle reliably.
  2. NO: What must be hard-blocked or refused (fail-closed).
  3. UNDECIDED: Gray-zone cases and their actual count/percentage on the real data.
  4. STOP CHECK: Whether the remaining UNDECIDED volume is manageable for a human, and whether solving the backlog also solves ongoing inflow.

Show me the Boundary Sheet and wait for my decision before creating structure_map.md.
```
