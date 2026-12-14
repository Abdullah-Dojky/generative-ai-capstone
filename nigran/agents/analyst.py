"""Agent 2 - Document Analyst.

Breaks the document into heading-aware clauses, embeds them into a hybrid
(multilingual dense + BM25) index for retrieval, and profiles the data the
document handles (health, identity numbers, financial, biometric, children...).
"""
from __future__ import annotations

import re

from ..documents import DocumentIndex, segment
from .base import AuditState, ctx_of, timed, trace

DATA_FLAGS = {
    "health": r"health|medical|diagnos|treatment|medication|allerg|hiv|hepatitis|صحت|طبی|علاج",
    "national_id": r"\bcnic\b|passport|national id|social security|شناختی",
    "financial": r"bank|card|payment|account number|wallet|transaction|بینک|ادائیگی|کارڈ",
    "biometric": r"biometric|fingerprint|selfie|face|بائیومیٹرک",
    "children": r"child|minor|under 1[368]|parent|guardian|بچ|والدین|سرپرست",
    "location": r"location|gps|ip address|مقام",
    "international_transfer": r"outside (pakistan|the eu|the eea)|third country|singapore|ireland|transfer|abroad|بیرون",
}


def document_analyst(state: AuditState, config) -> dict:
    ctx = ctx_of(config)
    out: dict = {}
    with timed(out, "document_analyst"):
        clauses = segment(state["doc_text"])
        ctx.emit("Document Analyst", f"Split document into {len(clauses)} clauses; embedding for retrieval...")
        ctx.doc_index = DocumentIndex(clauses)
        text = state["doc_text"]
        flags = {k: bool(re.search(p, text, flags=re.I)) for k, p in DATA_FLAGS.items()}
        headings = [c.heading for c in clauses if c.heading]
        profile = {
            "characters": len(text), "clauses": len(clauses), "sections": len(dict.fromkeys(headings)),
            "data_flags": flags,
        }
        sensitive = [k for k, v in flags.items() if v]
        ctx.emit("Document Analyst", f"Data handled: {', '.join(sensitive) or 'general personal data'}")
        out.update({
            "clauses": [{"id": c.id, "heading": c.heading, "text": c.text} for c in clauses],
            "doc_profile": profile,
            "trace": [trace("Document Analyst", f"{len(clauses)} clauses indexed", profile=profile)],
        })
    return out
