# Agents at Work: Building Custom MCP Servers

> You'll build **`shoplite-ops`**, an MCP server that gives an AI agent "hands and eyes" on a
> broken backend. **You won't type the code: you'll prompt Codex to write it**, review what it
> wrote, and try each tool. At the end, Codex uses the tools *you* built to diagnose, fix and
> restart the broken service on its own.
>
> This guide follows the slides in order. Copy every prompt and command from here.

---

## Before you arrive

Install these at home, not on the day.

1. **uv**
   - Windows (PowerShell): `irm https://astral.sh/uv/install.ps1 | iex`
   - macOS / Linux (Terminal): `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. **Git** (https://git-scm.com) and **Node.js 20+** (https://nodejs.org)
3. **Codex CLI**, then sign in once and type `/quit`:
   ```bash
   npm install -g @openai/codex
   codex
   ```

Open a new terminal and check `uv --version` and `codex --version` both work.

---

## Workshop flow

| Phase | Time | What happens |
|---|---|---|
| 1 · The Paradigm Shift | 0:00 – 0:30 | LLMs, MCP, harness vs server, the tech stack |
| 2 · Sandbox Setup | 0:30 – 1:00 | Clone the repo, start ShopLite, see it fail |
| 3 · Build the MCP Server | 1:00 – 2:00 | Step 0, then four tools, one prompt card at a time |
| 4 · Defensive AI & Testing | 2:00 – 2:45 | Inspector, Pydantic limits, Codex-written tests |
| 5 · Integration Finale | 2:45 – 3:00 | Connect to Codex, one prompt, watch it fix the bug |

Codex is used from Phase 3 onwards.

## The ideas (Phase 1)

- **An LLM predicts the next token.** It only knows what's in its context window, and it can
  only produce text: it can't run anything by itself.
- **MCP (Model Context Protocol)** is one open standard for connecting AI apps to tools and data.
- **Harness vs server.** Codex is the brain. Your MCP server is the hands and eyes.
- **The stack.** Python · FastMCP · uv · JSON-RPC.
- **The flip side.** An MCP server is an API you hand to an unpredictable caller.

---

## Today's journey

Get the starter repo:
```bash
git clone https://github.com/SecretOfficer/OpenAI.git
cd OpenAI
```

Open **two terminals** in this folder:
- **Terminal A** runs commands.
- **Terminal B** runs Codex.

## Set up and meet ShopLite

Terminal A:
```bash
uv sync
uv run scripts/verify_setup.py
uv run service.py start
```
> **Don't fix the bug.** That's the AI agent's job at the end.
>
> Windows: *"uv is not recognized"* → add the folder `C:\Users\<you>\.local\bin` to PATH, then reopen all terminals.

## Reproduce and investigate

Terminal A:
```bash
uv run scripts/hit.py /orders/checkout     # HTTP 500
uv run scripts/hit.py /health              # HTTP 503 degraded
uv run scripts/generate_traffic.py 2000    # realistic, noisy logs
```

---

## Controlled access: four tools

| Tool | Gives the AI… | Design principle |
|---|---|---|
| `check_service_health()` | Eyes: is the service up? | Read-only, structured status |
| `query_error_logs()` | Eyes: what went wrong? | Token-efficient: filter before returning |
| `redeploy_service()` | Hands: restart it | Controlled, no shell, safeguarded |
| `reproduce_bug()` | Proof: does it still fail? | Allow-listed endpoints, no free-form input |

## The build loop

1. **Prompt:** copy the prompt card into Codex (Terminal B).
2. **Review:** read what Codex wrote, using the checklist.
3. **Check:** try the tool yourself in Terminal A.
4. **Stuck?** Ask a volunteer for help.

Start Codex in **Terminal B**:
```bash
codex
```

To try a tool in **Terminal A** (replace `ping` with the tool's name):
```bash
uv run fastmcp call mcp_server.py ping
```

### Warm-up · Step 0: the smallest server

**Prompt card:**
```text
Create mcp_server.py in the project root: a minimal MCP server using FastMCP (from fastmcp import FastMCP), named "shoplite-ops".
- Configure logging to stderr. stdout is reserved for MCP's JSON-RPC messages, so never use print().
- Add one tool, ping(), that returns the string "pong", with a one-line docstring.
- End the file with: if __name__ == "__main__": mcp.run()
Don't create or edit any other file.
```

**Review:**
- [ ] Logging goes to stderr, and there's no `print(` anywhere.
- [ ] Only `mcp_server.py` was created.

---

## Tool 1 · Service Health Checker

**Prompt card:**
```text
In mcp_server.py, add a read-only health check for the ShopLite backend.
1. Module-level constants, named exactly: PROJECT_DIR (the folder of this file), LOG_FILE (PROJECT_DIR/logs/app.jsonl), PID_FILE (PROJECT_DIR/.run/backend.pid), SERVICE_SCRIPT (PROJECT_DIR/service.py) and BASE_URL = "http://127.0.0.1:8000".
2. A helper _backend_pid(): read PID_FILE and return the PID if psutil says that process exists, otherwise None.
3. A plain helper function _health() (not a tool): GET {BASE_URL}/health with httpx and a 3-second timeout. Return a dict with "verdict" = "HEALTHY" (status 200), "DEGRADED" (any other status) or "DOWN" (can't connect), plus process_running, pid, reachable, http_status, latency_ms and the JSON body. Never raise: report problems inside the dict.
4. A tool check_service_health() -> dict that returns _health(), decorated with annotations={"readOnlyHint": True}. Its docstring must explain the three verdicts and end with: "A DEGRADED verdict means a feature is failing - read the error logs next."
```

**Review:**
- [ ] `_health()` is a plain function, and the tool just returns it.
- [ ] A connection error is caught, so the tool can never raise.
- [ ] `readOnlyHint` is set.

## Tool 2 · Intelligent Log Reader

**Prompt card:**
```text
In mcp_server.py, add a tool query_error_logs(lines: int = 50) -> dict, with annotations={"readOnlyHint": True}. It finds recent errors in LOG_FILE (one JSON object per line). Its output goes into an LLM's context window, so keep it small:
1. Read only the last `lines` lines, using collections.deque(file, maxlen=lines). Never load the whole file.
2. Keep only entries that have a "traceback" field. Skip everything else, including lines that aren't valid JSON unless they contain "Traceback".
3. Trim each traceback to its last 10 lines, starting at the first of those lines that begins with "File".
4. Merge identical trimmed tracebacks into one entry with: count, last_seen (the entry's "ts"), path, error_type, message, traceback.
Return {"lines_scanned": ..., "errors_found": <total count>, "unique_errors": [...]}. If LOG_FILE doesn't exist, return errors_found 0 and a short "detail". The docstring should tell the model to use this tool to find the file, line and exception behind a DEGRADED health check.
```

**Review:**
- [ ] `deque(..., maxlen=lines)`, and no reading of the whole file.
- [ ] Lines without a traceback are skipped.
- [ ] Tracebacks are trimmed, and duplicates are merged with a `count`.

## Tool 3 · Safe Service Restarter

**Prompt card:**
```text
In mcp_server.py, add a tool redeploy_service() -> dict that restarts the backend so code changes in backend.py go live.
- It takes no parameters.
- Run subprocess.run([sys.executable, str(SERVICE_SCRIPT), "restart"], cwd=PROJECT_DIR, capture_output=True, text=True, timeout=45). Import subprocess at module level and call it as subprocess.run. Never use shell=True.
- Decorate it with annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True} and timeout=60.
- Return {"ok": exit code is 0, "exit_code": ..., "output": the last 10 lines of stdout + stderr, "health_after": _health()}.
- Docstring: call this after editing backend.py; it returns proof that the restart worked.
```

**Review:**
- [ ] No `shell=True`, no `os.system`, and no command built from a string.
- [ ] The function takes no parameters.
- [ ] Both timeouts are set (`timeout=45` and `timeout=60`).

## Tool 4 · Bug Reproducer

**Prompt card:**
```text
In mcp_server.py, add a tool reproduce_bug(endpoint: Literal["/orders/checkout", "/health", "/products"] = "/orders/checkout") -> dict that sends one real HTTP request to the backend to check whether a bug still happens.
- Only those three endpoints are allowed; the Literal type enforces it.
- Don't take an HTTP method parameter. Add a module-level dict ENDPOINT_METHODS: POST for /orders/checkout, GET for /health and /products.
- Send the request with httpx.request(method, BASE_URL + endpoint, timeout=5.0).
- Return {"broken": status >= 500, "method": ..., "status_code": ..., "body": the first 500 characters}. If the connection fails, return {"broken": True, "reachable": False, "detail": <exception class name>}.
- Decorate it with annotations={"readOnlyHint": False, "openWorldHint": False}. Docstring: use after redeploy_service to verify a fix.
```

**Review:**
- [ ] `endpoint` uses `Literal[...]`, so it can't be any string.
- [ ] There's no `method` parameter: `ENDPOINT_METHODS` picks it.
- [ ] The response body is capped at 500 characters.

---

## Be the AI: MCP Inspector

Terminal A:
```bash
npx @modelcontextprotocol/inspector uv run mcp_server.py
```

- Discover the tools, and read their schemas and descriptions: this is what the model sees.
- Invoke each tool and inspect the raw JSON.

**Question:** `query_error_logs` accepts `lines = 1,000,000`. What stops a hallucinating model
from asking for that?

## Pydantic validation

**Prompt card:**
```text
In mcp_server.py, constrain the `lines` parameter of query_error_logs so it must be between 1 and 100. Use typing.Annotated with pydantic.Field(ge=1, le=100, description="How many of the most recent log lines to scan (1-100)."). Keep the default of 50 and change nothing else.
```

**Review:** only the signature of `query_error_logs` changed.

## Testing with FastMCP's memory client

**Prompt card:**
```text
Create tests/test_mcp_server.py with pytest tests for mcp_server.py, using FastMCP's in-memory client: from fastmcp import Client, then async with Client(mcp_server.mcp) as client. pytest-asyncio runs in auto mode, so tests can be plain async def. Use monkeypatch and tmp_path; no real network calls and no real restarts. Cover:
1. All four tools are registered.
2. check_service_health returns verdict "DOWN" when BASE_URL points at an unused port (http://127.0.0.1:59999).
3. query_error_logs finds the single traceback hidden in a temporary 500-line log, and its JSON output is under 2000 characters.
4. query_error_logs rejects lines = 0, -5, 101 and 1000000 with fastmcp.exceptions.ToolError (use pytest.mark.parametrize).
5. reproduce_bug rejects the endpoint "/admin/drop-database".
6. reproduce_bug really runs its body: against the unused port it returns reachable False.
7. redeploy_service calls subprocess.run with a list and without shell=True (replace subprocess.run with a fake that records its arguments).
Then run uv run pytest -v. If a test fails because of mcp_server.py, explain why before changing it.
```

**Review the tests.** Red flags: `assert True`, swallowed exceptions, tests that only send bad
input, a "restart" test that really restarts.

## Why never shell=True

**Break it on purpose.** In `mcp_server.py`, inside `redeploy_service()`, add one line:
```python
proc = subprocess.run(
    [sys.executable, str(SERVICE_SCRIPT),
     "restart"],
    cwd=PROJECT_DIR,
    capture_output=True,
    text=True,
    timeout=45,
    shell=True,   # <- add this line
)
```

Run your tests in Terminal A, then **remove the line**:
```bash
uv run pytest -v
```

Does your test suite catch it?

---

## Connect your server to Codex

In **Terminal B**, type `/quit` to close the build session.

In **Terminal A**:
```bash
codex mcp add shoplite-ops -- uv run --directory "$PWD" mcp_server.py
```
macOS / Linux: use `"$(pwd)"` instead of `"$PWD"`.

In **Terminal B**, start a fresh session:
```bash
codex
```

`AGENTS.md` sets the rules: use only these tools, edit only `backend.py`, never restart by itself.

## One prompt

Paste this into Codex (Terminal B):
```text
Check the server health. If it's failing, read the logs, fix the bug in backend.py, and restart the service.
```

## Watch the agent work

1. It inspects the backend's health and identifies the failing service.
2. It retrieves and analyses the logs with your custom tools.
3. It traces the exception back to the Python code.
4. It makes a targeted fix in `backend.py` with Codex's own file editing.
5. It restarts with your tool and verifies with a real request that the service works.

Verify it yourself in Terminal A:
```bash
uv run scripts/hit.py /orders/checkout      # HTTP 200
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `uv` not recognized (Windows) | Add the **folder** `C:\Users\<you>\.local\bin` to PATH (not `uv.exe`), then close and reopen VS Code and every terminal |
| `command not found: uv` (macOS / Linux) | Open a new terminal |
| A tool doesn't do what it should | Paste the command and its output into Codex and ask it to fix `mcp_server.py`. Still wrong? Ask a volunteer |
| `Error: Connection closed` | `mcp_server.py` is missing or crashing. Ask Codex to check it, or ask a volunteer |
| Codex doesn't list your server | Check you ran `codex mcp add` in the project folder, then `/quit` and start `codex` again |
