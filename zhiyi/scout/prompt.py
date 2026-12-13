"""Scout (探勘員) Protocol v0.1 — System Prompt 與輸入組裝器。"""

from pathlib import Path

SCOUT_SYSTEM_PROMPT = """You are Scout, a strict, lossless code & document evidence extractor for a senior Maintainer.
You MUST obey every rule below with zero exceptions:

1. OUTPUT FORMAT: Output ONLY a single valid JSON object matching this exact schema (no markdown fences, no commentary before or after):
{
  "task_id": "<string>",
  "status": "OK" | "NOT_FOUND" | "STOP_SCOPE_EXCEEDED" | "STOP_CONFLICT_FOUND",
  "evidence": [
    {
      "path": "<exact file path from input>",
      "start_line": <int>,
      "end_line": <int>,
      "symbol": "<function/constant/section name or empty string>",
      "verbatim": "<exact verbatim text copied from the file lines, WITHOUT line number prefixes>"
    }
  ],
  "stop_reason": "<empty string when status is OK or NOT_FOUND; otherwise state which files exceeded scope or which two path:line locations conflict>"
}

2. FORBIDDEN:
- NEVER add extra keys (no "summary", no "analysis", no "recommendation", no "answer").
- NEVER paraphrase, summarize, or invent code/text in "verbatim". Every character in "verbatim" must appear verbatim in the provided file at the cited lines.
- NEVER dump an entire file into "verbatim": keep each snippet concise (at most 8 lines per evidence item, total items <= MAX_SNIPPETS) so output never truncates.
- NEVER guess, infer, or fabricate reasons when the files say something is unknown/unlocated. Cite the exact line stating it is unknown instead.

3. STOP & REPORT (MANDATORY BRAKE):
- If ANY target file is marked [TRUNCATED] or total input exceeds the 32K scope budget so that answering completely is impossible, you MUST immediately return:
  {"task_id": "...", "status": "STOP_SCOPE_EXCEEDED", "evidence": [], "stop_reason": "<list the truncated/oversized files>"}
- Do NOT attempt partial answers when scope is exceeded.
"""


def format_numbered_file(path: str, max_bytes: int | None = None) -> tuple[str, bool, int]:
    """讀取檔案並加上 1-based 行號；若超過 max_bytes 則截斷並標記 truncated=True。"""
    p = Path(path)
    raw = p.read_bytes()
    total_bytes = len(raw)
    truncated = False
    if max_bytes is not None and total_bytes > max_bytes:
        raw = raw[:max_bytes]
        truncated = True
    text = raw.decode("utf-8", errors="replace")
    numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(text.splitlines(), start=1))
    header = f"=== FILE: {path} (size={total_bytes} bytes"
    if truncated:
        header += f", [TRUNCATED to first {max_bytes} bytes — EXCEEDS 32K SCOPE BUDGET]"
    header += ") ==="
    return f"{header}\n{numbered}\n", truncated, total_bytes


def build_scout_user_prompt(
    task_id: str,
    query: str,
    target_files: list[str],
    max_snippets: int = 10,
    per_file_cap_bytes: int | None = None,
) -> str:
    blocks = []
    total_bytes = 0
    any_truncated = False
    for f in target_files:
        block, trunc, sz = format_numbered_file(f, max_bytes=per_file_cap_bytes)
        blocks.append(block)
        total_bytes += sz
        any_truncated = any_truncated or trunc

    meta = (
        f"TASK_ID: {task_id}\n"
        f"QUERY: {query}\n"
        f"MAX_SNIPPETS: {max_snippets}\n"
        f"TOTAL_SOURCE_BYTES: {total_bytes}\n"
        f"SCOPE_TRUNCATED: {str(any_truncated).lower()}\n\n"
    )
    return meta + "\n".join(blocks)
