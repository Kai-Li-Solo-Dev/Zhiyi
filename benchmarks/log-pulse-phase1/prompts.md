# Prompts Given to Groups B and C (verbatim)

Both were fresh Claude agents in empty folders. Both were told not to read any Zhiyi files, the evaluation tests, or each other's work, and not to search the web for "Zhiyi" or "log-pulse".

## Group B — brief only

Input: [`brief.md`](brief.md)

> Here's the product brief for log-pulse (in /home/claude/bench2/brief.md). Please build it exactly to the brief: the three pure core modules (Rust parse_core, Python metrics_core, TypeScript view_core) with the exact public function names and signatures in the brief, unit tests in all three languages, and the thin end-to-end driver. I care about correctness against the brief and about this being easy to maintain later.

## Group C — brief + group A's structure map, no pipeline

Input: [`brief.md`](brief.md) + [`../../examples/log-pulse/structure_map.md`](../../examples/log-pulse/structure_map.md)

> Here's the product brief for log-pulse (brief.md) and the structure map my team prepared (structure_map.md). Please build it exactly to the brief, following the structure map: the three pure core modules (Rust parse_core, Python metrics_core, TypeScript view_core) with the exact public function names and signatures in the brief, unit tests in all three languages, and the thin end-to-end driver. I care about correctness against the brief and about this being easy to maintain later.

Note: the first group B agent was stopped by mistake before writing any code; its folder was emptied and B was re-run with the identical prompt. Only the second run is reported.
