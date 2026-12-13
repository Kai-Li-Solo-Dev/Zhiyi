# sandbox_policy_core Design

## Functions

### select_backend_id
- 拿到：platform: str | None | any（平台字串，如 "linux"、"darwin"、"win32"）
- 交出：str（"bwrap"、"seatbelt" 或 "none"）
- 要做的事：若 not isinstance(platform, str) 回傳 "none"；norm = platform.strip().lower()；若 norm.startswith("linux") 回傳 "bwrap"；若 norm == "darwin" 回傳 "seatbelt"；否則回傳 "none"。
- 例子："linux" -> "bwrap"；" Linux2 " -> "bwrap"；"darwin" -> "seatbelt"；"win32" -> "none"；None -> "none"。

### filter_clean_env
- 拿到：environ: dict, extra: dict | None = None
- 交出：dict（移除敏感環境變數並合併 extra 後的新 dict[str, str]）
- 要做的事：使用不區分大小寫的正則 `r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|AUTH|CREDENTIAL|SSH_|GPG_|DBUS|XDG_RUNTIME|COOKIE|PRIVATE|BEARER|NETRC"`；建立 out dict，若 isinstance(environ, dict) 則走訪 items()，將不匹配正則的 key/value 轉成 str 放入 out；若 isinstance(extra, dict) 則將 extra 的 items() 轉成 str 覆寫進 out；回傳 out。
- 例子：({"PATH": "/usr/bin", "LANG": "en", "API_KEY": "x", "api_key": "y", "MY_COOKIE": "c"}, {"HOME": "/tmp/h", "TMPDIR": "/tmp/t"}) -> {"PATH": "/usr/bin", "LANG": "en", "HOME": "/tmp/h", "TMPDIR": "/tmp/t"}；({"SECRET_A": "1"}, None) -> {}。

### sbpl_quote
- 拿到：path: str（單一非空路徑字串）
- 交出：str（以雙引號包住且跳脫 `\` 與 `"` 的 SBPL 字串字面值）
- 要做的事：若 not isinstance(path, str) 或 path == "" 拋出 ValueError("Sandbox path must be a non-empty string")；若任何字元在 ("\x00", "\r", "\n") 中，拋出 ValueError(f"Unsafe control character in sandbox path: {path!r}")；escaped = path.replace("\\", "\\\\").replace('"', '\\"')；回傳 f'"{escaped}"'。
- 例子："/tmp/work" -> '"/tmp/work"'；'/tmp/a "b"\\c' -> '"/tmp/a \\"b\\"\\\\c"'；"/tmp/x\n(allow)" -> 丟出 ValueError；"" -> 丟出 ValueError；None -> 丟出 ValueError。

### _norm_posix
- 拿到：path: str
- 交出：str（移除尾端多餘 `/` 的字串，但 `"/"` 保持為 `"/"`；呼叫端保證輸入為已 resolve 的絕對路徑）
- 要做的事：若 not isinstance(path, str) 回傳 ""；s = path.rstrip("/")；回傳 "/" if (path.startswith("/") and s == "") else s。
- 例子："/Users/kai/" -> "/Users/kai"；"/" -> "/"；"///" -> "/"；"" -> ""。

### ancestor_dirs_under
- 拿到：root: str, target: str（已正規化的 POSIX 路徑）
- 交出：list[str]（從 root 到 target 父目錄的嚴格父層路徑清單；若 target 不在 root 內則回傳 []）
- 要做的事：r = _norm_posix(root)；t = _norm_posix(target)；若 r == "" 或 t == "" 或 t == r 回傳 []；prefix = "/" if r == "/" else r + "/"；若 not t.startswith(prefix) 回傳 []；parts = t[len(prefix):].split("/")；out = [r]；cur = "" if r == "/" else r；走訪 parts[:-1]，cur = f"{cur}/{part}" 並加入 out；回傳 out。
- 例子：("/Users/kai", "/Users/kai/a/b") -> ["/Users/kai", "/Users/kai/a"]；("/Users/kai", "/Users/kai/x") -> ["/Users/kai"]；("/Users/kai", "/Users/kai2/x") -> []；("/Users/kai", "/Users/kai") -> []。

