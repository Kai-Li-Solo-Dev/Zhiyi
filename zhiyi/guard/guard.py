"""Track accepted product changes by Git commit and staged tree, including direct commits."""
import argparse
import ast
import fnmatch
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tomllib


def _msg(en, zh):
    """User-facing text in the configured language (zhiyi.config.msg); imported lazily because
    this file also runs as a Git hook script."""
    from zhiyi.config import msg
    return msg(en, zh)


def git(*args):
    return subprocess.check_output(["git", *args])


def metadata(key, commit):
    return git("show", "--no-show-signature", "-s", f"--format={key}", commit).decode().strip()


def changes(parent, tree):
    entries = git("diff", "--name-status", "-z", "-M", "-C", "--find-copies-harder",
                  parent, tree).decode(errors="surrogateescape").split("\0")
    rows = []
    fields = iter(entries[:-1])
    for status in fields:
        source = next(fields)
        dest = next(fields) if status[0] in "RC" else source
        rows.append((status[0], source, dest))
    return rows


def empty_tree():
    return subprocess.check_output(
        ["git", "hash-object", "-w", "-t", "tree", "--stdin"], input=b"").decode().strip()


def config_values(key):
    result = subprocess.run(["git", "config", "--get-all", key], capture_output=True, text=True)
    if result.returncode not in (0, 1):
        raise ValueError(result.stderr)
    return result.stdout.splitlines()


def acceptance_key(parent, tree):
    return parent + ":" + tree


DEFAULT_IGNORES = (
    "摘要_*.md",
    "舊摘要/*",
    "步驟.txt",
    "README.md",
    "README.*.md",
    "AGENTS.md",
    ".github/workflows/*",
    "action.yml",
    "action.yaml",
    "zhiyilink.toml",
    ".zhiyilink.json",
    "zhiyienv.toml",
    ".zhiyienv/*",
)
DEFAULT_GUARDED_LIMIT = 3


def _repo_root() -> Path | None:
    res = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if res.returncode == 0 and res.stdout.strip():
        return Path(res.stdout.strip())
    return None


def load_guard_toml(repo: Path | None = None) -> dict:
    """讀取專案根目錄 zhiyi.toml 的 [guard] 區塊；無檔案回傳 {}，語法損毀 Fail-Closed。"""
    root = Path(repo) if repo is not None else _repo_root()
    if root is None:
        return {}
    cfg_path = root / "zhiyi.toml"
    if not cfg_path.is_file():
        return {}
    try:
        raw = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(_msg(f"[GUARD] Cannot parse {cfg_path}: {exc}",
                              f"[GUARD] 無法解析 {cfg_path}：{exc}")) from exc
    section = raw.get("guard")
    if section is None:
        return {}
    if not isinstance(section, dict):
        raise ValueError(_msg(f"[GUARD] [guard] in {cfg_path} must be a table",
                              f"[GUARD] {cfg_path} 的 [guard] 必須是 table"))
    return section


def _str_list(val) -> list[str]:
    if not isinstance(val, list):
        return []
    return [str(x).strip() for x in val if str(x).strip()]


def _dedup(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


def core_patterns(repo: Path | None = None) -> list[str]:
    sec = load_guard_toml(repo)
    return _dedup(config_values("productGuard.core") + _str_list(sec.get("strict")))


def shell_patterns_all(repo: Path | None = None) -> list[str]:
    sec = load_guard_toml(repo)
    return _dedup(config_values("productGuard.shell") + _str_list(sec.get("shell")))


def guarded_limit(repo: Path | None = None) -> int:
    sec = load_guard_toml(repo)
    raw = sec.get("guarded_limit")
    if raw is None:
        return DEFAULT_GUARDED_LIMIT
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
        raise ValueError(_msg(f"[GUARD] zhiyi.toml [guard].guarded_limit must be an integer >= 1: {raw!r}",
                              f"[GUARD] zhiyi.toml [guard].guarded_limit 必須是 >= 1 的整數：{raw!r}"))
    return raw


def is_ignored(path, ignores):
    if path == "zhiyi.toml":
        return False
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in ignores)


def ignore_patterns(repo: Path | None = None):
    sec = load_guard_toml(repo)
    return _dedup(list(DEFAULT_IGNORES) + config_values("productGuard.ignore") + _str_list(sec.get("sandbox")))


def load_state(raw):
    """回傳 (paths, flags)：有在 flags 裡 = 未驗證（值為修改次數），不在 = 正常（已驗完）。"""
    data = json.loads(raw)
    old_paths = data[0] if len(data) > 0 else {}
    old_flags = data[1] if len(data) > 1 else {}
    if len(data) > 2 and isinstance(data[2], dict):
        old_verified = data[2]
        old_flags = {g: n for g, n in old_flags.items() if not old_verified.get(g, False)}
    return old_paths, old_flags


