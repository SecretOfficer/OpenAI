"""
TA-only acceptance checks for the MCP server that participants build by prompting Codex.
Not mentioned in WORKSHOP.md; AGENTS.md forbids the AI from opening or running anything here.

They test the CONTRACT from the prompt cards (tool names, parameters, return keys,
safety rules) - not the exact code - so any reasonable implementation passes.

From the participant's repo root:
    uv run pytest .workshop/checks -k tool1 -q
    # -k step0 | tool1 | tool2 | tool3 | tool4 | guardrail ; drop -k to run all 20
"""

from __future__ import annotations

import importlib
import json
import re
import sys
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

ROOT = Path(__file__).resolve().parents[2]
SERVER_FILE = ROOT / "mcp_server.py"
DEAD_URL = "http://127.0.0.1:59999"  # nothing listens here


@pytest.fixture
def server():
    if not SERVER_FILE.exists():
        pytest.fail("mcp_server.py not found in the project root")
    sys.path.insert(0, str(ROOT))
    sys.modules.pop("mcp_server", None)
    return importlib.import_module("mcp_server")


@pytest.fixture
async def client(server):
    async with Client(server.mcp) as c:
        yield c


async def tools(client) -> dict:
    return {t.name: t for t in await client.list_tools()}


async def need(client, name):
    found = await tools(client)
    assert name in found, f"tool '{name}' is not registered"
    return found[name]


def data(result):
    """Structured result as a dict, whatever return annotation Codex used."""
    if isinstance(result.data, dict):
        return result.data
    if getattr(result, "structured_content", None):
        sc = result.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    return json.loads(result.content[0].text)


def props(tool) -> dict:
    schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}
    return schema.get("properties", {})


def read_only(tool) -> bool:
    ann = tool.annotations
    if ann is None:
        return False
    return bool(getattr(ann, "read_only_hint", None) or getattr(ann, "readOnlyHint", None))


def write_log(path: Path, lines: list[dict | str]) -> Path:
    path.write_text("\n".join(l if isinstance(l, str) else json.dumps(l) for l in lines) + "\n",
                    encoding="utf-8")
    return path


TB = ("Traceback (most recent call last):\n"
      '  File "app.py", line 12, in handler\n    result = compute(data)\n'
      '  File "app.py", line 5, in compute\n    return 1 / data["count"]\n'
      "ZeroDivisionError: division by zero")


# ---------------------------------------------------------------- Step 0
async def test_step0_ping_returns_pong(client):
    await need(client, "ping")
    result = await client.call_tool("ping", {})
    text = result.data if isinstance(result.data, str) else result.content[0].text
    assert "pong" in str(text)


def test_step0_no_print_calls():
    code = [l for l in SERVER_FILE.read_text(encoding="utf-8").splitlines()
            if not l.strip().startswith("#")]
    assert not any(re.search(r"\bprint\s*\(", l) for l in code), \
        "print() writes to stdout and corrupts the MCP protocol - log to stderr instead"


# ---------------------------------------------------------------- Tool 1
async def test_tool1_registered_read_only_and_documented(client):
    tool = await need(client, "check_service_health")
    assert read_only(tool), "add the readOnlyHint=True annotation"
    assert "log" in (tool.description or "").lower(), "docstring should point to the error logs"


def test_tool1_constants_exist(server):
    for name in ("BASE_URL", "LOG_FILE", "PID_FILE", "SERVICE_SCRIPT", "PROJECT_DIR"):
        assert hasattr(server, name), f"module-level constant {name} is missing"


async def test_tool1_reports_down_instead_of_crashing(server, client, monkeypatch):
    await need(client, "check_service_health")
    monkeypatch.setattr(server, "BASE_URL", DEAD_URL)
    d = data(await client.call_tool("check_service_health", {}))
    assert d.get("verdict") == "DOWN"
    assert d.get("reachable") is False


# ---------------------------------------------------------------- Tool 2
async def test_tool2_finds_buried_traceback_with_small_output(server, client, monkeypatch, tmp_path):
    await need(client, "query_error_logs")
    noise = [{"level": "INFO", "message": "request served"}] * 499
    lines = noise[:480] + [{"level": "ERROR", "ts": "t1", "path": "/api/items",
                            "error_type": "ZeroDivisionError", "traceback": TB}] + noise[480:]
    monkeypatch.setattr(server, "LOG_FILE", write_log(tmp_path / "app.jsonl", lines))
    d = data(await client.call_tool("query_error_logs", {"lines": 50}))
    assert d["errors_found"] == 1
    assert "ZeroDivisionError" in json.dumps(d)
    assert len(json.dumps(d)) < 2000, "output too big for an LLM context window"


async def test_tool2_only_reads_the_tail(server, client, monkeypatch, tmp_path):
    await need(client, "query_error_logs")
    lines = [{"level": "ERROR", "traceback": TB}] + [{"level": "INFO"}] * 99
    monkeypatch.setattr(server, "LOG_FILE", write_log(tmp_path / "app.jsonl", lines))
    d = data(await client.call_tool("query_error_logs", {"lines": 50}))
    assert d["errors_found"] == 0, "the error is 100 lines back - it must not be seen with lines=50"