### filter_tool_ro_roots
- 拿到：home: str, candidates: list[str]
- 交出：list[str]（去重、保序、且嚴格位於 `/opt/` 或 `home/` 底下、排除 `home` 本身的路徑清單；當 `home == "/"` 時不開放所有根目錄路徑，只保留 `/opt/`）
- 要做的事：h = _norm_posix(home)；h_prefix = "" if h in ("", "/") else h + "/"；out = []；seen = set()；走訪 candidates，c = _norm_posix(item)；若 c == "" 或 c == h 或 c in seen 則跳過；若 c.startswith("/opt/") 或 (h_prefix != "" and c.startswith(h_prefix)) 則加入 seen 與 out；回傳 out。
- 例子：("/Users/kai", ["/Users/kai", "/Users/kai/.rustup/", "/opt/homebrew", "/Users/kai/.rustup", "/usr/bin"]) -> ["/Users/kai/.rustup", "/opt/homebrew"]；("/", ["/etc", "/opt/node"]) -> ["/opt/node"]。

### _setenv_args
- 拿到：clean_env_map: dict
- 交出：list[str]（依 key 排序的 `["--setenv", k, v, ...]` 清單）
- 要做的事：out = []；若 isinstance(clean_env_map, dict)，依 sorted(clean_env_map.keys()) 走訪，對每個 k 加入 "--setenv", str(k), str(clean_env_map[k])；回傳 out。
- 例子：({"Z": "2", "A": "1"}) -> ["--setenv", "A", "1", "--setenv", "Z", "2"]；({}) -> []。

### _bwrap_mount_args
- 拿到：home: str, hide_paths: list[str], ro_roots: list[str], tmp_size: int
- 交出：list[str]（bwrap 的根目錄唯讀、/dev、/proc、/tmp、/run、home 隱藏與工具鏈 ro-bind 參數清單）
- 要做的事：建立基礎清單 `["--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--size", str(tmp_size), "--tmpfs", "/tmp", "--tmpfs", "/run", "--tmpfs", home]`；對每個 hide_paths 加入 `["--tmpfs", p]`；對每個 ro_roots 加入 `["--ro-bind", r, r]`；回傳清單。
- 例子：("/home/u", ["/var"], ["/home/u/.rustup"], 100) -> 包含 `--size 100 --tmpfs /tmp --tmpfs /run --tmpfs /home/u --tmpfs /var --ro-bind /home/u/.rustup /home/u/.rustup`。

### build_bwrap_args
- 拿到：folder: str, argv: list[str], home: str, clean_env_map: dict, hide_paths: list[str], ro_roots: list[str], limits: dict
- 交出：list[str]（可直接傳給 subprocess.Popen 的無 shell bwrap 指令陣列）
- 要做的事：若 not isinstance(folder, str) 或 not folder.strip() 拋出 ValueError("folder must be a non-empty string")；若 not isinstance(argv, list) 或 not argv 或 not isinstance(argv[0], str) 或 argv[0] == "" 或 not all(isinstance(x, str) for x in argv) 拋出 ValueError("argv must be a non-empty list of strings")；lim = limits if isinstance(limits, dict) else {}；取 tmp_size（預設 268435456）、memory（預設 2147483648）、file_size（預設 52428800）；呼叫 _setenv_args 與 _bwrap_mount_args 組裝並回傳 `["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", *_setenv_args(clean_env_map), *_bwrap_mount_args(home, hide_paths, ro_roots, tmp_size), "--bind", folder, folder, "--chdir", folder, "prlimit", f"--as={memory}", f"--fsize={file_size}", "--", *argv]`。
- 例子：folder="/tmp/w", argv=["python3", "inner.py"], home="/home/u", clean_env_map={"PATH": "/usr/bin"}, hide_paths=["/var"], ro_roots=["/home/u/.rustup"], limits={"tmp_size": 100, "memory": 200, "file_size": 300} -> 完整 bwrap + prlimit 陣列；argv=[] -> 丟出 ValueError。