def _read_tree_manifests(tree):
    res = subprocess.run(["git", "ls-tree", "-r", "--name-only", tree, "units"], capture_output=True)
    if res.returncode != 0:
        return []
    manifests = []
    for raw_line in res.stdout.decode("utf-8", errors="replace").splitlines():
        p = raw_line.strip()
        if not p.endswith("/.build_manifest.json"):
            continue
        blob = subprocess.run(["git", "show", f"{tree}:{p}"], capture_output=True)
        if blob.returncode == 0:
            try:
                manifests.append(json.loads(blob.stdout.decode("utf-8")))
            except Exception:
                pass
    return manifests


def _tree_file_hashes(tree, paths_list):
    hashes = {}
    for p in paths_list:
        blob = subprocess.run(["git", "show", f"{tree}:{p}"], capture_output=True)
        if blob.returncode == 0:
            hashes[p] = hashlib.sha256(blob.stdout).hexdigest()
    return hashes


def _classify_for_guard(tree, touched, paths, protected, verified, flags, group_ids):
    from zhiyi.guard import guard_proof_core
    verified_hashes = guard_proof_core.collect_verified_hashes(_read_tree_manifests(tree))
    file_hashes = _tree_file_hashes(tree, [p for p in touched if not guard_proof_core.is_exempt_from_addon_limit(p)])
    classified = guard_proof_core.classify_touched_files(touched, file_hashes, verified_hashes)
    verified_set = set(classified["verified"])
    unverified_set = set(classified["unverified"])
    verified_gids = set().union(*(paths.get(p, set()) for p in verified_set))
    unverified_gids = set().union(*(paths.get(p, set()) for p in unverified_set))
    for gid in verified_gids - unverified_gids:
        flags.pop(gid, None)
    unverified_protected = [p for p in protected if p in unverified_set] if not verified else []
    target_gids = group_ids if verified else (group_ids & unverified_gids)
    return target_gids, unverified_protected


def evaluate(db, parents, tree, core, identity, ignores=DEFAULT_IGNORES, limit=DEFAULT_GUARDED_LIMIT, enforce_limit=True):
    parent = parents[0] if parents else empty_tree()
    paths, flags = {}, {}
    for ancestor in parents:
        stored = db.execute("SELECT state FROM commits WHERE id=?", (ancestor,)).fetchone()
        if not stored:
            raise ValueError(_msg("No guard record for a parent commit; check the product history first",
                                  "缺少上游提交紀錄，請先檢查產品歷史"))
        old_paths, old_flags = load_state(stored[0])
        for path, groups in old_paths.items():
            paths.setdefault(path, set()).update(groups)
        for group, n in old_flags.items():
            flags[group] = max(n, flags.get(group, 0))
    delta = [row for row in changes(parent, tree)
             if not (is_ignored(row[1], ignores) and is_ignored(row[2], ignores))]
    touched = sorted({name for _, src, dst in delta for name in (src, dst)
                      if not is_ignored(name, ignores)})
    from zhiyi.guard import scope as guard_scope
    guard_scope.enforce_commit_scope(touched)
    key = acceptance_key(parent, tree)
    verified = db.execute("SELECT reason FROM reviews WHERE id=?", (key,)).fetchone()
    protected = [p for p in touched if any(fnmatch.fnmatchcase(p, g) for g in core)]
    # Only product changes count. Keep specifications, test fixtures and configuration
    # accountable too; excluding file extensions would let a new feature disappear.
    group_ids = set().union(*(paths.get(p, set()) for p in touched))
    # A split into new files in the same change inherits the existing lineage.
    # For a later addition in a separate file, name the existing add-on explicitly.
    anchors = metadata("%(trailers:key=Product-Addon,valueonly)", identity).splitlines()
    for anchor in anchors:
        if anchor not in paths:
            raise ValueError(_msg(f"Product-Addon names a path the guard has not recorded: {anchor}",
                                  f"Product-Addon 找不到已登記的路徑：{anchor}"))
        group_ids.update(paths[anchor])
    inherited = set(group_ids)
    newly_created = set()
    for _, src, dst in delta:
        if is_ignored(dst, ignores):
            continue
        if dst not in paths:
            if inherited:
                paths[dst] = set(inherited)
            else:
                gid = identity[:12] + ":" + src
                paths[dst] = {gid}
                newly_created.add(gid)
        group_ids.update(paths[dst])
    target_gids, unverified_protected = _classify_for_guard(tree, touched, paths, protected, verified, flags, group_ids)
    if unverified_protected:
        raise ValueError(_msg("Core changes need a structure review first: " + ", ".join(unverified_protected),
                              "核心變更需先做結構驗證：" + "、".join(unverified_protected)))
    messages = []
    for gid in sorted(target_gids):
        if verified:
            flags.pop(gid, None)
            continue
        was_flagged = gid in flags
        if was_flagged:
            n = flags[gid] + 1
        elif gid in newly_created:
            n = 0
        else:
            n = 1
        if enforce_limit and n > limit:
            block_msg = _msg(
                f"[BLOCK] this is now over adding up layers: {gid} has had more than {limit} unverified edits. "
                f"Stop, discuss a redesign with the Human Owner, and rewrite it through the standard flow "
                f"(files: {', '.join(touched)})",
                f"[BLOCK] this is now over adding up layers：{gid} 未驗證修改已超過 {limit} 次，"
                f"請停下來與 Human Owner 討論重設計並依標準流程重寫（檔案：{'、'.join(touched)}）",
            )
            guard_scope.notify_user("Zhiyi [BLOCK] — Add-on Circuit Breaker", block_msg)
            raise ValueError(block_msg)
        flags[gid] = n
        if not was_flagged:
            messages.append(_msg(f"[FLAG] {gid} has no structure review (not verified)",
                                 f"[FLAG] {gid} 未經結構驗證（not verified）"))
    # Historical names stay in paths so delete/recreate cannot reset a counter.
    if verified:
        messages.append(_msg("Structure review passed: ", "結構已驗證：") + verified[0])
    state = [{k: sorted(v) for k, v in paths.items()}, flags]
    return state, messages, touched


