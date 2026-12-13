[FLAG] kp-audit sandbox_policy_core (129.1s)
Flagged requirements: REQ-2, REQ-4, REQ-5, REQ-6, REQ-7, REQ-8
Requires Human Owner decision: REQ-6, REQ-7
Mechanical fix candidates (AUTO_FIX): REQ-2, REQ-4, REQ-5, REQ-8

## Batch 1/2
# Audit: sandbox_policy_core, Batch 1/2

**Functions audited:** `select_backend_id`, `filter_clean_env`, `sbpl_quote`, `_norm_posix`, `ancestor_dirs_under`, `filter_tool_ro_roots`, `_setenv_args`, `_bwrap_mount_args`

## 0. Spec Self-Contradictions & Precision Traps

- **REQ-3 wording.** "any control character (`\x00`, `\r`, `\n`)" can be read as all C0 controls (with three examples) or as exactly those three. Design and cases use the exact three. Tabs and other controls inside a quoted SBPL literal can't escape the string, because `"` and `\` are escaped. So the closed-list reading is safe. I treat the parenthetical as the definition and do not flag it.
- **REQ-6 `home` boundary is unratified.** REQ-5 explicitly special-cases `home == "/"` (and `""`). REQ-6 validates only `folder` and `argv`. `_bwrap_mount_args` emits `--tmpfs <home>` unconditionally:
  - `home="/"` emits `--tmpfs /`, which masks the earlier `--ro-bind / /`.
  - `home=""` emits `--tmpfs ""`.
  
  bwrap would most likely fail rather than leak, but the spec doesn't say whether this must be rejected with `ValueError` or tolerated. → `[HUMAN_DECISION]`
- No float or rounding traps. Precedence (`extra` overrides `environ`) and ordering (sorted `--setenv`, input-order ro roots) are both defined.

## 1. Field / Naming / Spec Drift

- **`select_backend_id`.** The spec says to normalize non-strings to `""`, which then falls through to `"none"`. Design returns `"none"` directly. Equivalent, so no drift.
- **`filter_clean_env`.** Design says "不匹配正則的 key" but never says `re.search` (unanchored) versus `re.match`. With `re.match`, `OPENAI_API_KEY` would survive. The test `strips_secrets_keeps_safe` happens to catch this. Design also doesn't say the regex runs on `str(k)`, so a non-str key would raise `TypeError` before conversion.
- Everything else matches the spec.

## 2. Business Logic Bugs

- **`ancestor_dirs_under`.** I traced `r="/"`: `prefix="/"`, `cur=""`, giving `["/", "/a", ...]`. Correct. Prefix-collision guard via `r + "/"` is correct.
- **`filter_tool_ro_roots`.** `"/opt"` itself is correctly excluded, because `"/opt".startswith("/opt/")` is False. Home exclusion and dedup after normalization are correct. `h_prefix=""` for `home in ("", "/")` correctly limits output to `/opt/`.
- **`_bwrap_mount_args`.** Ordering is correct: `--tmpfs home` comes before `--ro-bind` of roots under home, so the toolchain binds survive the home mask.
- No other logic bugs found.

## 3. Missing Edge-Case Tests

1. **`ancestor_dirs_under`: no `root="/"` case.** The `prefix="/"` / `cur=""` branch is a distinct code path and is untested. Example: `("/", "/a/b")` → `["/", "/a"]`. Also untested: an empty `root` or `target` → `[]`, and `target` wholly outside `root` (e.g. `/etc/x`).
2. **`filter_clean_env`:**
   - No test that a non-str value is converted (e.g. `{"N": 1}` → `{"N": "1"}`).
   - No test that a non-dict `environ` or `extra` is ignored.
   - The first case is truncated in the summary, so I can't confirm it covers `TOKEN`, `SECRET`, `PASSWORD`/`PASSWD`, `AUTH`, `CREDENTIAL`, `SSH_`, `GPG_`, `DBUS`, `XDG_RUNTIME`.
3. **`filter_tool_ro_roots`:** no test for the strictness boundary `"/opt"` / `"/opt/"` → excluded, and none for `home=""`.
4. **`_norm_posix`:** no test for non-str input → `""`.
5. **`select_backend_id`:** no test for the equality boundary on darwin, e.g. `" Darwin "` → `"seatbelt"` and `"darwin22"` → `"none"`. This is minor.

## 4. Requirement-by-Requirement Audit