### build_seatbelt_profile
- 拿到：folder: str, private_tmp: str, home: str, ro_roots: list[str], hide_read_paths: list[str]
- 交出：str（完整的 macOS Seatbelt SBPL policy 字串，以 `"\n"` 連接每一行，結尾多一個 `"\n"`）
- 要做的事：先呼叫 sbpl_quote 處理 folder、private_tmp、home，得到 q_folder、q_tmp、q_home（不安全的路徑直接讓 ValueError 往外丟，不要 try/except）；用一個 list literal 一次寫出 8 個固定開頭行（可以一行放兩個元素，讓函式維持在 25 行內），順序必須完全照這樣：`"(version 1)"`、`"(allow default)"`、`"(deny network*)"`、`"(deny appleevent-send)"`、`'(deny mach-lookup (global-name "com.apple.coreservices.launchservicesd"))'`、`'(deny process-exec (literal "/usr/bin/open") (literal "/usr/bin/osascript"))'`、`"(deny file-write*)"`、`f'(allow file-write* (subpath {q_folder}) (subpath {q_tmp}) (literal "/dev/null") (literal "/dev/zero") (literal "/dev/tty"))'`；三個 escape guard（appleevent-send、launchservicesd mach-lookup、open/osascript process-exec）一定要在 `(deny network*)` 之後、`(deny file-write*)` 之前；接著依輸入順序走訪 hide_read_paths，每個 p 加一行 `f"(deny file-read-data (subpath {sbpl_quote(p)}))"`；然後加一行 `f"(deny file-read* (subpath {q_home}))"`；建立 ancestors = set()；依序走訪 read_allow = [folder, private_tmp, *ro_roots]，每個 target 加一行 `f"(allow file-read* (subpath {sbpl_quote(target)}))"`，再用 ancestors.update(ancestor_dirs_under(home, target)) 收集上層目錄（呼叫 ancestor_dirs_under，不要自己重寫）；最後走訪 sorted(ancestors)，每個 anc 加一行 `f"(allow file-read-metadata (literal {sbpl_quote(anc)}))"`；回傳 `"\n".join(lines) + "\n"`。
- 例子：folder="/Users/k/w", private_tmp="/private/tmp/sb", home="/Users/k", ro_roots=["/Users/k/.rustup"], hide_read_paths=["/private/var/log"] -> '(version 1)\n(allow default)\n(deny network*)\n(deny appleevent-send)\n(deny mach-lookup (global-name "com.apple.coreservices.launchservicesd"))\n(deny process-exec (literal "/usr/bin/open") (literal "/usr/bin/osascript"))\n(deny file-write*)\n(allow file-write* (subpath "/Users/k/w") (subpath "/private/tmp/sb") (literal "/dev/null") (literal "/dev/zero") (literal "/dev/tty"))\n(deny file-read-data (subpath "/private/var/log"))\n(deny file-read* (subpath "/Users/k"))\n(allow file-read* (subpath "/Users/k/w"))\n(allow file-read* (subpath "/private/tmp/sb"))\n(allow file-read* (subpath "/Users/k/.rustup"))\n(allow file-read-metadata (literal "/Users/k"))\n'；folder="/tmp/w", private_tmp="/tmp/t", home="/Users/k", ro_roots=[], hide_read_paths=[] -> '(version 1)\n(allow default)\n(deny network*)\n(deny appleevent-send)\n(deny mach-lookup (global-name "com.apple.coreservices.launchservicesd"))\n(deny process-exec (literal "/usr/bin/open") (literal "/usr/bin/osascript"))\n(deny file-write*)\n(allow file-write* (subpath "/tmp/w") (subpath "/tmp/t") (literal "/dev/null") (literal "/dev/zero") (literal "/dev/tty"))\n(deny file-read* (subpath "/Users/k"))\n(allow file-read* (subpath "/tmp/w"))\n(allow file-read* (subpath "/tmp/t"))\n'（沒有任何 file-read-metadata 行）；folder="/Users/k/w\n(allow default)" -> 丟出 ValueError；ro_roots=["/Users/k/a\x00"] -> 丟出 ValueError；home="" -> 丟出 ValueError。