def connect():
    common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip())
    db = sqlite3.connect(common / "product-guard.sqlite", timeout=20)
    db.executescript("CREATE TABLE IF NOT EXISTS commits(id TEXT PRIMARY KEY,state TEXT,summary TEXT);"
                     "CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,reason TEXT);")
    return db


def _effective_parents(commit, tip, old, parents):
    from zhiyi.guard import guard_proof_core
    tip_in_remote = _is_ancestor_of_remote_default(tip)
    if guard_proof_core.is_remote_sync_update(commit == tip, tip_in_remote, False):
        return parents
    if commit == tip and old and old not in parents and subprocess.run(
            ["git", "merge-base", "--is-ancestor", old, tip]).returncode == 1:
        return [old]
    return parents


def guard(updates):
    core = core_patterns()
    ignores = ignore_patterns()
    limit = guarded_limit()
    with connect() as db:
        for old, tip in updates:
            # Walk only previously unseen commits (also handles multi-commit ref updates).
            pending = [(tip, False)]
            while pending:
                commit, ready = pending.pop()
                if db.execute("SELECT 1 FROM commits WHERE id=?", (commit,)).fetchone():
                    continue
                parents = _effective_parents(commit, tip, old, metadata("%P", commit).split())
                if not ready:
                    pending.append((commit, True))
                    pending.extend((parent, False) for parent in parents)
                    continue
                tree = metadata("%T", commit)
                is_remote_ancestor = (
                    commit != tip
                    and _is_ancestor_of_remote_default(commit)
                )
                state, lines, touched = evaluate(db, parents, tree, core, commit, ignores, limit=limit, enforce_limit=not is_remote_ancestor)
                summary = {"變更": touched, "判定": lines, "作者": metadata("%an <%ae>", commit)}
                db.execute("INSERT OR IGNORE INTO commits VALUES (?,?,?)",
                           (commit, json.dumps(state), json.dumps(summary)))
                for line in lines:
                    print(line, file=sys.stderr)


def head():
    result = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], capture_output=True)
    return result.stdout.decode().strip()


TEST_SCRIPT_PREFIXES = ("test_", "eval_", "simulate_", "setup_")


def _file_sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


DEFAULT_SHELL_MAX_LINES = 500
DEFAULT_SHELL_MAX_STRING_LINES = 120
DEFAULT_SHELL_MAX_FN_LINES = 120


def _config_int(key, default):
    vals = config_values(key)
    if not vals:
        return default
    try:
        return int(vals[-1])
    except ValueError:
        return default


def _config_bool(key, default=False):
    vals = config_values(key)
    if not vals:
        return default
    return vals[-1].strip().lower() in ("1", "true", "yes", "on")


