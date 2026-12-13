# AGENTS.md — semver-check

- **Maintainer Gate 0 (REQUIRED — read `skills/structure-map/SKILL.md`)**: Before running `zhiyi architect`, complete all 3 steps in `structure_map.md`: (1) study a real, well-built peer product's layering and cite its source, (2) document the current structure, (3) align the target structure side-by-side and dry-run one real input down to entry-function granularity (confirming each function fits naturally under `<=25 lines, <=6 branches`). Unedited template placeholders are fail-closed blocked by `zhiyi architect`.
- This repository follows Zhiyi engineering discipline: all `units/<unit>/` modules must go through `check-prep` -> `architect` -> `check-design` -> `audit` -> `build-unit` -> `build`. Never hand-write unit implementation files.
- **FLAG Means Stop**: If `zhiyi audit` returns `FLAG`, STOP immediately. You must either (a) fix `design.md` / `cases_*.json` and re-run `zhiyi audit` until `VERDICT: PASS`, or (b) escalate to the Human Owner for explicit recorded approval. Never self-waive a `FLAG`.
- **Spec-to-Design Check**: After `zhiyi architect`, verify every numbered requirement in `spec.md` (especially loop termination conditions, helper reuse, rounding, and boundary rules) is explicitly written in `design.md` and exercised in `cases_*.json`.
- **Ask on Ambiguity**: If any requirement in `spec.md` is ambiguous (e.g., month-end clamping, rounding, tie-breakers), stop and ask the Human Owner instead of guessing.
- Check environment & progress with `zhiyi doctor` and `zhiyi status .`.