- REQ-1: PASS - Design matches strip/lower, `startswith("linux")`, `== "darwin"`, and the non-str rule. Cases cover linux, padded/upper Linux2, darwin, win32 and None. The darwin case/whitespace boundary is untested but low risk.
- REQ-2: FLAG [AUTO_FIX] - Design must state `re.search(..., re.I)` applied to `str(k)`. Cases lack: non-str value conversion to `str`, non-dict `environ`/`extra` ignored, and verifiable coverage of the `DBUS`, `XDG_RUNTIME`, `PASSWD`, `SSH_`, `GPG_`, `TOKEN`, `AUTH`, `CREDENTIAL` alternatives.
- REQ-3: PASS - Design matches validation, the exact error branches and the escape order (`\` before `"`). Cases cover `\n`, `\r`, `\x00`, empty, None, quote and backslash escaping.
- REQ-4: FLAG [AUTO_FIX] - The `root == "/"` branch (`prefix="/"`, `cur=""`) in design.md has no case. Empty-input → `[]` and fully-outside target → `[]` are also untested.
- REQ-5: FLAG [AUTO_FIX] - The "strictly under `/opt/`" boundary (`"/opt"` / `"/opt/"` excluded) and the `home=""` → `/opt/`-only branch (`h_prefix == ""`) have no cases.
- REQ-6: FLAG [HUMAN_DECISION] - The spec doesn't say whether `home` in `""` or `"/"` must be rejected. `_bwrap_mount_args` would emit `--tmpfs /` or `--tmpfs ""`, which contradicts the protective intent shown in REQ-5. The helpers `_setenv_args` (sorted pairs) and `_bwrap_mount_args` (mount order) otherwise match the spec and are tested. `build_bwrap_args` itself is deferred to Batch 2.
- REQ-7: PASS - For this batch's helpers only: `sbpl_quote` and `ancestor_dirs_under` provide the quoting and ancestor primitives the profile needs. `build_seatbelt_profile` itself is deferred to Batch 2.

VERDICT: FLAG

## Batch 2/2
# Audit: sandbox_policy_core, Batch 2/2

Scope: `build_bwrap_args`, `build_seatbelt_profile`, `_backend_capabilities`, `_bwrap_status_messages`, `_seatbelt_status_messages`, `_status_messages`, `classify_sandbox_status`.

`structure_map.md` has a `## 0. Usage & Needs` section, but none of its needs cover these boundaries. There is no `## 3a. Deliberately accepted` or `Out of scope` list, so nothing below was already waived.

## 0. Spec Self-Contradictions & Precision Traps

**0-A [HUMAN_DECISION]: `home == "/"` or `home == ""` is not ratified for REQ-6 or REQ-7.**
- REQ-5 expects `home == "/"` and handles it ("only allow `/opt/` paths").
- REQ-6 always emits `--tmpfs <home>` after `--ro-bind / /`. With `home="/"`, that hides the whole root filesystem, including `/usr/bin` and `prlimit`, so every run breaks.
- With `home=""`, REQ-6 emits `--tmpfs ""`, which fails at bwrap runtime rather than as a clean `ValueError`.
- REQ-7 with `home="/"` emits `(deny file-read* (subpath "/"))`. Only `folder`, `private_tmp` and `ro_roots` are readable after that, so system binaries and libraries cannot be read. The case "home is root: ancestors start at / and are deduplicated" locks this in as expected output.
- `HOME=/` is common in containers, so the owner needs to choose: reject, substitute, or accept as a known fail-closed outcome.

**0-B [HUMAN_DECISION]: REQ-7's rule order lets later allows override `hide_read_paths`.**
- SBPL uses the last matching rule. REQ-7 puts `(deny file-read-data (subpath <p>))` before `(allow file-read* (subpath <p>))` for `[folder, private_tmp, *ro_roots]`.
- So any hide path inside the work folder, `private_tmp` or a `ro_root` becomes readable again. For example, a hide path of `/Users/k/.rustup/credentials` with ro_root `/Users/k/.rustup`.
- Similarly, `ro_roots=["/Users/kai"]` (equal to `home`) re-allows the whole home. The case "prefix collision and target equal to home" accepts this output. The core relies only on the caller running REQ-5 first.
- The spec needs to say whether the hide denies must come last, or whether overlap is the caller's responsibility.

**0-C (minor, no flag): trailing slash on `home` in REQ-7.** REQ-4 normalizes the trailing slash for ancestors, but the `(deny file-read* (subpath "/Users/k/"))` line quotes the raw value. A test pins this ("quoted raw, ancestors use normalized home"), so I treat it as an accepted choice.

No float-precision traps: the limit defaults are exact integers, and no rounding is involved.

## 1. Field / Naming / Spec Drift

- **`build_bwrap_args` folder validation is stricter than the spec.** The design rejects whitespace-only `folder` via `not folder.strip()`. REQ-6 only requires a "non-empty `str`", and no test pins the whitespace behaviour.
- **REQ-6 does not name the `limits` keys or defaults.** The design adds `tmp_size`, `memory` and `file_size` with defaults 268435456, 2147483648 and 52428800. This fills a gap rather than contradicting the spec. The `default_limits_and_empty_arg_allowed` case pins the defaults.
- **`reason` field.** REQ-8 lists `reason` but gives no rule for it. The design's rule is unratified but internally consistent apart from bug 2-A below.

## 2. Business Logic / Mutual-Exclusion Bugs

**2-A [AUTO_FIX]: `classify_sandbox_status` disagrees with `_bwrap_status_messages` / `_seatbelt_status_messages` on precedence.**
- Example input: `("bwrap", None, "Permission denied", "linux")`.
- `reason = err or "not found"` returns `"Permission denied"`, so the probe error wins.
- `_bwrap_status_messages` checks `not binary` first and returns the "not found" detail, so the missing binary wins.
- The doctor output would then show a "not found" detail next to a probe-error reason. Pick one precedence (a missing binary should win) and apply it in both places.

**2-B (minor): `binary` is not normalized but `probe_error` is.** A whitespace-only `binary` such as `"  "` is truthy, which gives `available=True` and `doctor_status="OK"`.

No loop-termination issues. All delegations are explicit: `_setenv_args`, `_bwrap_mount_args`, `ancestor_dirs_under` (called, not rewritten), `_status_messages` and `_backend_capabilities`.

## 3. Missing Critical Edge-Case Tests

**`build_bwrap_args`** has no tests for these validation branches and behaviours:
- `argv[0] == ""`, e.g. `["", "x"]`
- an argv containing a non-string element, e.g. `["python3", 1]`
- `argv` that is not a list, e.g. `"python3"`
- `folder` that is not a string, e.g. `123`
- `folder` that is whitespace only, e.g. `"  "`
- `limits` that is not a dict (the `isinstance` fallback to `{}`)
- partial `limits`, where some keys use defaults
- several `clean_env_map` keys, to prove the "sorted `--setenv` pairs" clause end-to-end (the only case has one key)
- several `hide_paths` / `ro_roots`, to prove order is preserved

**`build_seatbelt_profile`**: there is no case where a hide path overlaps an allowed read target. Such a case would pin down the semantics behind 0-B.

**`classify_sandbox_status`**:
- Whitespace-only `probe_error` (e.g. `"   "`) is untested; only `""` is covered, and REQ-8 says "empty/whitespace".
- The "binary missing plus probe_error set" precedence (2-A) is untested.
- The bwrap missing-binary and bwrap probe-error paths are tested only on the helper, not through `classify`. REQ-8 states both explicitly, so they are worth a `classify`-level case.

## 4. Requirement-by-Requirement Audit

REQ-6: FLAG [HUMAN_DECISION] - `--tmpfs <home>` is emitted unconditionally, and the spec gives no rule for `home == "/"` (which hides the root mount) or `home == ""` (which emits an invalid `--tmpfs ""`), even though REQ-5 expects `home == "/"`.
REQ-6: FLAG [AUTO_FIX] - `cases_build_bwrap_args.json` does not test the `argv[0] == ""`, non-string argv element, non-list argv, non-str folder, whitespace-only folder (the design's `.strip()` goes beyond the spec's "non-empty"), non-dict `limits` fallback and partial-`limits` branches, nor multi-key `--setenv` sorting.
REQ-7: FLAG [HUMAN_DECISION] - The mandated order puts `(deny file-read-data …)` for `hide_read_paths` before `(allow file-read* …)` for `[folder, private_tmp, *ro_roots]`, so overlapping hide paths (and `ro_root == home`) are re-allowed by SBPL last-match. The `home="/"` case denies reading the whole filesystem and is locked in by the "home is root" test. Neither has a ratified rule.
REQ-8: FLAG [AUTO_FIX] - In `classify_sandbox_status`, `reason = err or "not found"` lets the probe error win when the binary is missing, while `_bwrap_status_messages` / `_seatbelt_status_messages` let "not found" win; the precedence needs aligning. Cases also lack a whitespace-only `probe_error` (the spec's "empty/whitespace" clause) and the missing-binary-plus-probe-error combination.

VERDICT: FLAG

---
Next steps (FLAG = stop; max 2 automatic retries before escalating to Human Owner):
1. If `[HUMAN_DECISION]` or spec ambiguity/scope change: ask Human Owner first before editing spec.md.
2. To partially re-design affected function(s): `zhiyi architect /home/user/Zhiyi/units/sandbox_policy_core --only <fn1,fn2> "fix reason"`
3. Re-run cold audit until PASS: `zhiyi audit /home/user/Zhiyi/units/sandbox_policy_core --only <fn1,fn2>` (or full `zhiyi audit /home/user/Zhiyi/units/sandbox_policy_core`)

## Resolution (owner decisions, applied after this audit)

This report was generated against the earlier spec. A fresh cold audit (LLM) is still pending; until then, this is how each flag was handled:

- **0-A / REQ-6, REQ-7 [HUMAN_DECISION] `home` is `/` or `""`: reject.** `build_bwrap_args` raises `ValueError` when `_norm_posix(home)` is `""` or `"/"`. `build_seatbelt_profile` raises `ValueError` for `"/"` (`""` is already rejected by `sbpl_quote`).
- **0-B / REQ-7 [HUMAN_DECISION] hide vs allow order: hide wins.** `(deny file-read-data ...)` lines for `hide_read_paths` are now emitted last, so SBPL last-match-wins keeps them hidden even inside `folder`, `private_tmp` or a `ro_root`.
- **REQ-7 escape guards widened:** `(deny job-creation)`, extra LaunchServices / Apple Events mach services, and `/bin/launchctl` added to the exec deny. Not yet run on a real Mac (the macOS live contract test skips elsewhere).
- **REQ-2, REQ-4, REQ-5, REQ-8 [AUTO_FIX]:** design wording and missing boundary cases added (cases 53 → 78); `classify_sandbox_status` normalizes blank `binary` and reports `"not found"` before a probe error.
