"""Exercise the research example over loopback using the official MCP client."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path
from typing import Literal

import anyio
import httpx
import pytest
from mcp import ClientSession, types
from mcp.client.extension import ResultClaim
from mcp.client.streamable_http import streamable_http_client
from pydantic import ConfigDict, Field

ROOT = Path(__file__).resolve().parents[1]
FILES = "io.modelcontextprotocol/files"
TASKS = "io.modelcontextprotocol/tasks"
SKILLS = "io.modelcontextprotocol/skills"
CAPABILITIES = {FILES: {"upload": {}, "download": {}}, TASKS: {}, SKILLS: {}}
POLL = 0.05


class UploadRequired(types.Result):
    model_config = ConfigDict(extra="allow")

    result_type: Literal["upload_required"] = Field(alias="resultType")
    uploads: list[dict]


class TaskStarted(types.Result):
    result_type: Literal["task"] = Field(alias="resultType")
    task_id: str = Field(alias="taskId")
    status: str


class ExtensionRequest(types.Request[dict, str]):
    pass


class TaskRequest(ExtensionRequest):
    name_param = "taskId"


class ExtensionResult(types.Result):
    model_config = ConfigDict(extra="allow")


async def explicit_followup(*_):
    raise AssertionError("This test handles claimed results explicitly.")


async def form_capability(*_):
    raise AssertionError("This test answers task forms through tasks/update.")


CLAIMS = {
    FILES: [ResultClaim(result_type="upload_required", model=UploadRequired, resolve=explicit_followup)],
    TASKS: [ResultClaim(result_type="task", model=TaskStarted, resolve=explicit_followup)],
}


@contextmanager
def running_server(data_dir: Path, key: str, port: int, *, compare_replay=False):
    env = {**os.environ, "RESEARCH_DATA_DIR": str(data_dir), "RESEARCH_KEY": key, "RESEARCH_PORT": str(port)}
    command = [sys.executable, "-m", "examples.research.server"]
    if compare_replay:
        command = [
            sys.executable, "-c",
            "import runpy; runpy.run_path('tests/test_research_example.py')['run_comparison_server']()",
        ]
    child = subprocess.Popen(
        command,
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        yield child
    finally:
        if child.poll() is None:
            child.terminate()
        try:
            child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=2)
            pytest.fail("Research server did not stop after SIGTERM.")


async def ready(port, child):
    with anyio.fail_after(8):
        while True:
            if child.poll() is not None:
                pytest.fail(f"Research server exited with status {child.returncode}.")
            try:
                stream = await anyio.connect_tcp("127.0.0.1", port)
            except OSError:
                await anyio.sleep(POLL)
            else:
                await stream.aclose()
                return


@asynccontextmanager
async def session(port):
    async with streamable_http_client(f"http://127.0.0.1:{port}/mcp") as streams:
        async with ClientSession(
            *streams[:2],
            read_timeout_seconds=3,
            extensions=CAPABILITIES,
            result_claims=CLAIMS,
            elicitation_callback=form_capability,
        ) as client:
            await client.discover()
            yield client


async def request(client, method, **params):
    spec = TaskRequest if method.startswith("tasks/") else ExtensionRequest
    result = await client.send_request(spec(method=method, params=params), ExtensionResult)
    return result.model_dump(by_alias=True, exclude_none=True)


async def check_skill(client):
    listing = await request(client, "skills/list")
    skill = next(
        entry for entry in listing["skills"] if entry["frontmatter"]["name"] == "scope-account-research"
    )
    resource = next(item for item in skill["resources"] if item["uri"].endswith("/SKILL.md"))
    contents = (await client.read_resource(resource["uri"])).contents[0]
    if isinstance(contents, types.TextResourceContents):
        data = contents.text.encode()
    else:
        data = base64.b64decode(contents.blob)
    assert len(data) == resource["size"]
    assert "sha256:" + hashlib.sha256(data).hexdigest() == resource["digest"]
    assert all(term in data for term in (b"account_id", b"account_and_role", b"S-01", b"export_report"))


async def upload(client, http):
    data = (ROOT / "examples" / "research" / "fixtures" / "accounts.csv").read_bytes()
    args = {"file": {"id": "accounts", "name": "accounts.csv", "mimeType": "text/csv", "size": len(data)}}
    pending = await client.call_tool("import_accounts", args, allow_claimed=True)
    assert isinstance(pending, UploadRequired)
    target = pending.uploads[0]
    response = await http.put(target["url"], content=data, headers=target["headers"])
    # Avoid echoing signed URLs in any failure message.
    assert response.status_code in (200, 201, 204)
    state = pending.model_extra.get("requestState")
    assert isinstance(state, str)
    result = await client.call_tool("import_accounts", args, request_state=state)
    assert isinstance(result, types.CallToolResult) and result.result_type == "complete"
    assert result.structured_content["count"] == 2
    return result.structured_content["list_id"]


async def wait_status(client, task_id, wanted, deadline_seconds=5):
    with anyio.fail_after(deadline_seconds):
        while True:
            status = await request(client, "tasks/get", taskId=task_id)
            if status["status"] == wanted:
                return status
            assert status["status"] in ("working", "input_required")
            await anyio.sleep(POLL)


async def start(client, http):
    list_id = await upload(client, http)
    task = await client.call_tool("research_accounts", {"list_id": list_id}, allow_claimed=True)
    assert isinstance(task, TaskStarted) and task.status == "working"
    waiting = await wait_status(client, task.task_id, "input_required")
    key, form = next(iter(waiting["inputRequests"].items()))
    assert form["params"]["message"] == "Accounts: A-01, A-02.\n2개 계정에서 어디까지 조사할까요?"
    assert form["params"]["requestedSchema"]["properties"]["scope"]["enum"] == ["account", "account_and_role"]
    return list_id, task.task_id, key


async def answer(client, task_id, key, response):
    result = await request(client, "tasks/update", taskId=task_id, inputResponses={key: response})
    assert result["resultType"] == "complete"
    return (await wait_status(client, task_id, "completed"))["result"]


async def check_report(client, http, result, scope):
    assert result["structuredContent"]["scope"] == scope
    report_id = result["structuredContent"]["report_id"]
    export = await client.call_tool("export_report", {"report_id": report_id})
    assert export.result_type == "complete"
    download = export.meta[FILES]["downloads"][0]
    assert download["name"] == "report.csv"
    response = await http.get(download["url"])
    assert response.status_code == 200
    data = response.content
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    assert len(data) == download["size"]
    assert digest == download["digest"]["value"]
    reader = csv.DictReader(io.StringIO(data.decode()))
    rows = [
        {"account_id": "A-01", "sector": "manufacturing", "source_id": "S-01"},
        {"account_id": "A-02", "sector": "logistics", "source_id": "S-02"},
    ]
    fields = ["account_id", "sector", "source_id"]
    sentences = ["A-01: manufacturing [S-01].", "A-02: logistics [S-02]."]
    if scope == "account_and_role":
        fields.append("role")
        rows[0]["role"] = "buyer"
        rows[1]["role"] = "ops"
        sentences = ["A-01: manufacturing, role buyer [S-01].", "A-02: logistics, role ops [S-02]."]
    assert reader.fieldnames == fields
    assert list(reader) == rows
    assert result["content"] == [{"type": "text", "text": "\n".join(sentences)}]


def counts(data_dir, list_id):
    uri = (data_dir / "research.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        lookups = db.execute("SELECT COUNT(*) FROM lookups WHERE list_id = ?", (list_id,)).fetchone()[0]
        reports = db.execute("SELECT COUNT(*) FROM reports WHERE list_id = ?", (list_id,)).fetchone()[0]
    return lookups, reports


def test_research_example(tmp_path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    key = secrets.token_hex(32)

    async def run():
        with anyio.fail_after(52):
            async with httpx.AsyncClient(timeout=3) as http:
                with running_server(tmp_path, key, port) as child:
                    await ready(port, child)
                    async with session(port) as client:
                        await check_skill(client)
                        missing = await client.call_tool("export_report", {"report_id": "missing"})
                        assert missing.is_error and FILES not in (missing.meta or {})
                        for scope in ("account_and_role", "account"):
                            list_id, task_id, question = await start(client, http)
                            assert counts(tmp_path, list_id) == (0, 0)
                            result = await answer(
                                client, task_id, question, {"action": "accept", "content": {"scope": scope}}
                            )
                            await check_report(client, http, result, scope)
                            assert counts(tmp_path, list_id) == (2, 1)

                        list_id, task_id, question = await start(client, http)
                        result = await answer(client, task_id, question, {"action": "decline"})
                        assert result["structuredContent"] == {"outcome": "declined"}
                        assert counts(tmp_path, list_id) == (0, 0)

                        list_id, task_id, _ = await start(client, http)
                        ack = await request(client, "tasks/cancel", taskId=task_id)
                        assert ack["resultType"] == "complete"
                        await wait_status(client, task_id, "cancelled")
                        assert counts(tmp_path, list_id) == (0, 0)

                        list_id, task_id, question = await start(client, http)
                        with pytest.raises(TimeoutError):
                            await wait_status(client, task_id, "completed", deadline_seconds=0.2)
                        assert counts(tmp_path, list_id) == (0, 0)

                    async with session(port) as client:
                        waiting = await wait_status(client, task_id, "input_required")
                        assert question in waiting["inputRequests"]

                with running_server(tmp_path, key, port) as child:
                    await ready(port, child)
                    async with session(port) as client:
                        waiting = await wait_status(client, task_id, "input_required")
                        assert question in waiting["inputRequests"]
                        result = await answer(
                            client, task_id, question, {"action": "accept", "content": {"scope": "account"}}
                        )
                        await check_report(client, http, result, "account")
                        assert counts(tmp_path, list_id) == (2, 1)

    anyio.run(run)


def run_comparison_server():
    import uvicorn
    from langchain_core.messages import AIMessage, HumanMessage
    from langchain_core.tools import tool
    from langgraph.graph import END, START, MessagesState, StateGraph

    from examples.research.server import SCOPE_SCHEMA, create_server
    from mcp_extensions_kit import FormRequest, ask_user

    class ComparisonState(MessagesState):
        comparison: dict

    port = int(os.environ["RESEARCH_PORT"])
    server = create_server(
        keys=[bytes.fromhex(os.environ["RESEARCH_KEY"])],
        data_dir=Path(os.environ["RESEARCH_DATA_DIR"]),
        port=port,
    )

    def register(name, *, ask_inside):
        reads = 0
        messages_seen = []
        question = "Accounts: A-01.\n1개 계정에서 어디까지 조사할까요?"

        @tool
        def read_account() -> str:
            """Read a synthetic account ID."""
            nonlocal reads
            reads += 1
            if ask_inside:
                ask_user(FormRequest(question, SCOPE_SCHEMA))
            return "A-01"

        def review(state: ComparisonState) -> dict:
            messages_seen.append([[type(msg).__name__, msg.content] for msg in state["messages"]])
            account_id = read_account.invoke({})
            if not ask_inside:
                ask_user(FormRequest(question, SCOPE_SCHEMA))
            return {
                "messages": [AIMessage(content=account_id)],
                "comparison": {"reads": reads, "messages_seen": messages_seen},
            }

        graph = StateGraph(ComparisonState)
        graph.add_node("review", review)
        graph.add_edge(START, "review")
        graph.add_edge("review", END)
        server.graph_tool(
            name,
            graph,
            description="Measure replay through a read-only LangChain tool.",
            input_schema={"type": "object"},
            task=True,
            graph_version="comparison-v1",
            to_input=lambda _: {"messages": [HumanMessage(content="Compare A-01.")]},
            to_result=lambda state: {
                "content": [{"type": "text", "text": state["messages"][-1].text}],
                "structuredContent": {**state["comparison"], "message_count": len(state["messages"])},
            },
        )

    register("ask_after_tool", ask_inside=False)
    register("ask_inside_tool", ask_inside=True)
    uvicorn.run(server.asgi_app(), host="127.0.0.1", port=port, access_log=False)


def test_question_replay_through_langchain_tool(tmp_path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    key = secrets.token_hex(32)

    async def run():
        with running_server(tmp_path, key, port, compare_replay=True) as child:
            await ready(port, child)
            async with session(port) as client:
                for tool_name in ("ask_after_tool", "ask_inside_tool"):
                    task = await client.call_tool(tool_name, {}, allow_claimed=True)
                    assert isinstance(task, TaskStarted)
                    waiting = await wait_status(client, task.task_id, "input_required")
                    question, form = next(iter(waiting["inputRequests"].items()))
                    assert form["params"]["message"] == "Accounts: A-01.\n1개 계정에서 어디까지 조사할까요?"
                    result = await answer(
                        client, task.task_id, question, {"action": "accept", "content": {"scope": "account"}}
                    )
                    assert result["content"] == [{"type": "text", "text": "A-01"}]
                    assert result["structuredContent"] == {
                        "reads": 2,
                        "messages_seen": [[["HumanMessage", "Compare A-01."]]] * 2,
                        "message_count": 2,
                    }

    anyio.run(run)
