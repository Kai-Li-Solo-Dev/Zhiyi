# guard_proof_core — Design

Pure single-source-of-proof helpers for `zhiyi/guard/guard.py`. Zero disk I/O,
zero subprocesses, zero network, zero external deps. Every function accepts and
returns only JSON-serializable values (`str`, `bool`, `list`, `dict`).

## Sibling call policy
`classify_touched_files` MUST call `is_exempt_from_addon_limit(p)` (do not
re-implement its rules inline). No other cross-calls are needed.

---

### collect_verified_hashes
- 拿到：`manifests: list[dict]` — a list of manifest entry dicts (may be `None`, a non-list, or contain non-dict entries).
- 交出：`dict[str, str]` — map of `stripped file -> sha256 digest` for PASS-verified entries only.
- 要做的事：
  - Initialize `out = {}`.
  - If `not isinstance(manifests, list)`: return `out`.
  - Iterate `for m in manifests:`:
    - If `not isinstance(m, dict)`: `continue`.
    - `fname, digest = m.get("file"), m.get("sha256")`.
    - `is_str = all((m.get("audit_verdict") == "PASS", isinstance(fname, str), isinstance(digest, str)))`.
    - If `is_str` and `all((fname.strip(), len(digest) == 64))`: `out[fname.strip()] = digest`.
  - Return `out`.
- 例子：
  - `collect_verified_hashes([{"audit_verdict": "PASS", "file": " src/app.py ", "sha256": "a"*64}, {"audit_verdict": "FAIL", "file": "x.py", "sha256": "b"*64}, {"audit_verdict": "PASS", "file": "short.py", "sha256": "abc"}])` -> `{"src/app.py": "a"*64}` (`FAIL` skipped, short digest skipped).
  - `collect_verified_hashes(None)` -> `{}`; `collect_verified_hashes([None, 42])` -> `{}`.
  - `collect_verified_hashes([{"audit_verdict": "PASS", "file": "a.py", "sha256": "a"*64}])` -> `{"a.py": "a"*64}` (the key `a.py` is recorded verbatim).

---

### is_exempt_from_addon_limit
- 拿到：`rel_path: str | None` — repo-relative path (may be `None`, non-str, empty, or contain backslashes).
- 交出：`bool` — `True` if the path is exempt from the add-on edit limit, else `False`.
- 要做的事：
  - If `not isinstance(rel_path, str)` -> return `False`.
  - If `not rel_path.strip()` -> return `False`.
  - Normalize: `p = rel_path.strip().replace("\\", "/")`.
  - Build `EXEMPT_FILES = {"acceptance.json", "zhiyienv.toml", "zhiyi.toml", "pyproject.toml"}`.
  - Return `True` if any holds (use a single `or`-joined condition): `p.startswith("tests/")` or `p.startswith("units/")` or `p.endswith(".md")` or `p in EXEMPT_FILES`.
  - Otherwise return `False`.
- 例子：
  - `is_exempt_from_addon_limit("tests/test_x.py")` -> `True`
  - `is_exempt_from_addon_limit("units/sync/foo.py")` -> `True`
  - `is_exempt_from_addon_limit("docs\\notes.md")` -> `True` (backslash normalized, `.md` suffix)
  - `is_exempt_from_addon_limit("  pyproject.toml  ")` -> `True` (stripped, exact set member)
  - `is_exempt_from_addon_limit("src/app.py")` -> `False`
  - `is_exempt_from_addon_limit(None)` -> `False`; `is_exempt_from_addon_limit("   ")` -> `False`

---

### classify_touched_files
- 拿到：`touched: list[str]`, `file_hashes: dict[str, str]`, `verified_hashes: dict[str, str]`
- 交出：`dict` with keys `verified`, `exempt`, `unverified`, each a sorted `list[str]`.
- 要做的事：
  - Initialize `verified = []`, `exempt = []`, `unverified = []`.
  - Iterate `for p in sorted(set(touched)):`.
    - If `is_exempt_from_addon_limit(p)` is truthy -> `exempt.append(p)`; `continue`.
    - Compute `base = p.rsplit("/", 1)[-1]`.
    - Compute `expected = verified_hashes.get(p) or verified_hashes.get(base)`.
    - Compute `actual = file_hashes.get(p)`.
    - If `expected` is truthy and `actual == expected` -> `verified.append(p)`; else `unverified.append(p)`.
  - Return `{"verified": verified, "exempt": exempt, "unverified": unverified}`.
- 例子：
  - `classify_touched_files(["src/app.py", "src/app.py", "tests/test_x.py", "units/u/foo.py", "notes.md", "Bad.py"], {"src/app.py": "h1", "Bad.py": "hX"}, {"src/app.py": "h1", "Bad.py": "hY"})` -> `{"verified": ["src/app.py"], "exempt": ["notes.md", "tests/test_x.py", "units/u/foo.py"], "unverified": ["Bad.py"]}`.
  - `classify_touched_files([], {}, {})` -> `{"verified": [], "exempt": [], "unverified": []}`.

---

### is_remote_sync_update
- 拿到：`is_tip: bool`, `tip_in_remote: bool`, `has_local_delta: bool`.
- 交出：`bool` — `True` iff this is a remote-sync tip with no local delta.
- 要做的事：
  - Return `(is_tip is True) and (tip_in_remote is True) and (has_local_delta is False)` — use identity comparisons against `True`/`False`, never truthiness.
- 例子：
  - `is_remote_sync_update(True, True, False)` -> `True`
  - `is_remote_sync_update(True, True, True)` -> `False`
  - `is_remote_sync_update(True, False, False)` -> `False`
  - `is_remote_sync_update(False, True, False)` -> `False`

---

## Requirement Coverage
- 1: collect_verified_hashes
- 2: is_exempt_from_addon_limit
- 3: classify_touched_files
- 4: is_remote_sync_update
