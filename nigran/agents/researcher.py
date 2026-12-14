"""Agent 3 - Regulatory Researcher (multi-source RAG).

For every requirement that applies, it gathers two kinds of evidence:
* LAW  - the exact provision text, fetched from the regulatory knowledge base
         through the MCP server (`get_checklist`, `search_regulations`);
* DOC  - the most relevant clauses of the uploaded document (hybrid retrieval with
         English + Urdu query variants, so Urdu documents are searched too).
It also computes cheap retrieval signals (keyword hits, similarity) that the
Critic later uses to challenge doubtful verdicts.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .base import AuditState, ctx_of, timed, trace


def keyword_hits(req: dict, text: str) -> list[str]:
    low = text.lower()
    return [k for k in req.get("keywords", []) if k.lower() in low]


def research_one(ctx, req: dict) -> dict:
    urdu_kw = [k for k in req.get("keywords", []) if any("\u0600" <= ch <= "\u06ff" for ch in k)]
    extra = [req["must"]] + ([" ".join(urdu_kw)] if urdu_kw else [])
    hits = ctx.doc_index.search(req["query"], k=6, extra_queries=extra)
    # Rerank: passages containing the requirement's legal keywords first (fusion alone can bury
    # the one clause that uses the exact term), then by fused retrieval score.
    top = max((h.score for h in hits), default=1.0) or 1.0
    ranked = sorted(hits, key=lambda h: -(h.score / top + 0.25 * min(len(keyword_hits(req, h.text)), 3)))
    passages = [{"id": h.id, "text": h.text, "similarity": round(h.dense, 3),
                 "keywords": keyword_hits(req, h.text)} for h in ranked[:3]]
    key = (req["framework"], req["ref"], req["id"])
    if key not in ctx.law_cache:
        res = ctx.tools.call("search_regulations", query=req["must"], framework=req["framework"],
                             ref=req["ref"], top_k=1)
        top_law = (res.get("results") or [{}])[0]
        ctx.law_cache[key] = {"ref": req["ref"], "detail": req["detail"], "title": top_law.get("title", ""),
                              "text": top_law.get("text", ""), "url": top_law.get("url", "")}
    all_kw = sorted({k for h in hits for k in keyword_hits(req, h.text)})
    return {
        "passages": passages,
        "law": ctx.law_cache[key],
        "signals": {"keyword_hits": all_kw,
                    "max_similarity": round(max((h.dense for h in hits), default=0.0), 3)},
    }


def regulatory_researcher(state: AuditState, config) -> dict:
    ctx = ctx_of(config)
    out: dict = {}
    with timed(out, "regulatory_researcher"):
        reqs: list[dict] = []
        for fw in state["frameworks"]:
            res = ctx.tools.call("get_checklist", framework=fw, doc_type=state["doc_type"])
            reqs.extend(res.get("requirements", []))
        ctx.emit("Regulatory Researcher",
                 f"Fetched {len(reqs)} requirements via MCP; retrieving law text and document evidence...")
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda r: research_one(ctx, r), reqs))
        evidence = {r["id"]: e for r, e in zip(reqs, results)}
        out.update({
            "requirements": reqs, "evidence": evidence,
            "trace": [trace("Regulatory Researcher", f"Evidence gathered for {len(reqs)} requirements",
                            mcp_transport=getattr(ctx.tools, "transport", "?"))],
        })
    return out
