"""The multi-agent audit workflow (LangGraph).

    START -> Coordinator -> Document Analyst -> Regulatory Researcher (MCP + RAG)
          -> Compliance Auditor <-> Critic   (bounded reflection loop)
          -> Risk Analyst -> Report Writer -> END
"""
from __future__ import annotations

import time
from typing import Callable, Iterator

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from . import llm
from .agents.analyst import document_analyst
from .agents.auditor import compliance_auditor
from .agents.base import AuditContext, AuditState
from .agents.coordinator import coordinator
from .agents.critic import critic, route_after_critic
from .agents.guard import inspect
from .agents.reporter import report_writer
from .agents.researcher import regulatory_researcher
from .agents.risk import risk_analyst

AGENTS = {
    "coordinator": "Coordinator",
    "analyst": "Document Analyst",
    "researcher": "Regulatory Researcher",
    "auditor": "Compliance Auditor",
    "critic": "Critic",
    "risk": "Risk Analyst",
    "reporter": "Report Writer",
}


def build_graph():
    g = StateGraph(AuditState)
    g.add_node("coordinator", coordinator)
    g.add_node("analyst", document_analyst)
    g.add_node("researcher", regulatory_researcher)
    g.add_node("auditor", compliance_auditor)
    g.add_node("critic", critic)
    g.add_node("risk", risk_analyst)
    g.add_node("reporter", report_writer)
    g.add_edge(START, "coordinator")
    g.add_edge("coordinator", "analyst")
    g.add_edge("analyst", "researcher")
    g.add_edge("researcher", "auditor")
    g.add_edge("auditor", "critic")
    g.add_conditional_edges("critic", route_after_critic, {"auditor": "auditor", "risk": "risk"})
    g.add_edge("risk", "reporter")
    g.add_edge("reporter", END)
    return g.compile()


GRAPH = build_graph()


def _initial(text, filename, frameworks, language, doc_type) -> AuditState:
    return {"doc_text": text, "filename": filename, "language": language or "en",
            "requested_frameworks": frameworks or None, "requested_doc_type": doc_type or None,
            "trace": [], "timings": {}, "findings": {}, "recheck": {}}


def stream_audit(text: str, filename: str = "document", *, frameworks=None, language: str = "en",
                 doc_type: str | None = None, tools=None) -> Iterator[tuple[str, object]]:
    """Run the audit, yielding ("event", (agent, message)) while working and finally ("done", state)."""
    from .mcp_client import connect

    tools = tools or connect()
    events: list[tuple[str, str]] = []

    def emit(agent, msg):
        try:
            get_stream_writer()({"agent": agent, "message": msg})
        except Exception:  # outside a graph context (e.g. worker thread)
            events.append((agent, msg))

    ctx = AuditContext(tools=tools, emit=emit)
    stats0 = dict(llm.STATS)
    t0 = time.perf_counter()
    state: dict = {}
    text, quarantined = inspect(text)  # the document is evidence, never an instruction
    if quarantined:
        yield "event", ("Document Guard", f"Removed {len(quarantined)} line(s) that try to instruct the auditor")
    cfg = {"configurable": {"ctx": ctx}, "recursion_limit": 30}
    for mode, chunk in GRAPH.stream(_initial(text, filename, frameworks, language, doc_type), cfg,
                                    stream_mode=["custom", "values"]):
        if mode == "custom":
            yield "event", (chunk["agent"], chunk["message"])
        else:
            state = chunk
        while events:
            yield "event", events.pop(0)
    state = dict(state)
    state["elapsed"] = round(time.perf_counter() - t0, 1)
    state["llm_stats"] = {k: (round(llm.STATS[k] - stats0[k], 2)) for k in llm.STATS}
    state["mcp_calls"] = list(getattr(tools, "log", []))
    state["mcp_transport"] = getattr(tools, "transport", "?")
    state["quarantined"] = quarantined
    state["law"] = {rid: ev["law"] for rid, ev in state.get("evidence", {}).items()}
    state["_doc_index"] = ctx.doc_index  # reused by the Q&A agent (not serialised)
    yield "done", state


def run_audit(text: str, filename: str = "document", *, frameworks=None, language: str = "en",
              doc_type: str | None = None, tools=None, on_event: Callable | None = None) -> dict:
    final = {}
    for kind, payload in stream_audit(text, filename, frameworks=frameworks, language=language,
                                      doc_type=doc_type, tools=tools):
        if kind == "event" and on_event:
            on_event(*payload)
        elif kind == "done":
            final = payload
    return final
