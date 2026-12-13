# Shared type aliases for guard_proof_core (pure, zero-I/O).
from typing import Any

# Manifest entry dicts read from `.build_manifest.json` (list of dicts).
ManifestList = list            # list[dict]
# Map of relative path -> sha256 digest (64 hex chars).
HashMap = dict                 # dict[str, str]
# Result shape of classify_touched_files.
ClassifyResult = dict          # {"verified": list[str], "exempt": list[str], "unverified": list[str]}


def collect_verified_hashes(manifests):
    out = {}
    if not isinstance(manifests, list):
        return out
    for m in manifests:
        if not isinstance(m, dict):
            continue
        fname, digest = m.get("file"), m.get("sha256")
        is_str = all((m.get("audit_verdict") == "PASS", isinstance(fname, str), isinstance(digest, str)))
        if is_str and all((fname.strip(), len(digest) == 64)):
            out[fname.strip()] = digest
    return out


def is_exempt_from_addon_limit(rel_path):
    if not isinstance(rel_path, str):
        return False
    if not rel_path.strip():
        return False
    p = rel_path.strip().replace("\\", "/")
    EXEMPT_FILES = {"acceptance.json", "zhiyienv.toml", "zhiyi.toml", "pyproject.toml"}
    return p.startswith("tests/") or p.startswith("units/") or p.endswith(".md") or p in EXEMPT_FILES


def classify_touched_files(touched, file_hashes, verified_hashes):
    verified = []
    exempt = []
    unverified = []
    for p in sorted(set(touched)):
        if is_exempt_from_addon_limit(p):
            exempt.append(p)
            continue
        base = p.rsplit("/", 1)[-1]
        expected = verified_hashes.get(p) or verified_hashes.get(base)
        actual = file_hashes.get(p)
        if expected and actual == expected:
            verified.append(p)
        else:
            unverified.append(p)
    return {"verified": verified, "exempt": exempt, "unverified": unverified}


def is_remote_sync_update(is_tip, tip_in_remote, has_local_delta):
    return (is_tip is True) and (tip_in_remote is True) and (has_local_delta is False)
