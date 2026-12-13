"""English text for the MCP tool list (tools/list), used when the language is en (#81).

The zh-TW text stays in server.TOOLS, word for word; `zhiyi help` reads its own English table (main.EN_HELP).
Each entry: the tool's description, and its parameters' descriptions. File and folder names such as
原話.md, 設計.md, 場.jsonl and py工作/ are the names zhiyi writes on disk, so they stay as they are.
"""

MCP_EN = {
    "skill": (
        "List the bundled agent skills (architect, structure-map, zhiyi-gate) and structure-map templates, or print "
        "one in full for the agent to read. Works after a plain `pip install zhiyi`.",
        {"name": "Optional: a skill name (e.g. structure-map) or a template (e.g. template/cli-tool); empty lists all"},
    ),
    "product-status": (
        "Show the Git product's structure-review records and the files not yet committed.",
        {"repo": "Product repo"},
    ),
    "product-review": (
        "Check the product cases, which unit owns the change, and the staged Git changes; on success the staged "
        "version is allowed to commit.",
        {"repo": "Product repo", "unit": "Unit folder whose structure was reviewed"},
    ),
    "check-repo": (
        "Run deterministic zero-LLM repo checks (complexity_ratchet, zhiyienv, zhiyilink) before PR or review; fails closed on any error.",
        {"repo": "Repository path (defaults to current directory)", "json": "Return structured JSON output"},
    ),
    "report": (
        "The fact report of one Builder run (local or cloud model). To see how a run went, call this instead of "
        "opening the json under stages yourself. Returns fixed fields: number of self-questions, which def and "
        "model, the result (all passed or not, how many example cases, rounds, seconds, why it stopped), each "
        "failed case (name, expected, actual), the whole code, simplicity scores, rule and plan checks, what the "
        "system pushed, usage, flags. Facts only, no causes; a field with no source says \"no record\". No "
        "reasoning text.",
        {"run": "Run name: a folder under stages, e.g. fo5q-fl-a-1"},
    ),
    "py": (
        "The report of one judge1.0 py, the one for the Human Owner. Give the py folder (with 原話.md / spec.md and "
        "the 場.jsonl that send.sh records). Three parts: the owner's words and requirements (the whole spec), each "
        "function sent to the local AI (times sent, last result, self-questions, code, simplicity scores), and the "
        "whole program joined. Facts only; \"no record\" where there is none. The full report is written to 報告.txt "
        "in the folder; the reply holds only each function's results and that file's path.",
        {"folder": "The py folder: the one with the spec and 場.jsonl"},
    ),
    "build": (
        "For a finished judge1.0 py: join each function's last fully passing code, in the order first sent, into "
        "one .py file (imports at the top), written to <py folder>/<folder name>.py. A function whose last run did "
        "not pass is left out, with its name and the reason. You give the start line at the bottom (e.g. "
        "\"main(sys.argv)\"); give \"\" for none.",
        {"folder": "The py folder: the one with 場.jsonl and import.txt",
         "start": "Start line: the line at the bottom that starts the program; \"\" for none"},
    ),
    "design": (
        "judge1.0 step 2: call it after the design agent writes the design file. The system prints what it read: "
        "which functions, the spec's scope and each requirement (write down which function is responsible), then "
        "asks four questions. No pass or fail, blocks nothing; change it as you judge and call again.",
        {"folder": "The py folder: the one with the spec and the design file"},
    ),
    "try": (
        "judge1.0 steps 3-4: before sending to the local AI, run a piece of code (yours, or one written wrong on "
        "purpose) against this function's example cases; returns how many passed and what each failed case gave. "
        "Same path as send: import.txt, the functions this py already has and 假的.py are wired in by the system, "
        "so the code file holds only this function. Not sent to the local AI, not recorded in 場.jsonl. Seconds.",
        {"code": "Code file: the code to run (one .py file)",
         "prompt": "Prompt file: this function's prompt",
         "cases": "Cases file: this function's example cases (json)"},
    ),
    "compare": (
        "judge1.0 step 2: before settling a design, write two of the most basic drafts of a core function you are "
        "unsure about (e.g. an if-chain vs a lookup table, one piece vs two) and measure both sides' paths, nesting, "
        "lines and structure side by side. No compiling, no model, does not lock the function list.",
        {"a": "Draft A: the first code draft (.py/.rs/.c)", "b": "Draft B: the second code draft (.py/.rs/.c)"},
    ),
    "send": (
        "judge1.0 step 4: send one function's prompt and example cases to the local AI to write; the system runs "
        "the cases and returns the run's fact report. The prompt and cases files sit in the py folder (next to the "
        "design file and import.txt). If the function list does not match, or another model is using the GPU, it "
        "does not send and says why. Waits for the local AI: tens of seconds to over ten minutes.",
        {"prompt": "Prompt file: this function's prompt", "cases": "Cases file: this function's example cases (json)"},
    ),
    "check-prep": (
        "judge1.0 gate 1: check the structure map's 4 sections and that units have no dependency cycle, the spec's "
        "3 sections and numbered requirements, the declared 外面/ samples, and compare with the product acceptance "
        "file next to the structure map.",
        {"folder": "Unit folder: the one with the spec"},
    ),
    "compare-save": (
        "judge1.0 gate 2, before building: measure the simplicity scores of two drafts of a function; blocks if "
        "both are over the limits, otherwise records the estimate to compare with the real code later.",
        {"folder": "Unit folder", "fn": "Function name: the function whose structure is being compared",
         "a": "Draft A: path to the code for approach A", "b": "Draft B: path to the code for approach B"},
    ),
    "scaffold-prompts": (
        "judge1.0 Architect helper: read the design file and create the standard task / must_do / terms / # job "
        "skeleton, so the Architect only fills in must_do and the cases.",
        {"folder": "Unit folder: the one with the design file"},
    ),
    "check-design": (
        "judge1.0 gate 2: check the standard format, the function-list law, spec requirement coverage, compare "
        "within limits, no line-count padding in prompts, and the Rust/Python/C stub precheck.",
        {"folder": "Unit folder: with the design file, prompt_*.txt and cases_*.json"},
    ),
    "precheck": (
        "judge1.0 stub precheck in three languages: Rust via rustc --emit=metadata, Python via ast and argument "
        "checks, C via gcc -fsyntax-only, to confirm every example case is well formed.",
        {"folder": "Unit folder: with the design file and cases_*.json"},
    ),
    "architect": (
        "judge1.0 Architect entry point: run zhiyi.pipeline.architect_direct to produce the design and example "
        "cases, then check-design; --only fn1,fn2 keeps every other function's text unchanged.",
        {"folder": "Unit folder: with the spec and 模式.txt",
         "options": "Optional: e.g. --only fn1,fn2, or extra notes"},
    ),
    "audit": (
        "Read-only auditor (the auditor model slot): changes no file and writes no code; compares the structure "
        "map, the spec and the design file, writes 審查報告.md and reports PASS or FLAG.",
        {"folder": "Unit folder: the judge1.0 unit to audit",
         "options": "Optional: e.g. --only fn1,fn2 for incremental audit"},
    ),
    "audit-product": (
        "Zero-LLM static audit of a whole product: cross-unit contract drift between cases_*.json and the AST, "
        "core-engine classification flow (dead classes, one-sided boundaries), and E2E test isolation and "
        "lifecycle gaps.",
        {"repo": "Product folder (default: the current directory)"},
    ),
    "cost": (
        "Sum the calls, input/output tokens, time and estimated USD cost of Architect / Auditor / Builder from the "
        "usage.jsonl records.",
        {"folder": "Unit or product folder (default: the current directory)"},
    ),
    "build-unit": (
        "judge1.0 single build track: check-design and the function-list law first, borrow the GPU once for the "
        "whole batch, write each function with up to 2 self-repairs, then check the simplicity scores and the "
        "drift from the compare estimates.",
        {"folder": "Unit folder: with the design file, prompt_*.txt and cases_*.json"},
    ),
    "scout": (
        "Local scout helper (Gemma 4 12B): checks the 32K budget and GPU memory, starts on demand in harness-zone "
        "and frees the GPU when idle, and verifies every line number and quote word for word, saving the cloud "
        "maintainer's context.",
        {"query": "Question: one specific piece of evidence or audit condition to look for",
         "files": "Target files: one or more paths (space or comma separated, globs allowed)"},
    ),
    "compress": (
        "Local state compressor (Gemma 4 12B): extracts the product's symbols and cross-file call hotspots with the "
        "AST and writes a status card of at most 3KB (現況卡.md) so the next conversation can start in the right "
        "place.",
        {"folder": "Product folder: e.g. ~/products/my-app"},
    ),
    "gate": (
        "System-level Overall Auditor / Gatekeeper: mode=log filters a large failing test log; mode=diff checks "
        "uncommitted changes (including untracked files) against red lines, the structure map and [guard] boundaries "
        "(PASS/FAIL/UNSURE); mode=map checks structure_map.md read-only before KP1 for overall fit and major problems "
        "(PASS/BLOCK, optional non-blocking notes, no rewrite proposals).",
        {"mode": "Mode: log, diff or map",
         "target": "Target: a test command for log, a product folder for diff, a product folder or structure_map.md for map"},
    ),
    "status": (
        "Read product repos and unit files and produce the standard 3-level status JSON through harness_status "
        "(with no argument it scans ~/harness and ~/products/*).",
        {"repos": "Optional product paths: empty scans ~/harness and ~/products/*"},
    ),
    "board": (
        "Start the thin HTTP server for the live Harness Board (reads /api/status and design files, read-only).",
        {"options": "Optional: e.g. --lan --port 8765"},
    ),
    "doctor": (
        "Check that the local Zhiyi environment and settings are complete; returns a non-zero exit code if "
        "anything required is missing.",
        {"options": "Optional: e.g. --json, or a product folder"},
    ),
    "init-product": (
        "Initialise a Zhiyi product folder (idempotent) and install the product_guard Git hook; existing files "
        "are not overwritten.",
        {"folder": "Product folder: e.g. ~/products/my-app"},
    ),
    "init-unit": (
        "Initialise a py工作/<unit> folder (idempotent); existing files are not overwritten.",
        {"folder": "Unit folder: e.g. ~/products/my-app/py工作/core_unit"},
    ),
    "models": (
        "Show which model each role (architect, auditor, builder, gate) uses and whether it is ready, or switch "
        "roles to a preset in zhiyi.toml: `use <preset> [--model M] [--url U] [--key-env VAR] [--slot a,b]`.",
        {"options": "Optional: empty to show | use <preset> [--model M] [--url U] [--key-env VAR] [--slot a,b] [--timeout s]"},
    ),
    "lang": (
        "List available languages or switch default CLI & Board language (en / zh-TW) in zhiyi.toml.",
        {"lang": "Language code: empty to list, or en / zh-TW"},
    ),
    "rules": (
        "Inspect, customize (`set <key> <val>`), or factory-reset (`reset`) [guard] discipline layers in zhiyi.toml.",
        {"options": "Optional: [repo] | set <key> <val> [repo] | reset [repo] | --json"},
    ),
}


def english(tool):
    """The tools/list entry of one tool with its English text; a tool missing here keeps its own text."""
    desc, params = MCP_EN.get(tool["name"], (tool["description"], {}))
    schema = dict(tool["inputSchema"])
    props = {}
    for name, prop in schema.get("properties", {}).items():
        props[name] = dict(prop, description=params[name]) if name in params else prop
    if props:
        schema["properties"] = props
    return {"name": tool["name"], "description": desc, "inputSchema": schema}
