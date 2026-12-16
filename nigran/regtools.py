"""The regulatory toolset, implemented once and exposed two ways:

* through the MCP server (`mcp_server.py`) - the normal path: agents are MCP clients;
* in-process (`LocalRegulatoryTools`) - used inside the MCP server itself, by tests,
  and as an automatic fallback if the MCP subprocess cannot start.

Every function returns plain JSON-serialisable data.
"""
from __future__ import annotations

import datetime as dt

from .kb import get_kb
from .regulations import checklists, fetchers


def list_frameworks() -> dict:
    kb = get_kb()
    return {"frameworks": kb.stats(), "document_types": checklists.DOC_TYPES}


def search_regulations(query: str, framework: str | None = None, ref: str | None = None, top_k: int = 5) -> dict:
    hits = get_kb().search(query, framework=framework or None, ref=ref or None, k=max(1, min(int(top_k), 15)))
    return {"query": query, "results": [
        {"framework": h.meta["framework"], "ref": h.meta["ref"], "title": h.meta["title"], "url": h.meta.get("url", ""),
         "text": h.text, "similarity": round(h.dense, 3), "score": round(h.score, 4)} for h in hits]}


def get_provision(framework: str, ref: str, max_chars: int = 6000) -> dict:
    p = get_kb().get_provision(framework, ref)
    if not p:
        return {"error": f"Provision {framework} {ref} not found"}
    text = p["text"]
    return {**{k: p.get(k, "") for k in ("framework", "ref", "title", "url", "group", "source", "fetched", "amended")},
            "text": text[:max_chars], "truncated": len(text) > max_chars}


def get_checklist(framework: str | None = None, doc_type: str | None = None) -> dict:
    items = checklists.get_checklist(framework, doc_type)
    return {"count": len(items), "requirements": items}


def check_for_updates(framework: str | None = None) -> dict:
    """Ask the live sources whether the law changed since it was indexed."""
    kb = get_kb()
    man = kb.manifest()
    out = {}
    for fw in [framework.upper()] if framework else list(fetchers.FETCHERS):
        info = man.get(fw, {})
        entry = {"indexed": info.get("indexed", "never"), "source": fetchers.FRAMEWORKS[fw]["source"]}
        if fw == "HIPAA":
            try:
                latest = max(fetchers.ecfr_latest_date("160"), fetchers.ecfr_latest_date("164"))
                entry["latest_amendment_online"] = latest
                entry["amendment_indexed"] = info.get("amended", "")
                entry["update_available"] = bool(latest and latest > (info.get("amended") or ""))
            except Exception as e:  # offline
                entry["error"] = f"live check failed: {e}"
        else:
            entry["note"] = ("GDPR text is stable (consolidated 2016/679)." if fw == "GDPR"
                             else "Draft bill; re-sync when the enacted Act is published.")
            entry["update_available"] = False
        out[fw] = entry
    return {"checked": dt.datetime.now().isoformat(timespec="seconds"), "frameworks": out}


def sync_regulations(framework: str | None = None, refresh: bool = True) -> dict:
    """Re-download from the live source and re-index anything that changed."""
    fws = [framework.upper()] if framework else None
    return {"result": get_kb().build(frameworks=fws, refresh=refresh, progress=lambda *_: None)}


def scan_website(url: str) -> dict:
    """Open a public website like a first-time visitor and record what it does."""
    from .website import scan_website as scan
    return scan(url, timeout=110)


TOOLS = {
    "scan_website": scan_website,
    "list_frameworks": list_frameworks,
    "search_regulations": search_regulations,
    "get_provision": get_provision,
    "get_checklist": get_checklist,
    "check_for_updates": check_for_updates,
    "sync_regulations": sync_regulations,
}


class LocalRegulatoryTools:
    transport = "in-process"

    def call(self, name: str, **kwargs) -> dict:
        return TOOLS[name](**kwargs)

    def close(self):
        pass
