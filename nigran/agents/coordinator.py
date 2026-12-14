"""Agent 1 - Coordinator (planner).

Reads the start of the document, detects its language, classifies the document type
and decides which regulatory frameworks apply. Combines an LLM decision with
transparent keyword evidence, so a small model's mistake cannot silently drop a law
that the text clearly triggers.
"""
from __future__ import annotations

import re

from .. import llm
from ..language import detect_language
from . import prompts
from .base import AuditState, ctx_of, timed, trace

SIGNALS = {
    "HIPAA": [r"\bhipaa\b", r"\bphi\b", r"protected health information", r"\bpatient", r"medical", r"clinic",
              r"health ?care", r"health plan", r"diagnos", r"treatment", r"مریض", r"طبی", r"علاج"],
    "GDPR": [r"\bgdpr\b", r"european", r"\beu\b", r"\beea\b", r"gmbh", r"germany", r"ireland", r"france",
             r"€|\beuro", r"supervisory authority", r"data controller", r"standard contractual"],
    "PDPB": [r"pakistan", r"\bcnic\b", r"\bpkr\b|\brs\.?\s?\d", r"karachi|lahore|islamabad|rawalpindi|peshawar|quetta",
             r"state bank of pakistan", r"\bnadra\b", r"\(pvt\)", r"پاکستان", r"شناختی کارڈ", r"کراچی|لاہور|اسلام آباد"],
}
# Terms that on their own make a law applicable (one hit is enough).
DECISIVE = {
    "HIPAA": r"\bhipaa\b|protected health information|notice of privacy practices",
    "GDPR": r"\bgdpr\b|european union|\beea\b|regulation \(eu\) 2016/679",
    "PDPB": r"\bcnic\b|pakistan|\bnadra\b|پاکستان|شناختی کارڈ",
}
TYPE_SIGNALS = {
    "contract": [r"agreement", r"\bparties\b", r"hereby", r"processor shall", r"business associate", r"governing law",
                 r"معاہدہ"],
    "consent_form": [r"\bform\b", r"signature", r"date of birth", r"_{4,}", r"i consent", r"i authori[sz]e",
                     r"intake", r"دستخط", r"فارم"],
    "privacy_notice": [r"privacy (policy|notice)", r"notice of privacy practices", r"we collect", r"your rights",
                       r"رازداری|پرائیویسی", r"ہم کون سی معلومات"],
}


def _count(patterns, text) -> int:
    return sum(len(re.findall(p, text, flags=re.I)) for p in patterns)


def coordinator(state: AuditState, config) -> dict:
    ctx = ctx_of(config)
    out: dict = {}
    with timed(out, "coordinator"):
        text = state["doc_text"]
        head = text[:2500]
        doc_lang = detect_language(text[:4000])
        signal_counts = {fw: _count(p, text) for fw, p in SIGNALS.items()}
        type_counts = {t: _count(p, text) for t, p in TYPE_SIGNALS.items()}
        ctx.emit("Coordinator", f"Document language: {doc_lang}. Keyword signals: {signal_counts}")

        decision = llm.chat_json(
            f"FILE NAME: {state.get('filename', '')}\nKEYWORD SIGNALS (law: hits): {signal_counts}\n\n"
            f"DOCUMENT START:\n{head}",
            prompts.COORDINATOR_SCHEMA, system=prompts.COORDINATOR_SYSTEM, max_tokens=160)

        doc_type = state.get("requested_doc_type") or decision.get("doc_type")
        if doc_type not in TYPE_SIGNALS:
            doc_type = max(type_counts, key=type_counts.get)
        # A strong keyword signal overrides a weak LLM classification.
        best_kw = max(type_counts, key=type_counts.get)
        if type_counts[best_kw] >= 3 and type_counts.get(doc_type, 0) == 0 and not state.get("requested_doc_type"):
            doc_type = best_kw

        if state.get("requested_frameworks"):
            fws = [f for f in state["requested_frameworks"] if f in SIGNALS]
            why = "Frameworks chosen by the user."
        else:
            llm_fws = [f for f in decision.get("frameworks", []) if f in SIGNALS]
            strong = [fw for fw, n in signal_counts.items()
                      if n >= 2 or re.search(DECISIVE[fw], text, flags=re.I)]
            fws = sorted(set(llm_fws) | set(strong), key=list(SIGNALS).index)
            if not fws:
                fws = ["GDPR", "PDPB"]  # general data-protection baseline
            why = decision.get("reasoning", "")
        ctx.emit("Coordinator", f"Plan: audit a **{doc_type}** against **{', '.join(fws)}**")
        out.update({
            "doc_language": doc_lang, "doc_type": doc_type, "frameworks": fws, "plan_reasoning": why,
            "reflection_round": 0,
            "trace": [trace("Coordinator", f"Classified as {doc_type}; frameworks {fws}",
                            llm_decision=decision, signals=signal_counts, type_signals=type_counts)],
        })
    return out
