# 快速上手

> [English](quickstart.md) | **繁體中文**

## 快速上手（全雲端，不需 GPU）

需要 Python ≥ 3.11。沙箱建置（KP3/KP4）需要 Linux 或 WSL2，並安裝 `bwrap`；其餘功能在 macOS 和 Windows 上也能執行。

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install zhiyi
zhiyi lang zh-TW                            # 切換為繁體中文

zhiyi setup --preset claude-cli --gate on   # 寫入 ~/.config/zhiyi/zhiyi.toml，並建立 ~/.local/share/zhiyi
zhiyi models                                # 看每個角色用哪個模型，以及可用預設
zhiyi doctor                                # 檢查環境
```

從原始碼安裝（貢獻者）：`git clone https://github.com/Kai-Li-Solo-Dev/Zhiyi.git zhiyi && cd zhiyi && pip install -e ".[dev]"`。

全雲端預設：`claude-cli`、`codex-cli`、`gemini-cli`（不需 API Key）、`deepseek`、`openai --model <模型名>`、
`gemini --model <模型名>`、`xai --model <模型名>`、`openrouter --model <vendor/model>`、`ollama --model <模型名>`、
`custom --url <網址> --model <模型名>`。選 API 預設時會告訴你要 export 哪個 key（例如 `XAI_API_KEY`、
`GEMINI_API_KEY`、`DEEPSEEK_API_KEY`）。加 `--slot all` 連 `gate` 一起設，加 `--slot builder` 只換一個角色；
也可以一行讓每個角色用不同家：
`zhiyi models use architect=deepseek builder=ollama:<模型名> auditor=gemini-cli gate=claude-cli`。

<details>
<summary>從套件重構（#15）之前的版本升級</summary>

1. 重新安裝，讓新的 `zhiyi` 進入點生效：`pip install -e ".[dev]"`。
2. 每個產品各跑一次 `zhiyi init-product <repo>`：它會把產品的 Git hook 改指向新的 guard（`zhiyi doctor` 會標出仍指向不存在檔案的 hook）。
3. 如果有 MCP 用戶端是用路徑執行 Zhiyi 的 server（`tools/cli/server.py`），請改成 `<你的 venv>/bin/python -m zhiyi.cli.server`。

</details>

建立第一個單元：

```bash
zhiyi init-product ./my-app             # structure_map.md、acceptance.json、AGENTS.md、Git 防護
zhiyi init-unit    ./my-app/units/core_unit

zhiyi check-prep   ./my-app/units/core_unit   # KP1
zhiyi architect    ./my-app/units/core_unit
zhiyi check-design ./my-app/units/core_unit   # KP2a
zhiyi audit        ./my-app/units/core_unit   # KP2b
zhiyi build-unit   ./my-app/units/core_unit   # KP3
zhiyi build        ./my-app/units/core_unit   # KP4

zhiyi cost ./my-app                     # 從 usage.jsonl 統計 token 與美元成本
```

實際使用時，你把 [`structure-map`](../skills/structure-map/SKILL.zh-TW.md) skill 交給你的代理（`zhiyi skill structure-map` 會印出全文；`zhiyi skill` 列出所有 skill 與範本），讓它去跑這些指令。你的工作是上面那部分：和它爭論結構圖、留意訊號、在它走偏時喊停。可以開著 `zhiyi board` 隨時看每個單元的狀態。

## 測試

```bash
pytest -q tests/
```
