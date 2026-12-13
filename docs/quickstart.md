# Quickstart

> **English** | [繁體中文](quickstart.zh-TW.md)

## Quickstart (Cloud Only, No GPU)

Requires Python ≥ 3.11. The sandboxed build (KP3/KP4) needs Linux or WSL2 with `bwrap`; everything else also runs on macOS and Windows.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install zhiyi

zhiyi setup --preset claude-cli --gate on   # writes ~/.config/zhiyi/zhiyi.toml and creates ~/.local/share/zhiyi
zhiyi models                                # which model each role uses, and the presets
zhiyi doctor                                # check your setup
```

From source (contributors): `git clone https://github.com/Kai-Li-Solo-Dev/Zhiyi.git zhiyi && cd zhiyi && pip install -e ".[dev]"`.

All-cloud presets: `claude-cli`, `codex-cli`, `gemini-cli` (no API key), `deepseek`, `openai --model <name>`,
`gemini --model <name>`, `xai --model <name>`, `openrouter --model <vendor/model>`, `ollama --model <name>`,
`custom --url <url> --model <name>`. An API preset tells you which key to export (e.g. `XAI_API_KEY`,
`GEMINI_API_KEY`, `DEEPSEEK_API_KEY`). Add `--slot all` to include `gate`, `--slot builder` to change one role only,
or give each role its own provider in one line:
`zhiyi models use architect=deepseek builder=ollama:<model> auditor=gemini-cli gate=claude-cli`.

<details>
<summary>Upgrading from a checkout before the package refactor (#15)</summary>

1. Re-install so the new `zhiyi` entry point is registered: `pip install -e ".[dev]"`.
2. Re-run `zhiyi init-product <repo>` once per product: it repoints each product's Git hook at the new guard (`zhiyi doctor` flags any hook that still points at a missing file).
3. If an MCP client runs Zhiyi's server by path (`tools/cli/server.py`), change it to `<your venv>/bin/python -m zhiyi.cli.server`.

</details>

Build your first unit:

```bash
zhiyi init-product ./my-app             # structure_map.md, acceptance.json, AGENTS.md, Git guard
zhiyi init-unit    ./my-app/units/core_unit

zhiyi check-prep   ./my-app/units/core_unit   # KP1
zhiyi architect    ./my-app/units/core_unit
zhiyi check-design ./my-app/units/core_unit   # KP2a
zhiyi audit        ./my-app/units/core_unit   # KP2b
zhiyi build-unit   ./my-app/units/core_unit   # KP3
zhiyi build        ./my-app/units/core_unit   # KP4

zhiyi cost ./my-app                     # token + USD totals from usage.jsonl
```

In practice you give your agent the [`structure-map`](../skills/structure-map/SKILL.md) skill (`zhiyi skill structure-map` prints it; `zhiyi skill` lists all skills and templates) and let it run these commands. Your job is the part above: argue about the map, watch the signals, and stop the agent when it drifts. Use `zhiyi board` to keep an eye on every unit while it runs.

## Tests

```bash
pytest -q tests/
```