CORE_PHONE_RE = re.compile(r"(?<!\d)(?:09\d{2}-?\d{3}-?\d{3}|0[2-8]-\d{7,8})(?!\d)")
CORE_INDUSTRY_PROMPT_RE = re.compile(r"(?:這是一家賣|我們賣的是|本店販售|這家店賣)[^\n\"'。；，]{1,20}")


def verify_core_purity(repo, paths):
    """Layer 1 Core 純度檢查：禁硬寫電話、行業背景提示與 productGuard.coreForbid 指定的店家／行業詞。"""
    core_patterns_list = core_patterns(repo)
    if not core_patterns_list:
        return
    forbid_tokens = [t.strip() for t in config_values("productGuard.coreForbid") if t.strip()]
    for rel in paths:
        if not any(fnmatch.fnmatchcase(rel, pat) for pat in core_patterns_list):
            continue
        staged_file = repo / rel
        if not staged_file.is_file():
            continue
        try:
            src = staged_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        m_phone = CORE_PHONE_RE.search(src)
        if m_phone:
            raise ValueError(
                _msg(f"[BLOCK] Layer 1 Core purity violation: {rel} hard-codes a contact phone number "
                     f"\"{m_phone.group(0)}\"; the Core must not hard-code shop data",
                     f"[BLOCK] Layer 1 Core 純度違規：{rel} 含硬寫聯絡電話「{m_phone.group(0)}」，核心不得硬寫店家資料")
            )
        m_ind = CORE_INDUSTRY_PROMPT_RE.search(src)
        if m_ind:
            raise ValueError(
                _msg(f"[BLOCK] Layer 1 Core purity violation: {rel} hard-codes an industry prompt "
                     f"\"{m_ind.group(0)}\"; move it to the client config file and inject it from the outer layer",
                     f"[BLOCK] Layer 1 Core 純度違規：{rel} 含硬寫行業背景提示「{m_ind.group(0)}」，"
                     "請抽回客戶端設定檔由外層注入")
            )
        for tok in forbid_tokens:
            if tok in src:
                raise ValueError(
                    _msg(f"[BLOCK] Layer 1 Core purity violation: {rel} hard-codes the forbidden shop/industry word "
                         f"\"{tok}\"; move it to the client config file and inject it from the outer layer",
                         f"[BLOCK] Layer 1 Core 純度違規：{rel} 含禁止的店家／行業硬寫詞「{tok}」，"
                         "請抽回客戶端設定檔由外層注入")
                )


def _field(obj, zh, en):
    """A field of the acceptance report under its Chinese or its English name (the Chinese name wins if both)."""
    if not isinstance(obj, dict):
        return None
    return obj[zh] if zh in obj else obj.get(en)


def verify_acceptance_gates(repo, map_path, report):
    """產品實跑驗收門檻：互動產品必附「盲測」防鬼打牆，含本機模型 Core 必附「真模型實跑」（禁只用 Mock）。"""
    map_text = map_path.read_text(encoding="utf-8") if map_path.is_file() else ""
    has_model_core = (
        _config_bool("productGuard.requireRealModel", False)
        or any(tok in map_text for tok in ("dory_runner", "llama-server", ".gguf", "本機模型", "Dory"))
    )
    is_interactive = (
        _config_bool("productGuard.requireBlindTest", False)
        or any(tok in map_text for tok in ("對話狀態", "按鈕導引", "機器人", "LINE", "chatbot"))
    )

    if has_model_core or "真模型實跑" in report or "real_model_run" in report:
        rm = _field(report, "真模型實跑", "real_model_run")
        model = _field(rm, "模型", "model")
        if (not isinstance(rm, dict)
                or not isinstance(model, str) or not model.strip()
                or _field(rm, "非模擬", "not_mocked") is not True
                or not _field(rm, "結果", "result")):
            raise ValueError(_msg(
                "[BLOCK] Missing real-model acceptance run: this product has a local-model Core, so acceptance.json "
                "must contain \"real_model_run\": {\"model\": \"...\", \"not_mocked\": true, \"result\": \"...\"} "
                "(Chinese keys also work: 真模型實跑 / 模型 / 非模擬 / 結果); a Mock-only run does not pass",
                "[BLOCK] 缺少真模型實跑驗收：本產品含本機模型 Core，須在 產品驗收.json 填入 "
                "\"真模型實跑\": {\"模型\": \"...\", \"非模擬\": true, \"結果\": \"...\"}，不得只靠 Mock 放行",
            ))

    if is_interactive or "盲測" in report or "blind_test" in report:
        bt = _field(report, "盲測", "blind_test")
        cnt = _field(bt, "案例數", "cases")
        scenes = _field(bt, "場景", "scenes")
        fallback = _field(bt, "退路驗證", "fallback_check")
        if (not isinstance(bt, dict)
                or not isinstance(cnt, int) or isinstance(cnt, bool) or cnt < 1
                or not isinstance(scenes, list) or not scenes
                or not all(isinstance(s, str) and s.strip() for s in scenes)
                or not isinstance(fallback, str) or not fallback.strip()):
            raise ValueError(_msg(
                "[BLOCK] Missing blind test by someone who does not know the system: an interactive product's "
                "acceptance.json must contain "
                "\"blind_test\": {\"cases\": >=1, \"scenes\": [\"...\"], \"fallback_check\": \"...\"} "
                "(Chinese keys also work: 盲測 / 案例數 / 場景 / 退路驗證), showing that random or "
                "off-format input does not leave the user stuck in a loop",
                "[BLOCK] 缺少不懂系統盲測驗收：互動型產品須在 產品驗收.json 填入 "
                "\"盲測\": {\"案例數\": >=1, \"場景\": [\"...\"], \"退路驗證\": \"...\"}，驗證亂打或不照格式時不會鬼打牆",
            ))


