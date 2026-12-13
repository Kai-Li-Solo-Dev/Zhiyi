# Zhiyi and other spec-first tools

> **English** | [繁體中文](comparison.zh-TW.md)

## How Zhiyi differs from Spec Kit, Kiro and Tessl

[GitHub Spec Kit](https://github.github.com/spec-kit/), [Kiro](https://kiro.dev/) and [Tessl](https://tessl.io/) also put a spec before the code, and also treat code as derived from it. Zhiyi shares that starting point. What it adds is separation and enforcement:

- **Gates are code, not prompts.** Each keypoint is a deterministic check that stops the pipeline; the agent cannot talk its way past it.
- **The Builder is blind.** It writes one function at a time and never sees the test cases it is graded on.
- **The Auditor is cold.** A separate model call with no chat history checks the documents for contradictions before any code is written.
- **Nobody downstream patches the gap.** A failure is sent back to the role that caused it instead of being fixed in place.

These are the parts to judge Zhiyi on. If you already use one of the tools above, Zhiyi is the stricter, slower option.
