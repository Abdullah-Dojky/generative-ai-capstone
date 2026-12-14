"""Shared state and runtime context for the audit agents."""
from __future__ import annotations

import operator
import time
from dataclasses import dataclass, field
from typing import Annotated, Any, Callable, TypedDict


class AuditState(TypedDict, total=False):
    # input
    filename: str
    doc_text: str
    language: str              # report language: en | ur | roman
    requested_frameworks: list[str] | None
    requested_doc_type: str | None
    # coordinator
    doc_language: str
    doc_type: str
    frameworks: list[str]
    plan_reasoning: str
    # analyst
    clauses: list[dict]
    doc_profile: dict
    # researcher
    requirements: list[dict]
    evidence: dict             # req_id -> {"passages": [...], "law": {...}, "signals": {...}}
    # auditor / critic
    findings: dict             # req_id -> finding
    recheck: dict              # req_id -> critic note
    reflection_round: int
    # risk / report
    scores: dict
    priorities: list[str]
    summary: str
    # observability
    trace: Annotated[list[dict], operator.add]
    timings: Annotated[dict, lambda a, b: {**a, **b}]


@dataclass
class AuditContext:
    """Objects that are not part of the serialisable state."""
    tools: Any                                   # MCPRegulatoryClient or LocalRegulatoryTools
    emit: Callable[[str, str], None] = lambda agent, msg: None
    doc_index: Any = None
    law_cache: dict = field(default_factory=dict)


def ctx_of(config) -> AuditContext:
    return config["configurable"]["ctx"]


class timed:
    """with timed(state_updates, "agent"): ... -> records seconds in timings."""

    def __init__(self, out: dict, name: str):
        self.out, self.name = out, name

    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.out.setdefault("timings", {})[self.name] = round(time.perf_counter() - self.t0, 2)


def trace(agent: str, message: str, **data) -> dict:
    return {"agent": agent, "message": message, "t": time.strftime("%H:%M:%S"), **data}