def verify_thin_shells(repo, declared_units, paths):
    """薄 I/O 外殼邊界檢查：禁直接鎖檔、禁內嵌超長靜態模板、禁超行數或巨型函式。"""
    max_lines = _config_int("productGuard.shellMaxLines", DEFAULT_SHELL_MAX_LINES)
    max_str_lines = _config_int("productGuard.shellMaxStringLines", DEFAULT_SHELL_MAX_STRING_LINES)
    max_fn_lines = _config_int("productGuard.shellMaxFnLines", DEFAULT_SHELL_MAX_FN_LINES)

    for rel in paths:
        if not rel.endswith(".py"):
            continue
        p = Path(rel)
        if p.name == "__init__.py" or p.name.startswith(TEST_SCRIPT_PREFIXES) or p.stem in declared_units:
            continue
        staged_file = repo / p
        if not staged_file.is_file():
            continue
        src = staged_file.read_text(encoding="utf-8")
        lines = src.splitlines()
        if len(lines) > max_lines:
            raise ValueError(_msg(
                f"[BLOCK] Thin shell too long: {rel} has {len(lines)} lines (limit {max_lines}); "
                f"move the static front end out, or extract the business logic into a judge1.0 unit",
                f"[BLOCK] 薄外殼超線：{rel} 共 {len(lines)} 行（上限 {max_lines} 行）；"
                f"請將靜態前端拆出或把業務邏輯抽成 judge1.0 單元",
            ))
        try:
            tree = ast.parse(src, filename=rel)
        except SyntaxError as exc:
            raise ValueError(_msg(f"[BLOCK] Thin shell has a syntax error: {rel} ({exc})",
                                  f"[BLOCK] 薄外殼語法錯誤：{rel}（{exc}）")) from exc
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(a.name == "fcntl" for a in node.names):
                raise ValueError(_msg(
                    f"[BLOCK] Thin shells must not lock files directly: {rel} imports fcntl; "
                    f"put file locking in a judge1.0 storage unit",
                    f"[BLOCK] 薄外殼禁直接鎖檔：{rel} 匯入了 fcntl，檔案鎖請抽成 judge1.0 儲存單元"))
            if isinstance(node, ast.ImportFrom) and node.module == "fcntl":
                raise ValueError(_msg(
                    f"[BLOCK] Thin shells must not lock files directly: {rel} imports fcntl; "
                    f"put file locking in a judge1.0 storage unit",
                    f"[BLOCK] 薄外殼禁直接鎖檔：{rel} 匯入了 fcntl，檔案鎖請抽成 judge1.0 儲存單元"))
            if isinstance(node, ast.Attribute) and node.attr == "flock":
                raise ValueError(_msg(
                    f"[BLOCK] Thin shells must not lock files directly: {rel} calls flock; "
                    f"put file locking in a judge1.0 storage unit",
                    f"[BLOCK] 薄外殼禁直接鎖檔：{rel} 呼叫了 flock，檔案鎖請抽成 judge1.0 儲存單元"))
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                str_lines = len(node.value.splitlines())
                if str_lines > max_str_lines:
                    raise ValueError(_msg(
                        f"[BLOCK] Thin shells must not embed long strings: {rel} has a {str_lines}-line string "
                        f"constant (limit {max_str_lines}); move the front-end HTML/CSS/JS into separate static files",
                        f"[BLOCK] 薄外殼禁內嵌長字串：{rel} 含 {str_lines} 行字串常數（上限 {max_str_lines} 行）；"
                        f"請將前端 HTML/CSS/JS 拆成獨立靜態檔",
                    ))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_lines = (node.end_lineno or node.lineno) - node.lineno + 1
                if fn_lines > max_fn_lines:
                    raise ValueError(_msg(
                        f"[BLOCK] Thin shell function too long: {rel}::{node.name} has {fn_lines} lines "
                        f"(limit {max_fn_lines}); extract the business logic into a judge1.0 unit",
                        f"[BLOCK] 薄外殼函式過長：{rel}::{node.name} 共 {fn_lines} 行（上限 {max_fn_lines} 行）；"
                        f"請把業務邏輯抽成 judge1.0 單元",
                    ))


