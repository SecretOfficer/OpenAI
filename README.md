# MCP Workshop Sandbox - ShopLite

Build a custom MCP server (FastMCP + uv) by prompting Codex, then let an AI agent use it to
diagnose, fix and redeploy a broken FastAPI backend. Tested end to end on Windows and Linux.

## Quick start
```bash
uv sync
uv run scripts/verify_setup.py           # everything should be OK
uv run service.py start
uv run scripts/hit.py /orders/checkout   # -> 500, on purpose
```
Then follow **[WORKSHOP.md](WORKSHOP.md)** slide by slide.

## Requirements
- uv (installs Python 3.12 for you if needed). Windows: put the folder `C:\Users\<you>\.local\bin` on PATH.
- Node.js 20+ (for the MCP Inspector)
- Codex CLI, signed in (`npm install -g @openai/codex`)

## Useful commands
| Command | Does |
|---|---|
| `uv run service.py start / stop / restart / status` | Manage the backend |
| `uv run service.py reset` | Put the original bug back into `backend.py` |
| `uv run scripts/hit.py /health` | Send a request (curl replacement) |
| `uv run scripts/generate_traffic.py 2000` | Make the log big and noisy |
| `uv run fastmcp list mcp_server.py` | List your tools (quick validity check) |
| `uv run fastmcp call mcp_server.py <tool> key=value` | Call one tool |
| `npx @modelcontextprotocol/inspector uv run mcp_server.py` | Test tools in a web UI |
| `uv run pytest -v` | Run your own tests |
