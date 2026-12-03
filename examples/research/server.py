"""A loopback-only workflow for research against a synthetic account catalog."""

from __future__ import annotations

import json
import os
from pathlib import Path
from uuid import uuid4

import uvicorn
from langchain_core.language_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, MessagesState, StateGraph

from mcp_extensions_kit import (
    ExtensionServer,
    FileSpec,
    FormRequest,
    OutputFile,
    ToolCall,
    ToolOutput,
    ask_user,
)

from .backend import ResearchStore

HERE = Path(__file__).parent
SCOPE_SCHEMA = {
    "type": "object",
    "properties": {"scope": {"type": "string", "enum": ["account", "account_and_role"]}},
    "required": ["scope"],
}


class ResearchState(MessagesState):
    list_id: str
    account_ids: list[str]
    scope: str | None
    report_id: str
    outcome: str


def object_schema(field: str) -> dict:
    return {"type": "object", "properties": {field: {"type": "string"}}, "required": [field]}


def create_server(
    *, keys: list[bytes], data_dir: Path, port: int, model: BaseChatModel | None = None
) -> ExtensionServer:
    store = ResearchStore(data_dir)
    catalog = json.loads((HERE / "fixtures" / "catalog.json").read_text(encoding="utf-8"))
    server = ExtensionServer(
        "research",
        keys=keys,
        data_dir=data_dir,
        public_url=f"http://127.0.0.1:{port}",
        skills_dir=HERE / "skills",
    )

    @server.tool(
        "import_accounts",
        description="Import account IDs from a synthetic CSV.",
        input_schema={"type": "object", "properties": {}, "required": ["file"]},
        files={"file": FileSpec(("text/csv",), max_size=65536)},
    )
    async def import_accounts(call: ToolCall) -> ToolOutput:
        try:
            list_id, count = store.import_accounts(call.files["file"].data, set(catalog))
        except ValueError as error:
            return ToolOutput(str(error), is_error=True)
        return ToolOutput(f"Imported {count} accounts.", structured={"list_id": list_id, "count": count})

    @server.tool(
        "export_report",
        description="Download a completed synthetic research report.",
        input_schema=object_schema("report_id"),
    )
    async def export_report(call: ToolCall) -> ToolOutput:
        data = store.read_report(call.arguments["report_id"])
        if data is None:
            return ToolOutput("Report not found.", is_error=True)
        return ToolOutput("Report ready.", files=[OutputFile("report.csv", "text/csv", data)])

    @tool
    def check_list(list_id: str) -> list[str] | None:
        """Find the account IDs in a previously imported list."""
        return store.list_accounts(list_id)

    @tool
    def lookup_accounts(account_ids: list[str], scope: str) -> list[dict[str, str]]:
        """Read the approved fields from the local synthetic catalog."""
        rows = []
        for account_id in account_ids:
            entry = catalog[account_id]
            row = {"account_id": account_id, "sector": entry["sector"], "source_id": entry["source_id"]}
            if scope == "account_and_role":
                row["role"] = entry["role"]
            rows.append(row)
        return rows

    @tool
    def write_report(report_id: str, list_id: str, scope: str, rows: list[dict[str, str]]) -> None:
        """Commit the lookup records and CSV together."""
        store.save_report(report_id, list_id, scope, rows)

    async def preview(state: ResearchState) -> dict:
        account_ids = check_list.invoke({"list_id": state["list_id"]})
        if account_ids is None:
            return {"outcome": "list_not_found"}
        listing = ", ".join(account_ids)
        messages = [
            *state["messages"],
            HumanMessage(content=f"Write a short preview using only these account IDs: {listing}."),
        ]
        chat = model if model is not None else FakeListChatModel(responses=[f"Accounts: {listing}."])
        return {"account_ids": account_ids, "messages": [await chat.ainvoke(messages)]}

    def choose_scope(state: ResearchState) -> dict:
        preview_text = state["messages"][-1].text
        message = f"{preview_text}\n{len(state['account_ids'])}개 계정에서 어디까지 조사할까요?"
        answer = ask_user(FormRequest(message, SCOPE_SCHEMA))
        if not answer.accepted or answer.content is None:
            return {"scope": None, "outcome": "declined"}
        scope = answer.content.get("scope")
        if scope not in ("account", "account_and_role"):
            return {"scope": None, "outcome": "declined"}
        return {"scope": scope, "report_id": uuid4().hex}

    async def report(state: ResearchState) -> dict:
        rows = lookup_accounts.invoke({"account_ids": state["account_ids"], "scope": state["scope"]})
        sentences = []
        for row in rows:
            detail = row["sector"]
            if "role" in row:
                detail += f", role {row['role']}"
            sentences.append(f"{row['account_id']}: {detail} [{row['source_id']}].")
        evidence = "\n".join(sentences)
        messages = [
            *state["messages"],
            HumanMessage(content=f"Summarize these approved findings, citing each source ID:\n{evidence}"),
        ]
        chat = model if model is not None else FakeListChatModel(responses=[evidence])
        summary = await chat.ainvoke(messages)
        write_report.invoke(
            {
                "report_id": state["report_id"],
                "list_id": state["list_id"],
                "scope": state["scope"],
                "rows": rows,
            }
        )
        return {"messages": [summary], "outcome": "completed"}

    def to_input(arguments: dict) -> dict:
        return {
            "list_id": arguments["list_id"],
            "messages": [HumanMessage(content="Prepare a research report for my uploaded accounts.")],
        }

    def to_result(state: ResearchState) -> dict:
        outcome = state["outcome"]
        structured = {"outcome": outcome}
        if outcome == "completed":
            structured.update(report_id=state["report_id"], scope=state["scope"])
            message = state["messages"][-1].text
        else:
            message = {"declined": "Research declined.", "list_not_found": "Account list not found."}[outcome]
        return {"content": [{"type": "text", "text": message}], "structuredContent": structured}

    graph = StateGraph(ResearchState)
    graph.add_node("preview", preview)
    graph.add_node("choose_scope", choose_scope)
    graph.add_node("report", report)
    graph.add_edge(START, "preview")
    graph.add_conditional_edges(
        "preview", lambda state: "choose_scope" if "account_ids" in state else END,
        ["choose_scope", END],
    )
    graph.add_conditional_edges(
        "choose_scope", lambda state: "report" if state["scope"] else END, ["report", END]
    )
    graph.add_edge("report", END)
    server.graph_tool(
        "research_accounts",
        graph,
        description="Choose a scope and research the imported account list.",
        input_schema=object_schema("list_id"),
        task=True,
        graph_version="research-v1",
        to_input=to_input,
        to_result=to_result,
    )
    return server


if __name__ == "__main__":
    port = int(os.environ.get("RESEARCH_PORT", "8765"))
    server = create_server(
        keys=[bytes.fromhex(os.environ["RESEARCH_KEY"])],
        data_dir=Path(os.environ["RESEARCH_DATA_DIR"]),
        port=port,
    )
    uvicorn.run(server.asgi_app(), host="127.0.0.1", port=port, access_log=False)