def _run_ready_check(ready_check, stem, unit_dir):
    """Fail closed: a declared unit is never reviewed without its build-readiness check (injected by the CLI layer)."""
    if ready_check is None:
        raise ValueError(_msg(
            f"[BLOCK] Cannot review declared unit \"{stem}\" without ready_check; "
            "run via `zhiyi product-review` or `python -P zhiyi/cli/review_entry.py`",
            f"[BLOCK] 審查結構圖單元「{stem}」必須執行可組裝檢查（ready_check）；"
            "請透過 `zhiyi product-review` 或 `python -P zhiyi/cli/review_entry.py` 執行",
        ))
    ready_check(unit_dir)


def verify_harness_provenance(kp, repo, folder, map_path, diff_rows, paths, ready_check=None):
    """防夾帶手寫碼：確保暫存區內所有結構圖單元皆由 harness build 產出，且不夾帶未登記的新增正式模組。"""
    smap = kp.parse_structure_map(map_path.read_text(encoding="utf-8"))
    declared_units = {u["name"]: u for u in smap.get("units", [])}
    work_root = folder.parent
    shell_patterns = shell_patterns_all(repo)
    added_paths = {dst for status, _, dst in diff_rows if status == "A"}

    for rel in paths:
        if not rel.endswith(".py"):
            continue
        p = Path(rel)
        if p.name == "__init__.py" or p.name.startswith(TEST_SCRIPT_PREFIXES):
            continue
        staged_file = repo / p
        if not staged_file.is_file():
            continue
        stem = p.stem
        if stem in declared_units:
            unit_dir = folder if folder.name == stem else (work_root / stem)
            built_file = unit_dir / f"{stem}.py"
            runs_file = unit_dir / "場.jsonl"
            if not (unit_dir.is_dir() and built_file.is_file() and runs_file.is_file()):
                raise ValueError(_msg(
                    f"[BLOCK] Hand-written code smuggled in: unit \"{stem}\" ({rel}) is listed in {map_path.name}, "
                    f"but its judge1.0 build and harness build were not done in {unit_dir} "
                    f"(missing {stem}.py or 場.jsonl); hand-written units are not allowed",
                    f"[BLOCK] 防夾帶手寫碼：單元「{stem}」（{rel}）已列在 結構圖.md，"
                    f"但未在 {unit_dir} 完成 judge1.0 建置與 harness build（缺少 {stem}.py 或 場.jsonl），禁止手寫夾帶",
                ))
            staged_hash = _file_sha256(staged_file)
            if staged_hash != _file_sha256(built_file):
                raise ValueError(_msg(
                    f"[BLOCK] Hand-written code smuggled in: staged file {rel} differs from the harness build output "
                    f"({built_file}); do not edit unit code by hand around the harness",
                    f"[BLOCK] 防夾帶手寫碼：暫存檔案 {rel} 的內容與 harness build 產物（{built_file}）不一致，禁止繞過 harness 手改單元程式",
                ))
            manifest_path = unit_dir / ".build_manifest.json"
            if manifest_path.is_file():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if manifest.get("sha256") != staged_hash:
                    raise ValueError(_msg(
                        f"[BLOCK] Hand-written code smuggled in: {rel} does not match the harness build hash recorded "
                        f"in {manifest_path}; run the harness build again",
                        f"[BLOCK] 防夾帶手寫碼：{rel} 與 {manifest_path} 紀錄的 harness build 雜湊不符，請重新跑 harness build",
                    ))
            _run_ready_check(ready_check, stem, unit_dir)
        elif rel in added_paths and not is_ignored(rel, shell_patterns):
            raise ValueError(_msg(
                f"[BLOCK] Hand-written code smuggled in: new module {rel} is not in the unit list of {map_path.name} "
                f"and was not built with judge1.0; add it to the structure map and run it through the harness, "
                f"or, if it is a thin I/O shell, register it with git config --local --add productGuard.shell {rel}",
                f"[BLOCK] 防夾帶手寫碼：新增的正式模組 {rel} 未列在 結構圖.md 的單元清單，也未經 judge1.0 建置；"
                f"請先納入結構圖走完 harness，或若屬薄 I/O 外殼請以 git config --local --add productGuard.shell {rel} 登記",
            ))
    verify_thin_shells(repo, declared_units, paths)


