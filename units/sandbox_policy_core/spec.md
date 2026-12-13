# sandbox_policy_core Specification

## Goal
Pure, zero-I/O cross-platform sandbox policy engine backing `zhiyi/sandbox/backend.py` and `zhiyi/doctor.py`. Implements the deterministic rules of the 3-Layer Platform Stability Baseline: platform backend selection, secret env filtering, toolchain read-only root & ancestor metadata calculation, structured shell-free Linux `bwrap` argv assembly, macOS Seatbelt SBPL quoting and policy generation, and capability-aware status classification.

## Requirements

1. **Platform backend selection (`select_backend_id`)**:
   - Signature: `select_backend_id(platform: str) -> str`.
   - Normalize non-string inputs to `""`; strip and lowercase `platform`.
   - Return `"bwrap"` if it starts with `"linux"`, `"seatbelt"` if it equals `"darwin"`, otherwise `"none"`.

2. **Secret environment filtering (`filter_clean_env`)**:
   - Signature: `filter_clean_env(environ: dict, extra: dict | None = None) -> dict`.
   - Drop any key matching `r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|AUTH|CREDENTIAL|SSH_|GPG_|DBUS|XDG_RUNTIME|COOKIE|PRIVATE|BEARER|NETRC"` (case-insensitive).
   - Convert surviving keys and values to `str`, then merge `extra` (if a `dict`) so explicit sandbox overrides (`HOME`, `TMPDIR`, `RUSTUP_HOME`) take precedence.

3. **SBPL path quoting & injection guard (`sbpl_quote`)**:
   - Signature: `sbpl_quote(path: str) -> str`.
   - Raise `ValueError` if `path` is not a non-empty `str` or contains any control character (`\x00`, `\r`, `\n`).
   - Escape `\` to `\\` and `"` to `\"`, and wrap in double quotes.

4. **Strict ancestor traversal paths (`ancestor_dirs_under`)**:
   - Signature: `ancestor_dirs_under(root: str, target: str) -> list[str]`.
   - Pure POSIX path logic on caller-resolved paths (no disk I/O): normalize trailing slashes (preserving `"/"`).
   - If `target` is strictly inside `root`, return the ordered list of strict ancestor directories starting from `root` down to `target`'s parent (needed for macOS Seatbelt `file-read-metadata`).
   - If `target == root` or `target` is outside `root` (including prefix collisions like `/Users/kai2` vs `/Users/kai`), return `[]`.

5. **Read-only toolchain root allowlist (`filter_tool_ro_roots`)**:
   - Signature: `filter_tool_ro_roots(home: str, candidates: list[str]) -> list[str]`.
   - Normalize trailing slashes, drop empty entries, never allow `home` itself (and when `home == "/"`, only allow `"/opt/"` paths), and keep only unique directories strictly under `"/opt/"` or `f"{home}/"` preserving input order.

6. **Structured shell-free Linux bwrap argv builder (`build_bwrap_args`)**:
   - Signature: `build_bwrap_args(folder: str, argv: list[str], home: str, clean_env_map: dict, hide_paths: list[str], ro_roots: list[str], limits: dict) -> list[str]`.
   - Validate `folder` is a non-empty non-whitespace `str`, `home` is a non-empty non-root `str` (`_norm_posix(home)` not in `("", "/")`), and `argv` is a non-empty `list` of strings with non-empty `argv[0]` (raise `ValueError` otherwise).
   - Emit `bwrap --unshare-all --die-with-parent --new-session --clearenv` with sorted `--setenv` pairs, `--ro-bind / /`, `--dev /dev`, `--proc /proc`, `--size <tmp_size> --tmpfs /tmp`, `--tmpfs /run`, `--tmpfs <home>`, `--tmpfs <p>` for each `hide_paths`, `--ro-bind <r> <r>` for each `ro_roots`, `--bind <folder> <folder> --chdir <folder>`, `prlimit --as=<memory> --fsize=<file_size> --`, followed by `*argv`.

7. **macOS Seatbelt SBPL profile builder (`build_seatbelt_profile`)**:
   - Signature: `build_seatbelt_profile(folder: str, private_tmp: str, home: str, ro_roots: list[str], hide_read_paths: list[str]) -> str`.
   - Quote every path via `sbpl_quote` (propagating `ValueError` on unsafe paths).
   - Reject `_norm_posix(home) == "/"` with `ValueError` (never deny reading the entire root filesystem).
   - Emit `(version 1)`, `(allow default)`, `(deny network*)`, then the four out-of-sandbox escape guards `(deny appleevent-send)`, `(deny job-creation)`, `(deny mach-lookup (global-name "com.apple.coreservices.launchservicesd") (global-name "com.apple.lsd.mapdb") (global-name "com.apple.lsd.modifydb") (global-name "com.apple.coreservices.appleevents"))`, `(deny process-exec (literal "/usr/bin/open") (literal "/usr/bin/osascript") (literal "/bin/launchctl"))` (blocking Apple Events, LaunchServices, and `launchd`/`launchctl` job submission escapes), then `(deny file-write*)`, `(allow file-write* (subpath <folder>) (subpath <private_tmp>) (literal "/dev/null") (literal "/dev/zero") (literal "/dev/tty"))`, `(deny file-read* (subpath <home>))`, `(allow file-read* (subpath <p>))` for `[folder, private_tmp, *ro_roots]`, sorted unique `(allow file-read-metadata (literal <anc>))` for all ancestors under `home`, and finally `(deny file-read-data (subpath <p>))` for each `hide_read_paths` last so SBPL last-match-wins guarantees hidden paths cannot be re-exposed by earlier allows.

8. **Capability-aware sandbox status classifier (`classify_sandbox_status`)**:
   - Signature: `classify_sandbox_status(backend_id: str, binary: str | None, probe_error: str | None, platform: str) -> dict`.
   - Normalize empty/whitespace `probe_error` and `binary` to `None`. When `supported` and `binary` is `None`, `reason` MUST be `"not found"` even if `probe_error` was passed (matching status message precedence).
   - Return dict with `backend`, `supported_platform`, `available`, `doctor_status` (`"OK"` / `"FAIL"` / `"INFO"`), `capabilities` (`network_deny`, `write_lock`, `home_hide`, `pid_isolation`, `memory_limit`), `binary`, `reason`, `detail_en`, `detail_zh`, `fix_en`, `fix_zh`.
   - For `"bwrap"` when missing binary: `detail_en` contains `"bwrap (bubblewrap) not found"`; when `probe_error` is set: `fix_en` and `fix_zh` contain `"--cap-add=SYS_ADMIN"`.
   - For `"seatbelt"`: `capabilities["pid_isolation"]` and `capabilities["memory_limit"]` are `False`; `"bwrap"` has all 5 capabilities `True`.
   - For `"none"`: `supported_platform=False`, `available=False`, `doctor_status="INFO"`, with WSL2 guidance in `fix_en` and `fix_zh`.

## Scope & Boundaries
- Pure Python 3.11+ standard library only (`re`); zero disk I/O, zero subprocesses, zero `os.environ` reads.
- Complexity limits: every function MUST stay at `C901 <= 6`, `nesting <= 3`, `<= 25 lines`.
- Every public function accepts and returns only JSON-serializable values.
