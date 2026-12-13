# guard_proof_core Specification

## Goal
Pure, zero-I/O single-source-of-proof helpers for `zhiyi/guard/guard.py` so Zhiyi-built modules verified by `.build_manifest.json` (with `audit_verdict == "PASS"`), regression tests under `tests/`, and remote branch syncs (`git reset --hard origin/main`) never trigger false-positive `[FLAG]` / `[BLOCK]` errors, while unverified hand-edits to product code are still strictly caught.

## Requirements
1. **Collect verified manifest hashes (`collect_verified_hashes`)**:
   - Signature: `collect_verified_hashes(manifests: list[dict]) -> dict[str, str]`.
   - For each `m` in `manifests`:
     - Skip unless `isinstance(m, dict)` and `m.get("audit_verdict") == "PASS"`.
     - Extract `fname = m.get("file")` and `digest = m.get("sha256")`.
     - If `isinstance(fname, str)` and `fname.strip()` and `isinstance(digest, str)` and `len(digest) == 64`:
       - Record `out[fname.strip()] = digest`.
   - Return `out`.

2. **Check exemption from add-on edit limit (`is_exempt_from_addon_limit`)**:
   - Signature: `is_exempt_from_addon_limit(rel_path: str) -> bool`.
   - If `not isinstance(rel_path, str)` or not `rel_path.strip()`: return `False`.
   - Normalize `p = rel_path.strip().replace("\\", "/")`.
   - Return `True` if any of the following hold:
     - `p.startswith("tests/")` or `p.startswith("units/")`
     - `p.endswith(".md")`
     - `p` is in `{"acceptance.json", "zhiyienv.toml", "zhiyi.toml", "pyproject.toml"}`.
   - Otherwise return `False`.

3. **Classify touched files (`classify_touched_files`)**:
   - Signature: `classify_touched_files(touched: list[str], file_hashes: dict[str, str], verified_hashes: dict[str, str]) -> dict`.
   - Partition unique sorted `touched` paths into three sorted lists: `verified`, `exempt`, `unverified`:
     - For each `p` in `sorted(set(touched))`:
       - First check if `is_exempt_from_addon_limit(p)` is `True` -> append to `exempt`.
       - Else compute `base = p.rsplit("/", 1)[-1]`, `expected = verified_hashes.get(p) or verified_hashes.get(base)`, `actual = file_hashes.get(p)`.
       - If `expected` is truthy and `actual == expected` -> append to `verified`.
       - Else -> append to `unverified`.
   - Return `{"verified": verified, "exempt": exempt, "unverified": unverified}`.

4. **Detect remote sync ref update (`is_remote_sync_update`)**:
   - Signature: `is_remote_sync_update(is_tip: bool, tip_in_remote: bool, has_local_delta: bool) -> bool`.
   - Return `True` iff `is_tip is True` and `tip_in_remote is True` and `has_local_delta is False`; otherwise return `False`.

## Scope & Boundaries
- Pure Python logic only: zero disk I/O, zero subprocesses, zero network, zero external dependencies.
- Every function accepts and returns only JSON-serializable values (`str`, `bool`, `list`, `dict`).
