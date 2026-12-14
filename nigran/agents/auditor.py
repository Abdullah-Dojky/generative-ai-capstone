"""Agent 4 - Compliance Auditor.

Judges each requirement against the retrieved document passages with a small local
LLM, using constrained JSON output (passage id, exact quote, reason, status).
Requirements run in parallel. On a reflection round it only re-judges the items the
Critic flagged, with more context and the Critic's note.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from .. import config as settings, llm
from . import prompts
from .base import AuditState, ctx_of, timed, trace


def judge(req: dict, passages: list[dict], critic_note: str = "") -> dict:
    ps = [(p["id"], p["text"]) for p in passages]
    out = llm.chat_json(prompts.auditor_prompt(req, ps, critic_note), prompts.AUDITOR_SCHEMA,
                        system=prompts.AUDITOR_SYSTEM, max_tokens=220)
    status = out.get("status") if out.get("status") in ("met", "partial", "missing") else "missing"
    return {"status": status, "method": "llm", "quote": (out.get("quote") or "").strip(), "passage": (out.get("passage") or "").strip(),
            "reason": (out.get("reason") or "").strip() or "The model returned no reason."}


ABSENCE_SIMILARITY = 0.40


def clearly_absent(evidence: dict) -> bool:
    """Absence detector: no retrieved passage uses any of the requirement's legal keywords (English or
    Urdu) and nothing is semantically close -> the topic is not in the document. Skips the LLM call."""
    sig = evidence["signals"]
    return not sig["keyword_hits"] and sig["max_similarity"] < ABSENCE_SIMILARITY


def compliance_auditor(state: AuditState, config) -> dict:
    ctx = ctx_of(config)
    out: dict = {}
    rnd = state.get("reflection_round", 0)
    name = "compliance_auditor" if not rnd else f"compliance_auditor_round{rnd + 1}"
    with timed(out, name):
        findings = dict(state.get("findings") or {})
        recheck = state.get("recheck") or {}
        reqs = {r["id"]: r for r in state["requirements"]}
        todo = list(recheck) if rnd else list(reqs)
        ctx.emit("Compliance Auditor", f"Judging {len(todo)} requirements with {settings.LLM_MODEL}"
                 + (" (re-check requested by Critic)" if rnd else "") + "...")

        def work(rid):
            ev = state["evidence"][rid]
            passages = ev["passages"]
            if not rnd and clearly_absent(ev):
                return rid, {"status": "missing", "quote": "", "passage": "none", "method": "absence-detector",
                             "reason": "No passage in the document mentions this topic (no matching legal terms, "
                                       f"best similarity {ev['signals']['max_similarity']:.2f})."}, passages
            if rnd:  # wider context on re-check
                more = ctx.doc_index.search(reqs[rid]["must"], k=6, extra_queries=[reqs[rid]["query"]])
                seen = {p["id"] for p in passages}
                passages = passages + [{"id": h.id, "text": h.text, "similarity": round(h.dense, 3)}
                                       for h in more if h.id not in seen][:3]
            return rid, judge(reqs[rid], passages, recheck.get(rid, "")), passages

        done = 0
        with ThreadPoolExecutor(max_workers=max(1, settings.LLM_WORKERS)) as pool:
            futures = [pool.submit(work, rid) for rid in todo]
            for fut in as_completed(futures):
                rid, verdict, passages = fut.result()
                prev = findings.get(rid)
                findings[rid] = {**verdict, "id": rid, "round": rnd + 1, "passages_seen": [p["id"] for p in passages],
                                 "previous_status": prev["status"] if prev else None}
                done += 1
                ctx.emit("Compliance Auditor",
                         f"[{done}/{len(todo)}] {rid}: **{verdict['status']}**"
                         + (f" (was {prev['status']})" if prev and prev["status"] != verdict["status"] else ""))
        out.update({"findings": findings, "recheck": {},
                    "trace": [trace("Compliance Auditor", f"Round {rnd + 1}: judged {len(todo)} requirements")]})
    return out