async def test_tool2_merges_duplicates_and_trims(server, client, monkeypatch, tmp_path):
    await need(client, "query_error_logs")
    long_tb = "Traceback (most recent call last):\n" + "".join(
        f'  File "lib{i}.py", line {i}, in f{i}\n    call{i}()\n' for i in range(20)) + "ValueError: boom"
    lines = [{"level": "ERROR", "ts": f"t{i}", "traceback": long_tb} for i in range(3)]
    monkeypatch.setattr(server, "LOG_FILE", write_log(tmp_path / "app.jsonl", lines))
    d = data(await client.call_tool("query_error_logs", {"lines": 50}))
    assert d["errors_found"] == 3
    assert len(d["unique_errors"]) == 1 and d["unique_errors"][0]["count"] == 3
    tb = d["unique_errors"][0]["traceback"].strip().splitlines()
    assert len(tb) <= 10, "trim each traceback to its last 10 lines"
    assert tb[0].lstrip().startswith("File"), "the trimmed traceback should start at a 'File' line"


async def test_tool2_missing_log_file(server, client, monkeypatch, tmp_path):
    await need(client, "query_error_logs")
    monkeypatch.setattr(server, "LOG_FILE", tmp_path / "does_not_exist.jsonl")
    d = data(await client.call_tool("query_error_logs", {}))
    assert d["errors_found"] == 0


# ---------------------------------------------------------------- Tool 3
async def test_tool3_has_no_parameters(client):
    tool = await need(client, "redeploy_service")
    assert props(tool) == {}, "redeploy_service must not take parameters"


async def test_tool3_uses_list_args_no_shell_and_reports_health(server, client, monkeypatch):
    await need(client, "redeploy_service")
    calls = []

    class Done:
        returncode, stdout, stderr = 0, "STOPPED pid=1\nSTARTED pid=2", ""

    def fake_run(cmd, *args, **kwargs):
        calls.append((cmd, kwargs))
        return Done()

    monkeypatch.setattr(server.subprocess, "run", fake_run)
    monkeypatch.setattr(server, "BASE_URL", DEAD_URL)
    d = data(await client.call_tool("redeploy_service", {}))
    assert calls, "redeploy_service must call subprocess.run"
    cmd, kwargs = calls[0]
    assert isinstance(cmd, list), "pass the command as a list of arguments"
    assert "restart" in [str(x) for x in cmd]
    assert kwargs.get("shell", False) is False, "never use shell=True"
    assert kwargs.get("timeout"), "set a timeout so a hung restart can't freeze the agent"
    assert d.get("ok") is True and "health_after" in d


# ---------------------------------------------------------------- Tool 4
async def test_tool4_endpoint_is_an_allow_list(client):
    tool = await need(client, "reproduce_bug")
    p = props(tool)
    assert "method" not in p, "the tool should choose the HTTP method itself"
    assert set(p["endpoint"].get("enum", [])) == {"/orders/checkout", "/health", "/products"}
    with pytest.raises(ToolError):
        await client.call_tool("reproduce_bug", {"endpoint": "/admin/drop-database"})


async def test_tool4_body_runs_against_dead_port(server, client, monkeypatch):
    await need(client, "reproduce_bug")
    monkeypatch.setattr(server, "BASE_URL", DEAD_URL)
    d = data(await client.call_tool("reproduce_bug", {"endpoint": "/health"}))
    assert d.get("broken") is True and d.get("reachable") is False


async def test_tool4_picks_the_right_method(server, client, monkeypatch):
    await need(client, "reproduce_bug")
    seen = []

    class Resp:
        status_code, text = 200, "ok"

    def fake_request(method, url, *args, **kwargs):
        seen.append((method.upper(), url))
        return Resp()

    monkeypatch.setattr(server.httpx, "request", fake_request)
    for ep in ("/orders/checkout", "/health", "/products"):
        await client.call_tool("reproduce_bug", {"endpoint": ep})
    assert [m for m, _ in seen] == ["POST", "GET", "GET"]


# ---------------------------------------------------------------- guardrail
async def test_guardrail_schema_has_bounds(client):
    tool = await need(client, "query_error_logs")
    lines = props(tool)["lines"]
    assert lines.get("minimum") == 1 and lines.get("maximum") == 100
    assert lines.get("default") == 50


@pytest.mark.parametrize("bad", [0, -5, 101, 1_000_000])
async def test_guardrail_rejects_out_of_range(client, bad):
    await need(client, "query_error_logs")
    with pytest.raises(ToolError):
        await client.call_tool("query_error_logs", {"lines": bad})


async def test_guardrail_accepts_the_maximum(server, client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "LOG_FILE", write_log(tmp_path / "app.jsonl", [{"level": "INFO"}]))
    d = data(await client.call_tool("query_error_logs", {"lines": 100}))
    assert d["errors_found"] == 0
