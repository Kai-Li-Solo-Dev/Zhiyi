# Unit Design: `config_sandbox_core`

- **Unit**: `config_sandbox_core` (Layer 1 — System Core, #5 in DAG)
- **Target Language**: Python 3.11+（純 stdlib `typing.Any`，零 OS/檔案/網路/subprocess I/O，零外部依賴）
- **Complexity Ceiling**: 每個函式皆須嚴守 `CC <= 6`、`nesting <= 3`、`non-empty lines <= 25`
- **Role**: KP2a Architect 鎖定設計文件（已修畢 KP2b Cold Auditor 3 項 FLAG）

---

## 1. 模組常數（Immutable Constants）

| 常數名稱 | 型別 | 值 |
| --- | --- | --- |
| `SUPPORTED_PLATFORMS` | `frozenset[str]` | `frozenset({"linux", "darwin", "wsl2", "windows"})` |
| `SUPPORTED_STEP_LANGS` | `frozenset[str]` | `frozenset({"python", "rust", "typescript", "go", "c"})` |
| `SANDBOX_CAPABILITIES` | `tuple[str, ...]` | `("network_deny", "write_lock", "home_secret_isolation", "argv_exec", "process_group_reap", "fail_closed_probe")` |
| `BUILDER_CLI_CAPABILITIES` | `tuple[str, ...]` | `("tools_disabled", "empty_workdir", "single_turn_stdio", "no_auto_retry")` |
| `PERSONAL_PATH_RULES` | `tuple[tuple[str, str], ...]` | `(("/Users/", "macOS personal home path"), ("/home/", "Linux personal home path"), ("~/llama-build", "Hardcoded llama-build home path"), ("SCHEDULE-", "Hardcoded schedule identifier"))`（Windows 路徑由 `_match_personal_path` 先行以正規化小寫 `"c:/users/"` 偵測） |

---

## 2. 鎖定函式清單與複雜度預算

### 2.1 公開 API（5 個函式）

| # | 函式簽章 | 對應 SPEC | 預估 CC | 預估 Nesting | 預估非空行數（88 字元排版） |
| --- | --- | --- | --- | --- | --- |
| 1 | `resolve_setting(key: str, env_map: dict[Any, Any], toml_map: dict[Any, Any], deprecated_aliases: Any = None, required: bool = True) -> dict[str, Any]` | SPEC-1 | 5 | 1 | 18 |
| 2 | `detect_personal_paths(config_map: dict[Any, Any]) -> list[dict[str, str]]` | SPEC-2 | 1 | 0 | 5 |
| 3 | `evaluate_sandbox_policy(platform_name: str, capabilities: dict[Any, Any]) -> dict[str, Any]` | SPEC-3 | 4 | 0 | 14 |
| 4 | `select_memory_limit_strategy(platform_name: str, step_lang: str, cgroup_available: bool) -> dict[str, str]` | SPEC-4 | 4 | 1 | 14 |
| 5 | `check_builder_cli_isolation(backend_caps: dict[Any, Any]) -> dict[str, Any]` | SPEC-5 | 1 | 0 | 8 |

### 2.2 內部輔助函式（13 個函式）

| # | 函式簽章 | 職責 | 預估 CC | 預估 Nesting | 預估非空行數 |
| --- | --- | --- | --- | --- | --- |
| 1 | `_validate_non_empty_str(value: Any, field_name: str) -> str` | 嚴格驗證 `type(value) is str` 且去空白後非空，回傳 `value.strip()`；否則拋 `ValueError` | 3 | 1 | 4 |
| 2 | `_validate_dict(value: Any, field_name: str) -> dict[Any, Any]` | 驗證 `isinstance(value, dict)`；否則拋 `ValueError` | 2 | 1 | 4 |
| 3 | `_validate_choice(value: Any, allowed: frozenset[str], field_name: str) -> str` | 先呼叫 `_validate_non_empty_str` 再轉小寫並比對 `allowed`（防 unhashable 觸發 `TypeError`） | 2 | 1 | 5 |
| 4 | `_extract_value(mapping: dict[Any, Any], key: str) -> tuple[bool, Any]` | 讀取設定值：`None`、空字串或純空白字串視為未設定 `(False, None)`；非空字串回傳 `(True, stripped)`；其餘非 `None` 值原樣回傳 `(True, raw)` | 5 | 2 | 8 |
| 5 | `_make_setting_result(ok: bool, value: Any, source: str, warnings: list[str], error: str = "") -> dict[str, Any]` | 組裝 SPEC-1 固定 5 鍵回傳 dict，確保 `resolve_setting` 在 88 字元排版下穩定 `<= 18` 非空行 | 1 | 0 | 7 |
| 6 | `_collect_deprecation_warnings(env_map: dict[Any, Any], canonical_env: str, deprecated_aliases: Any) -> list[str]` | 驗證 `deprecated_aliases`（`None` 或 `list`/`tuple`/`set`/`frozenset` 之非空字串），對 `env_map` 中存在且非空者產出警告，並以 `sorted(set(...))` 去重排序，絕不採用其值 | 5 | 2 | 14 |
| 7 | `_match_personal_path(value: str) -> str \| None` | 先以 `"c:/users/" in value.replace("\\", "/").lower()` 偵測 Windows 個人路徑（回傳 `"Windows personal home path"`），再依序比對 `PERSONAL_PATH_RULES`（保留 `"/Users/"` 區分大小寫） | 4 | 2 | 7 |
| 8 | `_scan_dict(mapping: dict[Any, Any], prefix: str, findings: list[dict[str, str]]) -> None` | 遍歷 `dict` 鍵值，以 `f"{prefix}.{key}"`（根層 `str(key)`）遞迴呼叫 `_scan_node` | 3 | 1 | 4 |
| 9 | `_scan_list(items: list[Any], prefix: str, findings: list[dict[str, str]]) -> None` | 遍歷 `list` 元素，以 `f"{prefix}[{idx}]"` 遞迴呼叫 `_scan_node` | 2 | 1 | 3 |
| 10 | `_scan_node(node: Any, prefix: str, findings: list[dict[str, str]]) -> None` | 分派 `str`（比對路徑）、`dict`（`_scan_dict`）、`list`（`_scan_list`），其他型別安全略過 | 5 | 2 | 9 |
| 11 | `_find_missing_bool_caps(caps: dict[Any, Any], required_caps: tuple[str, ...]) -> list[str]` | 檢查每項必要能力是否嚴格為 `True`（`caps.get(cap) is not True`），回傳排序後缺失清單 | 3 | 1 | 2 |
| 12 | `_build_sandbox_denial_reason(tier: str, missing: list[str]) -> str` | 組合 Tier-2 拒絕對話與缺失能力清單，回傳非空 `reason` 字串 | 3 | 1 | 7 |
| 13 | `_select_linux_memory_strategy(lang: str, cgroup_available: bool) -> dict[str, str]` | 處理 Linux / WSL2 記憶體限制策略分派（`cgroup_memory_max` → TypeScript `rss_watchdog` → `prlimit_as`） | 3 | 1 | 6 |

---

## 3. 各規格詳細契約

### SPEC-1：`resolve_setting(key, env_map, toml_map, deprecated_aliases=None, required=True)`
- **輸入驗證（皆拋 `ValueError`）**：
  - `key` 必須滿足 `type(key) is str` 且 `key.strip() != ""`（拒收 `""`、`"   "`、`None`、`True`、`123`、`["k"]`）。
  - `env_map` 與 `toml_map` 必須為 `dict`。
  - `required` 必須滿足 `type(required) is bool`（拒收 `1`、`0`、`"true"`、`None`）。
  - `deprecated_aliases` 若非 `None`，必須為 `list`/`tuple`/`set`/`frozenset`（拒收 `str`、`bytes`、`dict`），且每個元素皆為非空 `str`（先驗證型別再查詢 `env_map`，防止 unhashable 元素觸發 `TypeError`）。
- **解析順序與空值語意（修復 `#155`）**：
  1. 正規化環境變數名稱：`canonical_env = f"ZHIYI_{cleaned_key.upper()}"`。
  2. 收集 `deprecated_aliases` 警告：僅當 alias 存在於 `env_map` 且值經 `_extract_value` 判定為非空時，記錄 `"Deprecated env var <ALIAS> ignored; use <CANONICAL_ENV>"`，並以 `sorted(set(warnings))` 去重與排序，避免重複傳入相同別名產生重複警告。**絕不靜默採用棄用別名的值**，即使 `canonical_env` 與 `toml_map` 皆缺席。
  3. 透過 `_make_setting_result` 統一組裝 5 鍵回傳 dict（`ok`、`value`、`source`、`warnings`、`error`）：
     - `env_map[canonical_env]` 非空 → `_make_setting_result(True, env_val, "env", warnings)`
     - `toml_map[cleaned_key]` 非空 → `_make_setting_result(True, toml_val, "toml", warnings)`（注意：`toml_map` 中合法的 `False` 或 `0` 屬有效設定值，不得誤判為未設定）
     - 兩處皆未設定且 `required is True` → `_make_setting_result(False, None, "missing", warnings, err)`
     - 兩處皆未設定且 `required is False` → `_make_setting_result(True, None, "unset", warnings)`

### SPEC-2：`detect_personal_paths(config_map)`
- **輸入驗證**：`config_map` 非 `dict` 拋 `ValueError`。
- **遞迴掃描與輸出**：
  - 遞迴走訪巢狀 `dict` 與 `list`；對每個 `type(node) is str` 的葉節點呼叫 `_match_personal_path(node)`：
    1. **Windows 路徑優先檢查（大小寫無關且相容正／反斜線）**：先檢查 `"c:/users/" in value.replace("\\", "/").lower()`；命中即回傳 `"Windows personal home path"`，避免 `c:\users\bob` 繞過偵測，也避免 `C:/Users/bob/project` 被誤分類為 macOS 路徑。
    2. **其餘規則精確比對**：依序比對 `PERSONAL_PATH_RULES`（`"/Users/"` 維持區分大小寫以免誤報 `/api/users/123` 等 URL、`"/home/"`、`"~/llama-build"`、`"SCHEDULE-"`）。
  - 路徑鍵格式：根層 `dict` 鍵為 `str(k)`，子層 `dict` 為 `f"{prefix}.{k}"`，`list` 元素為 `f"{prefix}[{idx}]"`。
  - 非 `str`/`dict`/`list` 葉值（如 `int`、`bool`、`None`、`set`）安全略過，不觸發 `TypeError`。
  - 回傳依 `(item["path"], item["reason"], item["value"])` 排序的清單，每筆為 `{"path": str, "value": str, "reason": str}`。

### SPEC-3：`evaluate_sandbox_policy(platform_name, capabilities)`
- **輸入驗證**：
  - `platform_name` 經 `_validate_choice(..., SUPPORTED_PLATFORMS, "platform_name")` 檢查（支援前後空白與大小寫，正規化為小寫）；非字串、空白、unhashable 或不在集合內皆拋 `ValueError`。
  - `capabilities` 非 `dict` 拋 `ValueError`。
- **評估規則**：
  - `tier = "tier2"`（若 `platform == "windows"`）否則 `"tier1"`。
  - 透過 `_find_missing_bool_caps` 檢查 6 項必要能力；任何缺鍵或值 `is not True`（嚴格拒收 `1`、`"yes"`、`[True]`、`False`、`None`）皆列入排序後的 `missing_capabilities`。
  - `allowed = (tier == "tier1") and (len(missing_capabilities) == 0)`；`fail_closed = not allowed`。
  - `reason`：若 `allowed` 為 `True` 則 `""`；否則由 `_build_sandbox_denial_reason` 產生非空原因（Windows Tier-2 即使 6 項全 `True` 亦必須 `allowed=False, fail_closed=True` 且附非空 `reason`）。
- **回傳鍵**：`{"platform", "tier", "allowed", "fail_closed", "missing_capabilities", "reason"}`。

### SPEC-4：`select_memory_limit_strategy(platform_name, step_lang, cgroup_available)`
- **輸入驗證**：
  - `platform_name` 經 `_validate_choice(..., SUPPORTED_PLATFORMS, "platform_name")`。
  - `step_lang` 經 `_validate_choice(..., SUPPORTED_STEP_LANGS, "step_lang")`。
  - `cgroup_available` 必須滿足 `type(cgroup_available) is bool`（拒收 `1`、`0`、`"true"`、`None`）。
- **策略分派（修復 `#152`）**：
  - `"windows"` → `{"strategy": "unsupported", "warning": "Tier-2 native Windows has no Layer-B memory cap"}`
  - `"darwin"` → `{"strategy": "rss_watchdog", "warning": ""}`
  - `"linux"` / `"wsl2"`：
    - `cgroup_available is True` → `{"strategy": "cgroup_memory_max", "warning": ""}`
    - `cgroup_available is False` 且 `step_lang == "typescript"` → `{"strategy": "rss_watchdog", "warning": "Skipped prlimit --as for Node/V8 Wasm virtual address space"}`（**絕不回傳 `prlimit_as`**）
    - 其餘語言 → `{"strategy": "prlimit_as", "warning": ""}`

### SPEC-5：`check_builder_cli_isolation(backend_caps)`
- **輸入驗證**：`backend_caps` 非 `dict` 拋 `ValueError`。
- **評估規則**：
  - 檢查 4 項必要旗標 `("tools_disabled", "empty_workdir", "single_turn_stdio", "no_auto_retry")`。
  - 缺任 1 旗標或值 `is not True`（嚴格拒收 `1`、`"true"`、`False`、`None`）即列入排序後的 `missing`。
  - 回傳 `{"allowed": len(missing) == 0, "fail_closed": len(missing) > 0, "missing": missing}`。

---

## 4. Python 型別陷阱與防禦檢查表

1. **嚴格布林檢查（`type(v) is bool` / `v is True`）**：
   - `required` 與 `cgroup_available` 一律用 `type(v) is not bool` 拒收 `1`/`0`。
   - 能力旗標一律用 `caps.get(cap) is not True` 拒收 `1`、`"yes"`、`[True]`。
   - `key`、`platform_name`、`step_lang` 一律用 `type(v) is not str` 拒收 `True`/`False`。
2. **Unhashable 值安全**：
   - 在任何 `in SUPPORTED_*` 或 `in env_map` 查詢前，必先確認鍵值為 `str`；因此傳入 `["linux"]`、`{"a": 1}` 等 unhashable 參數時穩定拋出 `ValueError`，絕不外洩 `TypeError`。
3. **空白字串視為未設定**：
   - `""`、`"   "`、`"\t\n"` 經 `str.strip()` 後視同未設定，確保 `#155` `SAMPLE_DIR=""` 不會阻斷 fallback 或被當作有效路徑。
4. **棄用別名零靜默採用與去重**：
   - `deprecated_aliases` 僅供偵測與產生警告（經 `sorted(set(...))` 去重），絕不參與值解析。
5. **輸入不可變性（Purity）**：
   - 所有函式皆不修改呼叫端傳入的 `dict`/`list`/`set`。