def _load_acceptance_report(map_path):
    en_report = map_path.with_name("acceptance.json")
    zh_report = map_path.with_name("產品驗收.json")
    if en_report.is_file():
        report_path = en_report
        path_note = "both exist; reading acceptance.json" if zh_report.is_file() else ""
    elif zh_report.is_file():
        report_path = zh_report
        path_note = "fallback; acceptance.json not found"
    else:
        raise ValueError(f"Where : {en_report} (or {zh_report})\nWhy   : acceptance report not found")
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Where : {report_path}\nWhy   : invalid JSON ({exc})") from exc
    return report_path, path_note, report


def review(unit, ready_check=None):
    from zhiyi import prep_checks as kp
    from zhiyi.guard import review_diag_core
    folder = Path(unit).resolve()
    print(kp.check_prep(folder))
    map_path = kp.find_structure_map(folder)
    report_path, path_note, report = _load_acceptance_report(map_path)
    expected_review = _field(report, "結構驗證", "structure_review") or {}
    tree = git("write-tree").decode().strip()
    parent = head() or empty_tree()
    ignores = ignore_patterns()
    diff_rows = changes(parent, tree)
    paths = sorted({name for _, src, dst in diff_rows for name in (src, dst)
                    if not is_ignored(name, ignores)})
    repo = Path(git("rev-parse", "--show-toplevel").decode().strip())
    if report_path.is_relative_to(repo):
        report_name = report_path.relative_to(repo).as_posix()
        paths = [path for path in paths if path != report_name]
    if subprocess.run(["git", "diff", "--quiet", "--", *paths]).returncode:
        raise ValueError(_msg("The working copy of the files under review differs from the staged version; review the same content",
                              "待驗檔案的工作副本與暫存版本不同，請驗同一份內容"))
    reason = _field(expected_review, "歸屬理由", "reason")
    diag = review_diag_core.diagnose_review(str(report_path), path_note, report, paths, folder.name)
    if not diag["ok"]:
        raise ValueError(diag["message"])
    verify_harness_provenance(kp, repo, folder, map_path, diff_rows, paths, ready_check=ready_check)
    verify_core_purity(repo, paths)
    verify_acceptance_gates(repo, map_path, report)
    from zhiyi.guard import repo_checks
    repo_checks.verify_repo_checks(repo)
    kai_note = _field(expected_review, "kai討論決議", "owner_decision")
    limit = guarded_limit(repo)
    with connect() as db:
        over_limit = []
        if parent and parent != empty_tree():
            row = db.execute("SELECT state FROM commits WHERE id=?", (parent,)).fetchone()
            if row:
                old_paths, old_flags = load_state(row[0])
                touched_gids = set().union(*(old_paths.get(p, []) for p in paths))
                over_limit = [g for g in sorted(touched_gids) if old_flags.get(g, -1) >= limit]
        if over_limit and (not isinstance(kai_note, str) or not kai_note.strip()):
            raise ValueError(_msg(
                "[BLOCK] this is now over adding up layers: "
                f"{', '.join(over_limit)} reached the limit of {limit} edits. Discuss a redesign with the Human Owner "
                f"and fill in \"owner_decision\" under structure_review (or kai討論決議 under 結構驗證) before this can pass",
                "[BLOCK] this is now over adding up layers："
                f"{'、'.join(over_limit)} 已達 {limit} 次上限，須先與 Human Owner 討論重設計並在 結構驗證 填入「kai討論決議」才能放行",
            ))
        payload = {"歸屬理由": reason, "案例": report.get("案例") or report.get("case", ""), "單元": folder.name}
        if isinstance(kai_note, str) and kai_note.strip():
            payload["kai討論決議"] = kai_note.strip()
        db.execute("INSERT OR REPLACE INTO reviews VALUES (?,?)", (acceptance_key(parent, tree), json.dumps(payload, ensure_ascii=False)))
    print(_msg("Structure review recorded for the staged content: ", "已登記本次暫存內容的結構驗證：") + reason)