### _backend_capabilities
- 拿到：backend_id: str
- 交出：dict（含 network_deny, write_lock, home_hide, pid_isolation, memory_limit 五個 bool 欄位）
- 要做的事：若 backend_id == "bwrap" 回傳五個皆 True；若 backend_id == "seatbelt" 回傳 network_deny/write_lock/home_hide 為 True，pid_isolation/memory_limit 為 False；否則回傳五個皆 False。
- 例子："bwrap" -> 全 True；"seatbelt" -> pid_isolation/memory_limit 為 False；"none" -> 全 False。

### _bwrap_status_messages
- 拿到：binary: str | None, probe_error: str | None
- 交出：dict（含 detail_en, detail_zh, fix_en, fix_zh 四個 str 欄位）
- 要做的事：若 not binary 回傳 detail_en="bwrap (bubblewrap) not found: KP2a precheck and KP3/KP4 run every case inside a bwrap sandbox, and Zhiyi will not run them unsandboxed. Install bubblewrap (`sudo apt install bubblewrap` or `sudo pacman -S bubblewrap`); on macOS or Windows use Linux or WSL2. Check with `zhiyi doctor`."、detail_zh="找不到 bwrap（bubblewrap）— Linux 執行 KP2a/KP3/KP4 沙盒測試需要此工具"、fix_en="Install bubblewrap (e.g. `sudo apt install bubblewrap` or `sudo pacman -S bubblewrap`)"、fix_zh="請安裝 bubblewrap（如 `sudo apt install bubblewrap` 或 `sudo pacman -S bubblewrap`）"；若 probe_error 非空回傳 detail_en=f"{binary} found, but it cannot start a sandbox ({probe_error}); KP2a/KP3/KP4 will stop"、detail_zh=f"找到 {binary}，但開不了沙盒（{probe_error}）；KP2a/KP3/KP4 會停下"、fix_en="Allow unprivileged user namespaces (Ubuntu 24.04+: add a bwrap AppArmor profile or set `kernel.apparmor_restrict_unprivileged_userns=0`; Docker/Podman: `--cap-add=SYS_ADMIN` or `--privileged`), or run Zhiyi on host Linux/WSL2"、fix_zh="允許一般使用者建立 user namespace（Ubuntu 24.04+：加 bwrap 的 AppArmor profile，或設 `kernel.apparmor_restrict_unprivileged_userns=0`；Docker/Podman：加 `--cap-add=SYS_ADMIN` 或 `--privileged`），或改在主機 Linux/WSL2 上跑 Zhiyi"；否則回傳 detail_en=detail_zh=f"bwrap ({binary})"、fix_en=fix_zh=""。
- 例子：(None, None) -> missing 提示；("/usr/bin/bwrap", "Permission denied") -> userns 提示；("/usr/bin/bwrap", None) -> "bwrap (/usr/bin/bwrap)"。

