# Harness 地圖

> [English](harness-map.md) | **繁體中文**

`zhiyi/` 套件裡每個檔案一行：做什麼、誰在用、狀態。產品程式碼可以丟，**harness 不能丟**，所以這份地圖是要讓人讀懂的。

「被誰使用」是靜態掃描 import 和腳本檔名的結果。套件重構（[#15](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/15)）已完成：`tools/` 和 `zhiyi_entry.py` 已移除，指令是 `zhiyi`（`zhiyi.cli.main:main`，也可以用 `python -m zhiyi`），程式識別字都是英文。**舊名**欄是舊的檔名，方便讀舊文件、舊 issue 和 git 歷史。有些模組仍用舊名 import 別的模組（`from zhiyi import config as zhiyi_config`），讓每次搬移都只是純搬移。

**狀態**
- **core**：在 KP1→KP4 主要產線上
- **generated**：由 Zhiyi 自己的產線建出來；要改就從它的 spec 重建，不要手改
- **support**：CLI、設定、看板、報告
- **experimental**：不在主要路徑上的研究工具；有些在程式裡標註為「臨時」

重構時刪除：`寫_architect_dsh.py`、`寫_deepseek.py`、`重放.py`/`.json`、`dsh_*.patch.yml`（5 個）、`工人設定.json`、`工人_mcp.json`；Inkling、Flint、Bolt、Haiku 預設；dsh 和 `連做.sh` runner；六個舊的 `實驗/` 沙箱環境。

## 一個單元怎麼流過這些檔案

```
zhiyi (cli/main.py) ─► cli/server.py ─┬─ check-prep   ─► pipeline/keypoints.py ─► kp_prep.py                    (KP1)
                                      ├─ architect    ─► pipeline/architect_direct.py                           (Architect)
                                      ├─ check-design ─► pipeline/keypoints.py ─► kp_design.py / kp_precheck.py (KP2a)
                                      ├─ audit        ─► pipeline/audit_kp.py ─► kp_audit_pack.py               (KP2b)
                                      ├─ build-unit   ─► pipeline/send.sh ─► builder_direct.py ─► exam.py
                                      │                                      ─► sandbox/agent_entry.py ─► sandbox/box.py  (KP3)
                                      └─ build        ─► kp_build.py, assemble_py.py, guard/guard.py            (KP4)
```

## `zhiyi/cli/`：命令列

| 檔案 | 舊名 | 做什麼 | 被誰使用 | 狀態 |
|---|---|---|---|---|
| `cli/main.py` | `tools/cli/bin/zhiyi` | 命令列入口；`zhiyi/__main__.py` 讓 `python -m zhiyi` 可用 | console script | support |
| `cli/server.py` | `tools/cli/server.py` | 所有指令的登記表（`TOOLS`）與實作；也是 MCP server（`python -m zhiyi.cli.server`） | `cli/main.py` | core |
| `cli/fact_report.py` | `tools/cli/fact_report.py` | 把一次 Builder 執行的事實整理成報告（`zhiyi report`） | `cli/server.py` | support |

測試都在 `tests/`（中文名的已改名：`test_考` → `test_exam`、`test_關鍵點` → `test_keypoints`、`test_函式清單` → `test_function_list`、`test_已有的函式` → `test_passed_functions`、`test_看設計` → `test_design_mirror`）。

## `zhiyi/pipeline/`：四個關鍵點與各角色

| 檔案 | 舊名 | 做什麼 | 被誰使用 | 狀態 |
|---|---|---|---|---|
| `keypoints.py` | `關鍵點.py` | 四個關鍵點模組的薄門面 | `cli/server.py`、`send.sh`、`audit_kp.py`、`guard/guard.py` | core |
| `kp_prep.py` | `kp_prep.py` | KP1：讀模式、結構圖、原話、驗收，檢查施工準備 | `keypoints.py`、`kp_*`、`status_io.py` | core |
| `kp_design.py` | `kp_design.py` | KP2a：解析 `design.md`、複雜度門檻、編譯 prompt | `keypoints.py`、`kp_build.py`、`kp_precheck.py` | core |
| `kp_precheck.py` | `kp_precheck.py` | Prompt 檢查、設計放行、KP2a 空殼預檢：每個函式寫一個 `ZHIYI_STUB` 空殼交給 `exam.check` 考；規則在 `precheck_core` | `keypoints.py`、`kp_build.py`、`doctor.py` | core（#30 重建） |
| `precheck_core.py` | 新（#30） | 不分語言的預檢規則：題目檔的問題、runner 結果和空殼標記的比對 | `kp_precheck.py` | generated |
| `go_case_program.py` | `exam._go_program` | Go 考試程式：每題一個 `recover`；import 照 Go 的命名規則 | `exam.py` | generated |
| `c_case_program.py` | `exam.c_case` / `c_program` | C 考試程式：`judge1_stub_reached()`、兩種真實案例形狀，其他形狀一律 `#error` | `exam.py` | generated |
| `ts_typecheck_program.py` | 新（#30） | 給 `tsc --noEmit` 的 TypeScript 檔：每題一個字面呼叫、有型別的預期值 | `exam.py` | generated |
| `python_param_types.py` | 新（#30） | 用 `ast` 找出標了 JSON 傳不進去的型別的參數 | `kp_precheck.py` | generated |
| `kp_build.py` | `kp_build.py` | KP3/KP4：建置後複雜度對帳、是否要重建、失敗歸因 | `keypoints.py` | core |
| `case_contract_check.py` | `case_contract_check.py` | 檢查測試案例和 spec 是否一致（dict 鍵、例外格式） | `kp_precheck.py` | core |
| `architect_direct.py` | `寫_architect_direct.py` | Architect：打包上下文、直接呼叫模型兩次、寫出 `design.md` 和測試案例 | `cli/server.py` | core |
| `arch_structured.py` | `arch_structured.py` | Architect 輸出格式與 `design.md` 產生 | `architect_direct.py` | core |
| `design_patcher.py` | `design_patcher.py` | 合併局部設計更新（`architect --only`） | `architect_direct.py` | core |
| `audit_kp.py` | `audit_kp.py` | KP2b：冷審查、只讀的跨文件審查 | `cli/server.py` | core |
| `kp_audit_pack.py` | `kp_audit_pack.py` | 組審查 prompt、解析 PASS/FLAG 結果 | `audit_kp.py` | core |
| `gemma12b_zone.py` | `gemma12b_zone.py` | 按需啟動本機 Gemma 4 12B Auditor，閒置時關閉 | `audit_kp.py` | core |
| `send.sh` | `送.sh` | 把一張函式卡送給 Builder、跑測試、記錄結果 | `cli/server.py` | core（第 4 階段：→ `send.py`） |
| `builder_direct.py` | `寫_code_direct.py` | Builder：每個函式直接呼叫模型一次，再交給 `exam.py` | `send.sh` | core |
| `direct_code_pack.py` | `direct_code_pack.py` | 組 Builder 訊息、去掉程式碼圍欄、挑上游函式簽名 | `builder_direct.py`、`kp_design.py` | core |
| `exam.py` | `考.py` | 在沙箱裡拿測試案例考一個函式 | `send.sh`、`builder_direct.py`、`kp_*`、`cli/server.py` | core |
| `function_list.py` | `函式清單.py` | 鎖定單元的函式清單；擋下改名、增加、刪除，並印出那條法 | `send.sh`、`kp_*`、`cli/server.py` | core |
| `passed_functions.py` | `已有的函式.py` | 提供已通過的函式，讓新函式可以呼叫 | `send.sh`、`exam.py`、`kp_*`、`cli/server.py` | core |
| `design_mirror.py` | `看設計.py` | Architect 寫完 `design.md` 後印給它看的「鏡子」 | `cli/server.py` | core |
| `assemble_py.py` | `assemble_py.py` | 把通過的函式組成最終模組 | `cli/server.py` | core |

## `zhiyi/` 最上層：設定、狀態、建立

| 檔案 | 舊名 | 做什麼 | 被誰使用 | 狀態 |
|---|---|---|---|---|
| `config.py` | `zhiyi_config.py` | 讀 `zhiyi.toml` 和 `ZHIYI_*` 環境變數 | 很多 | support |
| `paths.py` | `zhiyi_paths.py` | 解析中英文專案檔名（英文優先） | 很多 | support |
| `command_backend.py` | `command_backend.py` | 在空暫存目錄執行訂閱制 CLI（`mode = "command"`） | `audit_kp.py`、`architect_direct.py`、`builder_direct.py`、`doctor.py` | core |
| `cost_log.py` | `cost_log.py` | Token 與成本帳本（`usage.jsonl`）和 `zhiyi cost` | `cli/server.py`、`audit_kp.py`、`*_direct.py` | support |
| `data_dir.py` | `外面.py` | 回答 harness 外面的資料夾在哪 | 很多 | core |
| `harness_status.py` | `harness_status.py` | 純邏輯：單元階段、錯誤歸屬、焦點單元 | `status_io.py` | support |
| `status_io.py` | `status_io.py` | 讀產品與單元檔案，交給 `harness_status.py` | `cli/server.py`、`board/server.py`、`doctor.py` | support |
| `doctor.py` | `zhiyi_doctor.py` | `zhiyi doctor` | `cli/server.py` | support |
| `models.py` |（新）| `zhiyi models`：看各角色用哪個模型，用預設切換 `[models.*]` | `cli/server.py` | support |
| `init_product.py` | `zhiyi_init.py` | `zhiyi init-product` / `init-unit` | `cli/server.py` | support |
| `rules.py` | `zhiyi_rules.py` | `zhiyi rules`：`zhiyi.toml` 裡的 `[guard]` 各層 | `cli/server.py` | support |

## `zhiyi/board/`

| 檔案 | 舊名 | 做什麼 | 被誰使用 | 狀態 |
|---|---|---|---|---|
| `board/server.py`、`board/board.html` | `board_server.py`、`board.html` | Zhiyi 看板的伺服器與網頁 | `cli/server.py` | support |

## `zhiyi/guard/`：產品防護與範圍

| 檔案 | 舊名 | 做什麼 | 被誰使用 | 狀態 |
|---|---|---|---|---|
| `guard/guard.py` | `tools/product_guard/guard.py` | Git 防護：依 commit 與暫存樹追蹤已接受的變更；`product-review` 和 `product-status` | `cli/server.py`、`status_io.py`、`init_product.py` | core |
| `guard/gitconfig` | `tools/product_guard/gitconfig` | Git 2.54+ 的設定式 hook 範例 | — | support |
| `guard/scope.py` | 新（#48） | `zhiyi scope` 的薄 I/O 外殼：既有專案的每個 worktree 改動邊界（allow/forbid） | `cli/server.py`、`status_io.py`、`scout/gate.py` | support |
| `guard/scope_core.py` | 新（#48） | 範圍的純邏輯：glob 比對、allow/forbid、diff 解析、訊息 | `guard/scope.py`、`guard/guard.py` | generated |

## `zhiyi/sandbox/` 與 `zhiyi/metrics/`：沙箱與測量

| 檔案 | 舊名 | 做什麼 | 被誰使用 | 狀態 |
|---|---|---|---|---|
| `sandbox/agent_entry.py` | `core/入口.py` | 沙箱化的 `execute_bash`（無網路、看不到家目錄） | `exam.py` | core *（標註「臨時」）* |
| `sandbox/box.py` | `core/箱子.py` | 建立程式實際執行的「工作箱」 | `agent_entry.py` | core *（標註「臨時」）* |
| `sandbox/box_inner.py` | `core/箱子_inner.py` | 在工作箱裡執行的那一半：載入程式、跑輸入 | `box.py` | core *（標註「臨時」）* |
| `metrics/complexity.py` | `core/簡單分數.py` | 量複雜度（ruff C901）、巢狀、行數 | `kp_*`、`cli/server.py`、`cli/fact_report.py` | core |
| `metrics/strip_comments.py` | `core/拿掉註解.py` | 只拿掉 `#` 註解，其他不動 | `complexity.py`、`plan_check.py` | core |
| `metrics/plan_check.py`、`metrics/method_library/` | `plan_check.py`、`方法庫/` | 檢查函式有沒有照已知的寫法模式 | `cli/fact_report.py`、`sandbox/agent_entry.py` | experimental |
| `metrics/question_trace.py` | `core/問句落點.py` | 統計本機模型自問句提到 prompt 的哪些字 | `cli/fact_report.py` | experimental |

## `zhiyi/scout/`：Scout、Compressor、Gate

| 檔案 | 舊名 | 做什麼 | 被誰使用 | 狀態 |
|---|---|---|---|---|
| `scout/scout.py` | `tools/scout_bench/scout.py` | `zhiyi scout`：本機探路，找出和問題相關的程式位置 | `cli/server.py` | support |
| `scout/compressor.py` | `compressor.py` | `zhiyi compress`：從 AST 熱點產生 ≤3 KB 交接卡 | `cli/server.py` | support |
| `scout/gate.py` | `gate.py` | `zhiyi gate`：過濾大型失敗日誌、初審 diff | `cli/server.py` | support |
| `scout/prompt.py`、`cases.py`、`run_bench.py`、`gate_bench.py` | 同名 | Scout/Gate 的 prompt 與盲測 | `scout.py`、`gate.py` | experimental |

## 已知待處理

- `sandbox/box.run_full()` 和 `box_inner.py` 目前產線沒有呼叫（`agent_entry.py` 只借用 `box.py` 的 `SECRET`、`hide_args`）。確認後可刪。
- `send.sh`、`gemma12b_zone.py`、`scout.py` 的 llama-server 預設路徑仍是作者的編譯資料夾名稱（`~/llama-build/inkling-2card/...`），可用 `ZHIYI_LLAMA_BIN` 或 `zhiyi.toml` 覆寫；之後改成單純的設定值。
- `send.sh` 保留作者自用的 GPU 使用表（`ZHIYI_SCHEDULE_FILE`），檔案不存在就略過。
- `data_dir.py` 仍會讀重構前留下的 `tools/judge1/core/外面.json`。
- `experimental` 的模組暫時保留，要不要留還沒決定。
