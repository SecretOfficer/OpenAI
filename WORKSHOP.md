# Agents at Work: Building Custom MCP Servers

> You'll build **`shoplite-ops`**, an MCP server that gives an AI agent "hands and eyes" on a
> broken backend. **You won't type the code: you'll prompt Codex to write it**, review what it
> wrote, and prove it works by trying each tool and writing your own tests. At the end, Codex uses the tools *you*
> specified to diagnose, fix and restart the broken service on its own.
>
> This guide follows the slides in order. Copy every prompt and command from here.

```
Codex CLI  (the brain: model + agent loop)
   │  JSON-RPC over stdio
   ▼
mcp_server.py  (hands and eyes: your tools)
   │  HTTP · log files · processes
   ▼
backend.py  (ShopLite, intentionally broken)
```

---

## Before you arrive

1. **Install uv:** https://docs.astral.sh/uv/getting-started/installation/
   - **Windows** (PowerShell):
     ```powershell
     irm https://astral.sh/uv/install.ps1 | iex
     ```
     From **cmd** instead of PowerShell:
     `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
   - **macOS / Linux** (Terminal):
     ```bash
     curl -LsSf https://astral.sh/uv/install.sh | sh
     ```
   - Check it worked: `uv --version`. If the command isn't found, open a **new** terminal
     (in VS Code, quit and reopen the whole app, not just the terminal tab).
   - Still *"uv is not recognized"* on Windows? Add the **folder** `C:\Users\<you>\.local\bin` to
     your user PATH (the folder, **not** `...\bin\uv.exe`), then reopen the terminal.
   - Still *"command not found: uv"* on macOS / Linux? Run `source $HOME/.local/bin/env`, or open a new terminal.
2. **Install Git and Node.js 20+:**
   - **Windows:** https://git-scm.com and https://nodejs.org
   - **macOS:** run `git --version` (if Git is missing, macOS offers to install it), then install
     Node from https://nodejs.org, or with Homebrew: `brew install node`
3. **Install Codex CLI and sign in** (same on every OS):
   ```bash
   npm install -g @openai/codex
   codex            # sign in with your ChatGPT account or API key, then type /quit
   ```
   macOS: if npm fails with `EACCES` (permission denied), install Node with Homebrew
   (`brew install node`) and run the command again. Don't use `sudo`.

---

## Today's journey

**Get the repo:**
```bash
git clone https://github.com/SecretOfficer/OpenAI.git
cd OpenAI
```

**Two terminals, both in the project folder:**
- **Terminal A** runs commands (`uv run ...`).
- **Terminal B** runs Codex (`codex`).

**Project map**

| File | What it is |
|---|---|
| `backend.py` | ShopLite, a FastAPI shop backend with a deliberate bug. Don't touch it |
| `service.py` | Starts, stops and restarts the backend |
| `mcp_server.py` | **Your MCP server.** Codex creates it from your prompts |
| `tests/` | **Your tests.** Codex writes them later |
| `AGENTS.md` | House rules Codex reads automatically |
| `scripts/hit.py` | Sends one request to the backend (works on every OS) |

---

## The ideas (slides: LLMs → The flip side)

- **An LLM predicts the next token.** It only knows what's in its context window, and it can only
  produce text: it can't run anything by itself.
- **MCP (Model Context Protocol)** is one open standard for connecting AI apps to tools and data.
  Build a server once, and any MCP-capable harness can use it.
- **Harness vs server.** Codex is the brain: it runs the model and the agent loop and edits files.
  Your MCP server is the hands and eyes: it does exactly what a tool call asks, nothing more.
- **The stack.** Python · **FastMCP** (`@mcp.tool` turns a function into a tool: type hints become
  the schema, the docstring becomes the description) · **uv** (identical environments) ·
  **JSON-RPC** over stdin/stdout (so a server must never `print()`).
- **The flip side.** An MCP server is an API you hand to a non-deterministic caller. Goal: useful
  capabilities, without unrestricted control.

---

## Set up and meet ShopLite

Terminal A:
```bash
uv sync
uv run scripts/verify_setup.py      # every line should say [OK ]
uv run service.py start             # backend runs in the background on port 8000
```
> **Don't fix the bug.** That's the AI agent's job at the end.

## Reproduce and investigate

```bash
uv run scripts/hit.py /orders/checkout     # HTTP 500
uv run scripts/hit.py /health              # HTTP 503 degraded
uv run scripts/generate_traffic.py 2000    # realistic, noisy logs
```
Look at the last lines of the log:
```bash
tail -n 3 logs/app.jsonl                   # macOS / Linux
Get-Content logs\app.jsonl -Tail 3         # Windows PowerShell
```
Each line is one JSON object, and crashes include the full Python `"traceback"`.

Now open **Terminal B** in the same folder and start Codex:
```bash
codex
```
If it asks whether to trust the folder, answer yes. Type `/status` to check you're signed in.

✅ **Checkpoint:** 500 from checkout, 503 from health, and Codex is open and signed in.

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
2. **Review:** read what Codex wrote, using the checklist, before you approve it.
3. **Check:** in Terminal A, try the tool yourself and compare with the expected output.
4. **Stuck?** Ask a TA for that step's catch-up file.

> **Catch-up files.** There are no solutions in this repo, so neither you nor Codex can peek
> ahead. A TA gives you one file: save it as `mcp_server.py` in the project root, replacing yours,
> then tell Codex: *"I replaced mcp_server.py with a reference version. Re-read it before the next change."*

### Warm-up · Step 0: the smallest MCP server

**Prompt card:**
```text
Create mcp_server.py in the project root: a minimal MCP server using FastMCP (from fastmcp import FastMCP), named "shoplite-ops".
- Configure logging to stderr. stdout is reserved for MCP's JSON-RPC messages, so never use print().
- Add one tool, ping(), that returns the string "pong", with a one-line docstring.
- End the file with: if __name__ == "__main__": mcp.run()
Don't create or edit any other file.
```

**Review:**
- [ ] Logging goes to `sys.stderr`, and there's no `print(` anywhere.
- [ ] Only `mcp_server.py` was created.

**Check** (Terminal A):
```bash
uv run fastmcp list mcp_server.py
uv run fastmcp call mcp_server.py ping        # -> "pong"
```
> **"Error: Connection closed"?** The server crashed before answering. Run `uv run mcp_server.py`
> to see the real error, then press Ctrl+C.

Catch-up file: `01_step0.py`

---

## Tool 1 · Service Health Checker

*Docstrings are prompts: they steer the agent's next move.*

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

**Check:**
```bash
uv run fastmcp call mcp_server.py check_service_health     # -> DEGRADED
uv run service.py stop
uv run fastmcp call mcp_server.py check_service_health     # -> DOWN
uv run service.py start
```
Catch-up file: `02_tool1.py`

## Tool 2 · Intelligent Log Reader

*Tool output = tokens.* Everything a tool returns lands in the model's context window, so the
prompt has to demand filtering: tail → filter → extract → merge.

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
- [ ] `deque(..., maxlen=lines)`, and no `readlines()` or `read()` of the whole file.
- [ ] Lines without a traceback are skipped.
- [ ] Tracebacks are trimmed, and duplicates are merged with a `count`.

**Check:**
```bash
uv run scripts/hit.py /orders/checkout
uv run fastmcp call mcp_server.py query_error_logs lines=50        # one short traceback into backend.py
uv run fastmcp call mcp_server.py query_error_logs lines=1000000   # it works... and it shouldn't
```
Catch-up file: `03_tool2.py`

## Tool 3 · Safe Service Restarter

*Your prompt is a security spec. Your review is the security check.*

**Prompt card:**
```text
In mcp_server.py, add a tool redeploy_service() -> dict that restarts the backend so code changes in backend.py go live.
- It takes no parameters.
- Run subprocess.run([sys.executable, str(SERVICE_SCRIPT), "restart"], cwd=PROJECT_DIR, capture_output=True, text=True, timeout=45). Import subprocess at module level and call it as subprocess.run. Never use shell=True.
- Decorate it with annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True} and timeout=60.
- Return {"ok": exit code is 0, "exit_code": ..., "output": the last 10 lines of stdout + stderr, "health_after": _health()}.
- Docstring: call this after editing backend.py; it returns proof that the restart worked.
```

**Review:** this is the step where review matters most.
- [ ] No `shell=True`, no `os.system`, and no command built from a string.
- [ ] The function takes no parameters.
- [ ] Both timeouts are set (`timeout=45` on the subprocess, `timeout=60` on the tool).

**Check:**
```bash
uv run fastmcp call mcp_server.py redeploy_service      # new PID, health_after still DEGRADED
```
Catch-up file: `04_tool3.py`

## Tool 4 · Bug Reproducer

*Every parameter you remove is a mistake the AI can't make.*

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

**Check:**
```bash
uv run fastmcp call mcp_server.py reproduce_bug                                 # broken: true, 500
uv run fastmcp call mcp_server.py reproduce_bug endpoint=/products              # broken: false, 200
uv run fastmcp call mcp_server.py reproduce_bug endpoint=/admin/drop-database   # validation error
```
Catch-up file: `05_tool4.py`

✅ **Checkpoint:** `uv run fastmcp list mcp_server.py` shows 5 tools (`ping` + the four above), and each one gave the expected output.

---

## Be the AI: MCP Inspector

```bash
npx @modelcontextprotocol/inspector uv run mcp_server.py
```
Type `y` if asked to install. A browser tab opens; if not, copy the **full URL, including
`?MCP_INSPECTOR_API_TOKEN=...`**, from the terminal.

1. **Connect**, open the **Tools** tab, then **List Tools**. You should see 5 tools.
2. Open `query_error_logs`: `lines` is a bare integer with no limits.
3. Run it with `lines = 50`, then `lines = 1000000`. Both are accepted.
4. Open `reproduce_bug`: `endpoint` is a dropdown, because the `Literal` became an allow-list.

**Question:** what stops a hallucinating model from asking for a million lines?

## Pydantic validation

*If it's not in the schema, it's not a guardrail.*

**Prompt card:**
```text
In mcp_server.py, constrain the `lines` parameter of query_error_logs so it must be between 1 and 100. Use typing.Annotated with pydantic.Field(ge=1, le=100, description="How many of the most recent log lines to scan (1-100)."). Keep the default of 50 and change nothing else.
```
**Review:** only the signature of `query_error_logs` changed.

**Check:**
```bash
uv run fastmcp call mcp_server.py query_error_logs lines=1000000   # -> validation error
uv run fastmcp call mcp_server.py query_error_logs lines=50        # -> still works
```
In the Inspector, click **Disconnect → Connect** to reload the server. The schema now shows
`minimum: 1, maximum: 100`, and `1000000` is rejected before your code runs.

Catch-up file: `06_guardrail.py`

## Testing with FastMCP's memory client

Real MCP calls in memory: no subprocess, no network, no tokens. Codex writes the tests; you check
they really test something.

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
- [ ] The DOWN test really points at port 59999.
- [ ] The subprocess test replaces `subprocess.run`, so nothing really restarts.
- [ ] At least one test calls `reproduce_bug` with a *valid* endpoint.

**Check:**
```bash
uv run pytest -v                          # every test should pass
```
Catch-up file: `test_mcp_server.py`, saved as `tests/test_mcp_server.py`.

## Why never shell=True

**Break it on purpose.** In `mcp_server.py`, find `subprocess.run(` inside `redeploy_service()`
and add one line:
```python
proc = subprocess.run(
    [sys.executable, str(SERVICE_SCRIPT), "restart"],
    cwd=PROJECT_DIR,
    capture_output=True,
    text=True,
    timeout=45,
    shell=True,   # <- add this line
)
```
Run `uv run pytest -v`. Does your test suite catch it? Then **remove the line**.

Why it's dangerous:
- The command goes through a shell (`cmd.exe` or `/bin/sh`), which treats `& ; | $( )` as instructions.
- **Command injection:** any text the AI passes, or reads in a log, can become an extra command.
- **Fragile quoting:** paths with spaces break, and Windows and Linux behave differently.
- **Harder to stop:** a timeout kills the shell, but the program it started can keep running.
- **Harder to review:** you can't see exactly what will run just by reading the code.

✅ **Checkpoint:** all your tests pass again after removing `shell=True`.

---

## Connect your server to Codex

*Tools give abilities. AGENTS.md gives rules.*

In **Terminal B**, type `/quit` to close the session you used for building.

In **Terminal A**, make sure the bug is live, then register your server:
```bash
uv run service.py reset
uv run service.py restart
uv run scripts/hit.py /health        # -> 503 degraded

codex mcp add shoplite-ops -- uv run --directory "$PWD" mcp_server.py      # Windows PowerShell
codex mcp add shoplite-ops -- uv run --directory "$(pwd)" mcp_server.py    # macOS / Linux
codex mcp list
```
Everything after `--` is how Codex starts your server.

Start a fresh Codex session in **Terminal B**:
```bash
codex
```
Type `/mcp`. You should see `shoplite-ops` with 5 tools.

`AGENTS.md` tells the agent to work **only through the shoplite-ops tools**, edit only
`backend.py`, and never restart the backend by itself.

## One prompt

Paste this into Codex:
```text
Check the server health. If it's failing, read the logs, fix the bug in backend.py, and restart the service.
```
Approve tool calls and file edits when asked.

## Watch the agent work

1. It inspects the backend's health and identifies the failing service.
2. It retrieves and analyses the logs with your custom tools.
3. It traces the exception back to the Python code.
4. It makes a targeted fix in `backend.py` with Codex's own file editing.
5. It restarts with your tool and verifies with a real request that the service works.

**Verify it yourself** (Terminal A):
```bash
uv run scripts/hit.py /orders/checkout     # -> HTTP 200
```
**Run it again:** `uv run service.py reset`, `uv run service.py restart`, then `/quit` and `codex`.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `uv` not recognized (Windows) | Add the **folder** `C:\Users\<you>\.local\bin` to PATH (not `uv.exe`), then reopen **all** terminals |
| `command not found: uv` (macOS / Linux) | `source $HOME/.local/bin/env`, or open a new terminal |
| A tool doesn't give the expected output | Paste the command and its output into Codex once and ask it to fix `mcp_server.py`. Still wrong? Ask a TA for the catch-up file |
| `Error: Connection closed` | Run `uv run mcp_server.py` to see the real error, then Ctrl+C |
| `fastmcp list` doesn't show your tool | That step's code is missing. Re-run the prompt card or ask for the catch-up file |
| Codex edited `backend.py` while building | `uv run service.py reset`, then restart Codex |
| Codex runs `uv run mcp_server.py` and hangs | Press Esc and tell it: "use uv run fastmcp call to test" |
| Codex is slow or rate-limited | Ask a TA for this step's catch-up file and keep going |
| Inspector shows old behaviour | Click **Disconnect → Connect** |
| Codex doesn't list the server | `codex mcp list`; re-add it with the absolute path; restart `codex`. Slow start: add `startup_timeout_sec = 30` under `[mcp_servers.shoplite-ops]` in `~/.codex/config.toml` |
| Changed `mcp_server.py` while Codex was running | Restart Codex: it keeps the old server process |
| `port 8000 is already in use` | `uv run service.py stop`. Still busy? Find what holds it: `lsof -i :8000` (macOS / Linux) or `netstat -ano \| findstr :8000` (Windows) |
| Start over | `uv run service.py reset`, then `uv run service.py restart` |

## Cleanup
```bash
uv run service.py stop
codex mcp remove shoplite-ops
```