### _seatbelt_status_messages
- 拿到：binary: str | None, probe_error: str | None
- 交出：dict（含 detail_en, detail_zh, fix_en, fix_zh 四個 str 欄位）
- 要做的事：若 not binary 回傳 detail_en="sandbox-exec not found on macOS — required for sandboxed KP2a/KP3/KP4 execution"、detail_zh="macOS 找不到 sandbox-exec — 執行 KP2a/KP3/KP4 沙盒測試需要此工具"、fix_en="Ensure macOS `/usr/bin/sandbox-exec` is available, or run Zhiyi inside a Linux container"、fix_zh="請確認 macOS `/usr/bin/sandbox-exec` 可用，或改在 Linux 容器內執行 Zhiyi"；若 probe_error 非空回傳 detail_en=f"{binary} found, but Seatbelt sandbox probe failed ({probe_error}); KP2a/KP3/KP4 will stop"、detail_zh=f"找到 {binary}，但 Seatbelt 沙盒探測失敗（{probe_error}）；KP2a/KP3/KP4 會停下"、fix_en="Run outside nested macOS sandboxes or use a Linux container with bwrap"、fix_zh="請避免在巢狀 macOS 沙盒內執行，或改用含 bwrap 的 Linux 容器"；否則回傳 detail_en=detail_zh=f"seatbelt ({binary})"、fix_en=fix_zh=""。
- 例子：(None, None) -> missing 提示；("/usr/bin/sandbox-exec", "denied") -> probe fail 提示；("/usr/bin/sandbox-exec", None) -> "seatbelt (/usr/bin/sandbox-exec)"。

### _status_messages
- 拿到：backend_id: str, binary: str | None, probe_error: str | None, platform: str
- 交出：dict（含 detail_en, detail_zh, fix_en, fix_zh 四個 str 欄位）
- 要做的事：若 backend_id == "bwrap" 回傳 _bwrap_status_messages(binary, probe_error)；若 backend_id == "seatbelt" 回傳 _seatbelt_status_messages(binary, probe_error)；否則回傳 detail_en=f"Platform {platform}: no native sandbox backend yet (KP1/KP2/Board work cross-platform; KP2a/KP3/KP4 sandbox requires Linux/WSL2 or macOS)"、detail_zh=f"平台 {platform}：尚無原生沙盒後端（KP1/KP2/Board 跨平台可用，KP2a/KP3/KP4 沙盒需 Linux/WSL2 或 macOS）"、fix_en="On Windows, run Zhiyi inside WSL2 (Linux with bubblewrap)"、fix_zh="在 Windows 上請改於 WSL2（安裝 bubblewrap 的 Linux 環境）執行 Zhiyi"。
- 例子：("bwrap", None, None, "linux") -> 轉交 _bwrap_status_messages；("seatbelt", None, None, "darwin") -> 轉交 _seatbelt_status_messages；("none", None, None, "win32") -> Windows WSL2 提示。

### classify_sandbox_status
- 拿到：backend_id: str, binary: str | None, probe_error: str | None, platform: str
- 交出：dict（含 backend, supported_platform, available, doctor_status, capabilities, binary, reason, detail_en, detail_zh, fix_en, fix_zh）
- 要做的事：err = probe_error if (isinstance(probe_error, str) and probe_error.strip()) else None；supported = backend_id in ("bwrap", "seatbelt")；available = bool(supported and binary and err is None)；doctor_status = "INFO" if not supported else ("OK" if available else "FAIL")；reason = None if available else (err or ("not found" if supported else f"unsupported platform {platform}"))；呼叫 _status_messages(backend_id, binary, err, platform) 與 _backend_capabilities(backend_id) 組出並回傳完整 dict。
- 例子：("bwrap", "/usr/bin/bwrap", None, "linux") -> doctor_status="OK"；("seatbelt", None, None, "darwin") -> doctor_status="FAIL", reason="not found"；("none", None, None, "win32") -> doctor_status="INFO"。

## Requirement Coverage
- 1: select_backend_id
- 2: filter_clean_env
- 3: sbpl_quote
- 4: _norm_posix, ancestor_dirs_under
- 5: _norm_posix, filter_tool_ro_roots
- 6: _setenv_args, _bwrap_mount_args, build_bwrap_args
- 7: sbpl_quote, ancestor_dirs_under, build_seatbelt_profile
- 8: _backend_capabilities, _bwrap_status_messages, _seatbelt_status_messages, _status_messages, classify_sandbox_status
