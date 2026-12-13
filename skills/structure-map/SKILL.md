---
name: structure-map
description: Before building or refactoring any product (web app, CLI, game, engine, service), do three things in order: study a well-built reference product's structure, map your current structure, and place both maps side-by-side to design your target structure. Use when starting a project, feeling stuck, or repeatedly patching the same area.
---

# Two Structure Maps (`structure-map`)

> **English** | [繁體中文](SKILL.zh-TW.md)

Structure makes maintainable software possible. Always put a battle-tested
reference structure next to your own structure — the gaps become obvious the
moment both sit side-by-side.

Do three things in strict order — two research steps, one synthesis step. Do not
invent extra steps.

## 1. Study a Reference Product
- Pick one mature, well-built peer product (prefer one whose source code you can
  actually read; otherwise read its official architecture docs).
- Read the actual files — **never rely on memory**.
- List its layers from top to bottom: what each layer owns, how many modules sit
  inside it, and what exact data crosses each boundary.
- Next to each layer, note **what it buys** (safety, stability, speed,
  maintainability) and **what it costs**.

**Treat the reference as if you do not understand it yet**:
- Anything you "assume" is a guess and does not belong on the map. Every claim
  must cite a file/function you just opened; mark unread boxes explicitly as
  `TODO: unread` (and resolve them before handing off).
- Trace our exact use case all the way down to the inner functions, not just the
  happy-path overview.

## 2. Map Your Current Structure
- Read the actual files in your current repo — no memory, no stale docs.
- Use the exact same layer format so both maps align 1-to-1.
- When modifying an existing product, preserve all existing edge-case tests as
  the regression baseline (append new cases only; never silently delete old ones).

## 3. Side-by-Side Synthesis -> `structure_map.md`
- Place both maps side-by-side in plain language, then write your **Target
  Structure**: borrow only the stability mechanisms your goal actually needs.
- **Seam dry-run before splitting units**: walk one real, discriminating input
  end-to-end through the target structure. Record exact fields, types, and
  formats handed across each seam. If a requirement still permits two different
  product outcomes, stop and list both choices in `acceptance.json`
  (`pending_decision`) for the human owner to decide.
- Write `structure_map.md` using the standard `## ` sections (the 4 numbered sections are parsed by `zhiyi check-prep`; `## 0. Usage` and `## 3a. Deliberately accepted` give the Overall Auditor its fit yardstick):
  - `## 0. Usage` (recommended: who uses it, when/why, with what, scale & bounds, ranked values, out of scope — trace in both directions: every Target rule should serve a Usage point to avoid over-design, and every Usage point should be covered in Target)
  - `## 1. Reference Structure` (non-empty, no `TODO: unread`)
  - `## 2. Current Structure` (non-empty, no `TODO: unread`)
  - `## 3. Target Structure` (non-empty, includes seam dry-run)
  - `## 3a. Deliberately accepted` (optional: cases considered and accepted as-is because they stay visible and do not silently break results within Usage)
  - `## 4. Units` (standard lines: `1. <unit_name> (lang: python | deps: none): responsibility`; DAG only, no cycles or undefined dependencies)
- Update `acceptance.json` alongside `structure_map.md`, then run
  `zhiyi check-prep <unit_dir>`.
