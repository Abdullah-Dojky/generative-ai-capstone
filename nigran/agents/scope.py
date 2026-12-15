"""Optional Coordinator preview before committing to an audit scope."""
from __future__ import annotations

import re

from .base import AuditContext
from .coordinator import DECISIVE, SIGNALS, coordinator


def preview_scope(text: str, filename: str) -> dict:
    """Suggest a scope and surface verbatim signals, including nearby qualifiers."""
    plan = coordinator({"doc_text": text, "filename": filename},
                       {"configurable": {"ctx": AuditContext(tools=None)}})
    counts = plan["trace"][0]["signals"]
    rows = []
    for framework in plan["frameworks"]:
        pattern = "|".join([DECISIVE[framework], *SIGNALS[framework]])
        excerpts = []
        for line in text.splitlines():
            hit = re.search(pattern, line, flags=re.I)
            if not hit:
                continue
            start = max(0, hit.start() - 90)
            end = min(len(line), max(hit.end() + 110, start + 180))
            excerpt = line[start:end].strip()
            if excerpt not in excerpts:
                excerpts.append(excerpt)
            if len(excerpts) == 2:
                break
        rows.append({"framework": framework, "keyword_hits": counts[framework], "excerpts": excerpts})
    return {"doc_type": plan["doc_type"], "frameworks": plan["frameworks"], "signals": rows}
