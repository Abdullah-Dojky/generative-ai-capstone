"""Render an audit state as Markdown, standalone HTML or JSON."""
from __future__ import annotations

import html
import json

from .language import RISK, SEVERITY, STATUS, label, t
from .regulations.checklists import BY_ID, DOC_TYPES

ICON = {"met": "✅", "partial": "⚠️", "missing": "❌"}


def findings_rows(state: dict) -> list[dict]:
    lang = state.get("language", "en")
    rows = []
    clauses = {c["id"]: c for c in state.get("clauses", [])}
    for r in state.get("requirements", []):
        f = state["findings"][r["id"]]
        ev = state["evidence"][r["id"]]
        clause = clauses.get(f.get("evidence_clause") or "") if f.get("quote_verified") else None
        rows.append({
            "id": r["id"], "framework": r["framework"], "ref": r["detail"], "severity": r["severity"],
            "title": r["title"].get(lang, r["title"]["en"]), "status": f["status"],
            "status_label": label(STATUS, f["status"], lang), "severity_label": label(SEVERITY, r["severity"], lang),
            "quote": f.get("quote", ""), "clause": clause["id"] if clause else "",
            "clause_heading": clause["heading"] if clause else "",
            "reason": f.get("reason", ""), "fix": r["fix"].get(lang, r["fix"]["en"]),
            "law_text": ev["law"].get("text", ""), "law_url": ev["law"].get("url", ""),
            "rounds": f.get("round", 1), "previous_status": f.get("previous_status"),
            "top_passage": (ev["passages"][0]["text"] if ev["passages"] else ""),
        })
    return rows


def to_markdown(state: dict) -> str:
    lang = state.get("language", "en")
    s = state["scores"]
    lines = [f"# {t('report', lang)}: {state.get('filename', '')}", ""]
    lines += [f"**{t('doc_type', lang)}:** {DOC_TYPES[state['doc_type']].get(lang)}  ",
              f"**{t('frameworks', lang)}:** {', '.join(state['frameworks'])}  ",
              f"**{t('score', lang)}:** {s['overall']}/100 - {label(RISK, s['risk'], lang)}", ""]
    if state.get("quarantined"):
        lines += ["**⚠️ Text that tries to instruct the auditor was removed before the audit:**", ""]
        lines += [f"- “{q}”" for q in state["quarantined"]] + [""]
    lines += ["| Framework | Score | Risk | ✅ | ⚠️ | ❌ |", "|---|---|---|---|---|---|"]
    for fw, v in s["frameworks"].items():
        lines.append(f"| {fw} | {v['score']} | {label(RISK, v['risk'], lang)} | {v['met']} | {v['partial']} | {v['missing']} |")
    lines += ["", f"## {t('summary', lang)}", "", state.get("summary", ""), ""]
    lines += [f"## {t('priority', lang)}", ""]
    for i, rid in enumerate(state.get("priorities", [])[:7], 1):
        r = BY_ID[rid]
        lines.append(f"{i}. **[{label(SEVERITY, r['severity'], lang)}] {r['title'].get(lang)}** "
                     f"({r['framework']} {r['detail']}) - {r['fix'].get(lang)}")
    lines += ["", f"## {t('findings', lang)}", ""]
    for row in findings_rows(state):
        lines += [f"### {ICON[row['status']]} {row['title']} - {row['status_label']}",
                  f"*{row['framework']} {row['ref']} · {row['severity_label']}*", ""]
        lines.append(f"- **{t('evidence', lang)}:** " + (f"\"{row['quote']}\" ({row['clause']})" if row["quote"] else t("no_evidence", lang)))
        lines.append(f"- **{t('reason', lang)}:** {row['reason']}")
        if row["status"] != "met":
            lines.append(f"- **{t('fix', lang)}:** {row['fix']}")
        law = row["law_text"].split("\n", 1)[-1][:500].replace("\n", " ")
        lines += [f"- **{t('law', lang)}:** > {law}...", ""]
    lines += ["---", f"*{t('disclaimer', lang)}*",
              f"*Run time {state.get('elapsed', '?')} s · LLM calls {state.get('llm_stats', {}).get('llm_calls', '?')} · "
              f"Regulatory tools via {state.get('mcp_transport', '?')}*"]
    return "\n".join(lines)


def to_html(state: dict) -> str:
    """Self-contained HTML report (print it to PDF from the browser)."""
    import markdown_it  # bundled with streamlit's dependency `markdown-it-py`
    lang = state.get("language", "en")
    body = markdown_it.MarkdownIt("commonmark").enable("table").render(to_markdown(state))
    rtl = ' dir="rtl"' if lang == "ur" else ""
    return f"""<!DOCTYPE html><html lang="{'ur' if lang == 'ur' else 'en'}"{rtl}><head><meta charset="utf-8">
<title>{html.escape(t('report', lang))} - {html.escape(state.get('filename', ''))}</title>
<style>
body{{font-family:'Segoe UI','Noto Nastaliq Urdu','Jameel Noori Nastaleeq',system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#1f2937;line-height:1.6}}
h1{{color:#0f3d3e}} h2{{border-bottom:2px solid #e5e7eb;padding-bottom:.3rem;color:#0f3d3e}} h3{{margin-bottom:.2rem}}
table{{border-collapse:collapse}} td,th{{border:1px solid #d1d5db;padding:.35rem .7rem}} th{{background:#f3f4f6}}
blockquote{{color:#4b5563}} @media print{{body{{margin:0}}}}
</style></head><body>{body}</body></html>"""


def to_json(state: dict) -> str:
    keep = ["filename", "language", "doc_language", "doc_type", "frameworks", "plan_reasoning", "doc_profile",
            "scores", "priorities", "summary", "quarantined", "timings", "elapsed", "llm_stats", "mcp_transport"]
    data = {k: state.get(k) for k in keep}
    data["findings"] = findings_rows(state)
    if state.get("rewrite_drafts"):
        data["rewrite_drafts"] = state["rewrite_drafts"]
    return json.dumps(data, ensure_ascii=False, indent=1)
