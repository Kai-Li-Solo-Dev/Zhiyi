### start_interval
- 拿到：`intervals: List[Dict]`, `start_ts: str`, `tags: Optional[List[str]]`, `note: str = ""`
- 交出：`List[Dict]`
- 要做的事：Validate all preconditions in a single check: `if not (isinstance(start_ts, str) and len(start_ts) == 16 and isinstance(note, str) and (tags is None or (isinstance(tags, list) and all(isinstance(t, str) for t in tags)))) or any(iv.get("end") is None for iv in intervals) or (intervals and start_ts < intervals[-1]["end"]): raise ValueError("invalid start")`; parse `datetime.strptime(start_ts, "%Y-%m-%dT%H:%M")`; compute `norm_tags = sorted({t.strip().lower() for t in (tags or []) if t.strip()})`; return `[*intervals, {"start": start_ts, "end": None, "tags": norm_tags, "note": note.strip()}]`.
- 例子：
  - `start_interval([], "2026-12-10T09:00", ["DeepWork", " zhiyi "], "Design gates")` -> `[{"start": "2026-12-10T09:00", "end": None, "tags": ["deepwork", "zhiyi"], "note": "Design gates"}]`
  - `start_interval([{"start": "2026-12-10T09:00", "end": "2026-12-10T10:00", "tags": ["work"]}], "2026-12-10T10:30", None, "")` -> `[{"start": "2026-12-10T09:00", "end": "2026-12-10T10:00", "tags": ["work"]}, {"start": "2026-12-10T10:30", "end": None, "tags": [], "note": ""}]`
  - `start_interval([{"start": "2026-12-10T09:00", "end": None, "tags": ["work"]}], "2026-12-10T10:30", ["work"], "")` -> raises `ValueError`

### stop_interval
- 拿到：`intervals: List[Dict]`, `end_ts: str`
- 交出：`List[Dict]`
- 要做的事：Validate `isinstance(end_ts, str)` and `len(end_ts) == 16` and `datetime.strptime(end_ts, "%Y-%m-%dT%H:%M")`, else raise `ValueError`; check `if not intervals or intervals[-1].get("end") is not None or end_ts <= intervals[-1]["start"]: raise ValueError("cannot stop")`; return `[*intervals[:-1], {**intervals[-1], "end": end_ts}]`.
- 例子：
  - `stop_interval([{"start": "2026-12-10T09:00", "end": None, "tags": ["work"]}], "2026-12-10T10:30")` -> `[{"start": "2026-12-10T09:00", "end": "2026-12-10T10:30", "tags": ["work"]}]`
  - `stop_interval([], "2026-12-10T10:30")` -> raises `ValueError`
  - `stop_interval([{"start": "2026-12-10T09:00", "end": "2026-12-10T10:00", "tags": ["work"]}], "2026-12-10T10:30")` -> raises `ValueError`

### interval_minutes
- 拿到：`interval: Dict`
- 交出：`int`
- 要做的事：Validate `interval["start"]` and `interval["end"]` as strict `YYYY-MM-DDTHH:MM` strings; raise if `end is None` or `end <= start`; return integer duration in minutes `int((end_dt - start_dt).total_seconds() // 60)`.
- 例子：
  - `interval_minutes({"start": "2026-12-10T09:00", "end": "2026-12-10T10:30", "tags": ["work"]})` -> `90`
  - `interval_minutes({"start": "2026-12-10T09:00", "end": None, "tags": ["work"]})` -> raises `ValueError`
  - `interval_minutes({"start": "2026-12-10T09:00", "end": "2026-12-10T08:00", "tags": ["work"]})` -> raises `ValueError`

### summarize_by_tag
- 拿到：`intervals: List[Dict]`
- 交出：`Dict[str, int]`
- 要做的事：Initialize `totals = {}`; for each `iv` in `intervals` where `iv.get("end") is not None`: compute `mins = interval_minutes(iv)` and `tag_list = iv.get("tags") or ["untagged"]`, and for `t` in `tag_list` do `totals[t] = totals.get(t, 0) + mins`; return `dict(sorted(totals.items()))`.
- 例子：
  - `summarize_by_tag([{"start": "2026-12-10T09:00", "end": "2026-12-10T10:30", "tags": ["work"]}, {"start": "2026-12-10T11:00", "end": "2026-12-10T12:00", "tags": ["work"]}])` -> `{"work": 90}`
  - `summarize_by_tag([{"start": "2026-12-10T09:00", "end": "2026-12-10T10:30", "tags": []}])` -> `{"untagged": 90}`
  - `summarize_by_tag([])` -> `{}`

### format_daily_log
- 拿到：`intervals: List[Dict]`, `day: str`
- 交出：`str`
- 要做的事：Check `if not isinstance(day, str) or len(day) != 10: raise ValueError("invalid day")`; then call `datetime.strptime(day, "%Y-%m-%d")` as its own statement (do NOT compare its return value to `day`); iterate over `closed = [iv for iv in intervals if iv.get("end") is not None and iv["start"][:10] == day]`; for each `iv`, compute `mins = interval_minutes(iv)`, `tags = iv.get("tags") or []`, `tag_str = " " + " ".join(f"#{t}" for t in tags) if tags else ""`, `note_str = f" — {iv['note']}" if iv.get("note") else ""`, and append `f"- {iv['start'][11:16]}-{iv['end'][11:16]} ({mins}m){tag_str}{note_str}"`; return `"\n".join(lines)`.
- 例子：
  - `format_daily_log([{"start": "2026-12-10T09:00", "end": "2026-12-10T10:30", "tags": ["work"], "note": "Design"}], "2026-12-10")` -> `"- 09:00-10:30 (90m) #work — Design"`
  - `format_daily_log([{"start": "2026-12-10T09:00", "end": "2026-12-10T10:30", "tags": [], "note": ""}], "2026-12-10")` -> `"- 09:00-10:30 (90m)"`
  - `format_daily_log([], "2026-12-10")` -> `""`