def summarize_flags(raw_state, limit=None):
    if limit is None:
        limit = guarded_limit()
    paths, flags = load_state(raw_state)
    by_group = {}
    for path, groups in paths.items():
        for gid in groups:
            by_group.setdefault(gid, []).append(path)
    flagged = []
    for gid in sorted(flags):
        n = flags[gid]
        flagged.append({
            "外掛": gid,
            "修改次數": f"{n}/{limit}",
            "狀態": (_msg(f"at the limit ({limit}/{limit}); the next edit will be blocked, discuss a redesign with the Human Owner",
                          f"達上限（{limit}/{limit}，下次修改將觸發阻擋，須找 Human Owner 討論重設計）")
                     if n >= limit else _msg("no structure review", "未經結構驗證")),
            "檔案": sorted(by_group.get(gid, [])),
        })
    return flagged


def _is_ancestor_of_remote_default(commit):
    for ref in ("origin/HEAD", "origin/main", "origin/master"):
        if subprocess.run(["git", "merge-base", "--is-ancestor", commit, ref], check=False, capture_output=True).returncode == 0:
            return True
    return False


def _is_remote_synced_new_branch(old, new, ref):
    if not ((ref.startswith("refs/heads/") or ref == "HEAD") and (not old.strip("0") or old == new)):
        return False
    return _is_ancestor_of_remote_default(new)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["hook", "baseline", "review", "status"])
    parser.add_argument("argument", nargs="?")
    parser.add_argument("--staged", action="store_true")
    args = parser.parse_args()
    if args.action == "hook":
        if args.argument == "prepared":
            tips = set()
            for row in sys.stdin:
                old, new, ref = row.rstrip().split(" ", 2)
                if (ref.startswith("refs/heads/") or ref == "HEAD") and new.strip("0") and not new.startswith("ref:") and not _is_remote_synced_new_branch(old, new, ref):
                    tips.add((old if old.strip("0") and not old.startswith("ref:") else "", new))
            if tips:
                guard(sorted(tips, reverse=True))
    elif args.action == "baseline":
        with connect() as db:
            if db.execute("SELECT count(*) FROM commits").fetchone()[0]:
                raise ValueError(_msg("The guard already has records; the baseline cannot be reset",
                                      "已有追蹤紀錄，不能重設基線"))
            for commit in git("rev-list", "--branches").decode().splitlines():
                db.execute("INSERT INTO commits VALUES (?,?,?)", (commit, '[{},{}]', '{"判定":["啟用前歷史"]}'))
    elif args.action == "review":
        if not args.argument:
            raise ValueError(_msg("Name the unit folder that went through the structure flow",
                                  "請指定已走結構流程的單元資料夾"))
        review(args.argument)
    elif args.staged:
        tree = git("write-tree").decode().strip()
        ignores = ignore_patterns()
        paths = sorted({p for _, a, b in changes(head() or empty_tree(), tree) for p in (a, b)
                        if not is_ignored(p, ignores)})
        print(json.dumps({"產品樹": tree, "變更檔案": paths}, ensure_ascii=False, indent=2))
    else:
        with connect() as db:
            commit = head() if not args.argument else git("rev-parse", "--verify", args.argument + "^{commit}").decode().strip()
            row = db.execute("SELECT state, summary FROM commits WHERE id=?", (commit,)).fetchone()
            if not row:
                print(_msg("No guard record yet", "尚無驗證紀錄"))
            else:
                flagged = summarize_flags(row[0])
                if not flagged:
                    print(_msg("Status: OK (everything reviewed, no flags)", "狀態：正常（全部已驗證，無 flag）"))
                else:
                    print(_msg(f"Status: {len(flagged)} outer add-on(s) without a structure review (FLAG)",
                               f"狀態：有 {len(flagged)} 個未經結構驗證的外層外掛（FLAG）"))
                    for item in flagged:
                        print(_msg(f"- [FLAG] {item['外掛']} ({item['修改次數']} | {item['狀態']}): {', '.join(item['檔案'])}",
                                   f"- [FLAG] {item['外掛']}（{item['修改次數']}｜{item['狀態']}）：{'、'.join(item['檔案'])}"))
                summary = json.loads(row[1])
                # "啟用前歷史" is the marker `baseline` stores; show it in the current language.
                verdicts = [_msg("history before the guard was enabled", v) if v == "啟用前歷史" else v
                            for v in (summary.get("判定") or [])]
                if verdicts:
                    print(_msg("Latest commit: " + "; ".join(verdicts), "最新提交：" + "；".join(verdicts)))

        if not args.argument:
            pending = git("-c", "core.quotepath=false", "status", "--short").decode(errors="replace").strip("\n")
            if pending:
                lines = pending.splitlines()
                print(_msg(f"{len(lines)} uncommitted item(s) in the working tree (not counted yet)",
                           f"工作目錄有 {len(lines)} 個未提交項目（尚未計次）"))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
