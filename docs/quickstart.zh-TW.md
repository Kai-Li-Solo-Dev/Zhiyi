# 快速開始與 CLI 契約（v0.2.0）

> [English](quickstart.md) | **繁體中文**

## 安裝

```bash
pip install zhiyi
# 或從源碼安裝：
pip install -e .
```

僅需 Python `>= 3.11`，核心與 CLI 零第三方依賴。

## CLI 完整流程（KP1 → KP4）

```bash
# 0. 初始化工作區、檢視設定與探測環境
zhiyi setup
zhiyi doctor --json
zhiyi config show
zhiyi config set harness.preset guided

# 1. KP1：檢查規格與驗收契約
zhiyi check-prep --unit url_guard
zhiyi decide DEC-01 confirm --reason "Preserve URL path case"

# 2. KP2a & KP2b：驗證鎖定設計與同步查核審查報告引文
zhiyi design --unit url_guard
zhiyi audit --unit url_guard --mode unit

# 3. KP3：於沙箱執行單元考試＋複雜度閘門＋封裝 .build_manifest.json
zhiyi build --unit url_guard

# 4. KP4：綜合驗證、狀態總覽與唯讀 HTML 看板
zhiyi verify --preset guided
zhiyi verify --preset strict
zhiyi status
zhiyi board --output .zhiyi/board.html
```

## 標準退出碼與 MCP

- `0`：通過（或在 `guided` 下為 `warn`）
- `1`：閘門阻斷
- `2`：用法或契約錯誤
- `3`：系統、環境、設定檔損壞或沙箱錯誤

啟動 MCP Server（與 CLI 共用同一註冊表）：

```bash
zhiyi mcp
```
