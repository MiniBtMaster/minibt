# 5-minute quick start: connect minibt desk to an AI agent (MCP / CLI)

minibt desk exposes explicit tools instead of hidden actions: an in-app **PI
assistant**, a **stdio MCP server**, a **CLI**, and a VS Code extension.

## 1. Generate an MCP client config

```bash
pip install minibt
python -m minibt.desk.mcp --config
```

This writes a ready-to-use MCP client configuration to `~/.minibt/ai/mcp.json`
for MCP-capable clients (Claude Desktop, Cursor, pi CLI, etc.). It looks like:

```json
{
  "mcpServers": {
    "minibt-desk": {
      "command": "C:\\path\\to\\python.exe",
      "args": ["-m", "minibt.desk.mcp"],
      "env": { "MINIBT_DESK_MCP": "1" }
    }
  }
}
```

Copy/merge the `minibt-desk` entry into your client's MCP config and restart
the client.

### Client-specific configs

```bash
# Claude Desktop (~/.../Claude/claude_desktop_config.json, mcpServers format)
python -m minibt.desk.mcp --config --client claude

# Cursor (~/.cursor/mcp.json, mcpServers format)
python -m minibt.desk.mcp --config --client cursor

# VS Code workspace (.vscode/mcp.json, servers + type: stdio format)
python -m minibt.desk.mcp --config --client vscode

# Custom output path / toolset
python -m minibt.desk.mcp --config --client cursor --out ./mcp.json --toolset all
```

Explicit `--client` configs default to the lightweight **core** toolset
(`MINIBT_MCP_TOOLS=core`, ~37 tools) so chat clients are not flooded with every
schema. Pass `--toolset all` for the full tool list, or a comma-separated list
of tool names. Existing entries in the target config file are merged.

## 2. Run the MCP server against an offscreen desk

```bash
python -m minibt.desk.mcp --embedded
```

`--embedded` starts an offscreen desk for the MCP session, so the client can
list and call desk tools without opening a window.

Manual protocol check (no client needed):

```bash
echo {"jsonrpc":"2.0","id":1,"method":"tools/list"} | python -m minibt.desk.mcp
```

## 3. Script a running desk with the CLI

Start a desk with an HTTP entry point:

```bash
minibt desk --offline --browser --port 8765
# or headless:
python -m minibt.desk.headless --port 8765 --offline --no-trading
```

Generate an API token in the desk's ops page, then in another terminal:

```bash
set MINIBT_DESK_TOKEN=your-token-here        # PowerShell: $env:MINIBT_DESK_TOKEN="..."
python -m minibt.desk.cli status
python -m minibt.desk.cli doctor
python -m minibt.desk.cli tasks
python -m minibt.desk.cli run "briefing"
```

The CLI is standard-library only and requires no extra dependencies.

## 4. Use the in-app assistant

In the desktop app, open the **PI assistant** panel and ask questions about the
current chart or backtest, e.g. “Explain the main source of drawdown in this
backtest.” Tool cards show which desk commands the agent called.

## Security notes / trust boundary

- Keep the desk bound to `127.0.0.1`; do not expose it to untrusted networks.
- Treat API tokens like passwords; never commit them.
- MCP tools are explicit/auditable; state-changing or trading tools require
  confirmation (`need_confirm`) and are written to `~/.minibt/ai/audit.jsonl`.
- Live trading needs explicit confirmation and is never automatic.
- Review third-party strategies/scripts before running them.
- Prefer `--client ...` default **core** toolset; only expand to `all` when a
  workflow truly needs it.
- Never point `MINIBT_DESK_MCP` clients at a remote desk or a public tunnel.

## More

- VS Code extension: `MiniBtMaster.minibt-charts` (VS Marketplace / Open VSX)
- CLI reference: `python -m minibt.desk.cli --help`
- Chinese docs: <https://www.minibt.cn>
