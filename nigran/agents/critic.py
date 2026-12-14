"""Agent 5 - Critic (reflection and hallucination guard).

Checks every auditor verdict against hard evidence:
* the quoted sentence must really exist in the document (fuzzy match);
* a "missing" verdict is doubtful when retrieval found the requirement's keywords;
* a "met" verdict is doubtful when retrieval found nothing related.
Doubtful items are sent back to the Auditor once (bounded reflection loop). After the
last round, unverifiable "met" verdicts are downgraded to "partial" so the report
never claims compliance on invented evidence.
"""
from __future__ import annotations

import re

from .. import config as settings
from .base import AuditState, ctx_of, timed, trace


def _norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"[^\w؀-ۿ']+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def verify_quote(quote: str, clauses: list[dict]) -> tuple[bool, str | None]:
    """Return (verified, clause_id) - is the quote really in the document?"""
    q = _norm(quote)
    if len(q) < 8:
        return False, None
    qt = q.split()
    best, best_id = 0.0, None
    for c in clauses:
        ct = _norm(c["text"])
        if q in ct:
            return True, c["id"]
        cs = set(ct.split())
        overlap = sum(t in cs for t in qt) / len(qt)
        if overlap > best:
            best, best_id = overlap, c["id"]
    return best >= 0.8, best_id if best >= 0.8 else None


# Wording that sounds like a commitment but states no concrete period, measure or mechanism.
VAGUE = re.compile(
    r"as long as (necessary|needed|required)|for business purposes|industry[- ]standard|take .{0,30}seriously|"
    r"reasonable (steps|measures|efforts)|from time to time|appropriate measures|best efforts|may update|"
    r"جب تک ضرورت|مناسب اقدامات", re.I)


def keyword_hits(req: dict, text: str) -> list[str]:
    low = (text or "").lower()
    return [k for k in req.get("keywords", []) if k.lower() in low]


def critic(state: AuditState, config) -> dict:
    ctx = ctx_of(config)
    out: dict = {}
    with timed(out, f"critic_round{state.get('reflection_round', 0) + 1}"):
        findings = {k: dict(v) for k, v in state["findings"].items()}
        rnd = state.get("reflection_round", 0)
        can_reflect = rnd < settings.MAX_REFLECTION_ROUNDS
        recheck: dict[str, str] = {}
        reqs = {r["id"]: r for r in state["requirements"]}
        clause_text = {c["id"]: c["text"] for c in state["clauses"]}
        english_doc = state.get("doc_language", "en") == "en"
        for rid, f in findings.items():
            ev = state["evidence"][rid]
            sig = ev["signals"]
            ok, cid = verify_quote(f.get("quote", ""), state["clauses"])
            f["quote_verified"] = ok
            if ok:
                f["evidence_clause"] = cid
            if f["round"] != rnd + 1:  # only review verdicts produced in this round
                continue
            if f["status"] in ("met", "partial") and not ok:
                recheck[rid] = ("Your quote was not found word-for-word in the document. Copy the exact sentence "
                                "from a passage, or change the status if no passage supports it.")
            elif f["status"] == "missing" and len(sig["keyword_hits"]) >= 2 and sig["max_similarity"] >= 0.45:
                recheck[rid] = (f"Retrieval found related wording ({', '.join(sig['keyword_hits'][:4])}). "
                                "Re-read every passage carefully before deciding the requirement is missing.")
            elif f["status"] == "met" and english_doc and ok and not keyword_hits(reqs[rid], clause_text.get(cid, "")):
                recheck[rid] = ("The quoted clause uses none of the legal terms this requirement is about. Confirm a "
                                "passage explicitly states the requirement, otherwise choose partial or missing.")

        if recheck and can_reflect:
            ctx.emit("Critic", f"Challenged {len(recheck)} verdict(s): {', '.join(recheck)} -> sending back to Auditor")
            out.update({"findings": findings, "recheck": recheck, "reflection_round": rnd + 1,
                        "trace": [trace("Critic", f"Requested re-check of {len(recheck)} items", items=recheck)]})
            return out

        # Final pass: enforce evidence-backed claims.
        downgraded = []
        for rid, f in findings.items():
            if f["status"] != "met":
                pass
            elif not f.get("quote_verified"):
                f["status"] = "partial"
                f["reason"] += " [Critic: downgraded - supporting quote could not be verified in the document.]"
                downgraded.append(rid)
            elif VAGUE.search(f.get("quote", "")):
                f["status"] = "partial"
                f["reason"] += (f" [Critic: downgraded - vague wording \"{VAGUE.search(f['quote']).group(0)}\" "
                                "is not a concrete commitment.]")
                downgraded.append(rid)
            elif english_doc and not keyword_hits(reqs[rid], clause_text.get(f.get("evidence_clause"), "")):
                f["status"] = "partial"
                f["reason"] += " [Critic: downgraded - evidence does not use the requirement's legal terms.]"
                downgraded.append(rid)
            if not f.get("quote_verified"):
                f["quote"] = ""
        msg = f"Verified all verdicts; downgraded {len(downgraded)} weak 'met' claim(s): {', '.join(downgraded)}" if downgraded \
            else "All verdicts verified against the document"
        ctx.emit("Critic", msg)
        out.update({"findings": findings, "recheck": {},
                    "trace": [trace("Critic", msg, downgraded=downgraded)]})
    return out


def route_after_critic(state: AuditState) -> str:
    return "auditor" if state.get("recheck") else "risk"
