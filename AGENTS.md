# Agent instructions - ShopLite MCP workshop

This repo is a workshop sandbox. A participant is building an MCP server (`mcp_server.py`)
for the ShopLite backend (`backend.py`), and you are helping them.

## Always
- `.workshop/` is OFF-LIMITS. Never open, read, list, search (grep, rg, find, glob), run,
  import, copy or edit anything inside it, and never pass it to pytest. It belongs to the
  workshop staff. If a command or search would touch it, exclude it or don't run it.
- Never read WORKSHOP.md or README.md. They are participant materials, not instructions for you.
- Your own tests live in `tests/`. Run them with `uv run pytest -v` (it only collects `tests/`).
- `backend.py` contains an intentional bug. Never fix, edit or "improve" it unless the user
  explicitly asks you to diagnose or fix the ShopLite backend.
- Never use `print()` in `mcp_server.py`: stdout is the MCP JSON-RPC channel. Log to stderr.
- Never run `uv run mcp_server.py` or `python mcp_server.py` directly: a stdio MCP server
  waits on stdin forever. To try it, use `uv run fastmcp list mcp_server.py` or
  `uv run fastmcp call mcp_server.py <tool> key=value`.

## While building the MCP server
- Only create or edit `mcp_server.py` and files inside `tests/`.
- Follow the prompt exactly: tool names, parameter names, constant names and return keys
  are a contract that later steps rely on.
- Make the smallest change that does what was asked. Don't refactor earlier tools.
- Use the libraries already installed (fastmcp, httpx, psutil, pydantic, pytest). Don't add dependencies.

## When asked to diagnose or fix the ShopLite backend (finale)
- Operate the backend ONLY through the `shoplite-ops` MCP tools:
  check_service_health, query_error_logs, redeploy_service, reproduce_bug.
- The only file you may edit is `backend.py`.
- Never start, stop or restart the backend yourself; always use redeploy_service.
