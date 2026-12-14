"""Agent 8 - Compliance Q&A (multi-agent, multi-source RAG chat).

    question (English / Urdu / Roman Urdu)
      -> Language agent   : detect language; translate Urdu / Roman Urdu to English for retrieval
      -> Router agent     : pick sources (law via MCP, the uploaded document, the audit findings)
                            and which frameworks to search
      -> Retriever agents : one per source, run in parallel
      -> Answer agent     : grounded answer with [n] citations, written in the user's language,
                            streamed token by token
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .. import config, llm
from ..language import WRITE_IN, detect_language
from ..regulations.checklists import BY_ID
from . import prompts, translator

FW_PATTERNS = {
    "GDPR": r"gdpr|europe|\beu\b|eea|article\s*\d+|art\.\s*\d+",
    "HIPAA": r"hipaa|phi\b|health|patient|medical|clinic|hospital|§\s*164|hhs",
    "PDPB": r"pdpb|pakistan|cnic|nadra|commission|bill 2023",
}
DOC_PATTERN = (r"\b(my|our|this|the uploaded)\s+(document|policy|form|contract|agreement|notice|file)\b|"
               r"\b(mera|meri|mere|hamara|hamari|hamare|is)\s+(document|policy|form|contract|agreement)\b|"
               r"میرا|میری|ہمارا|ہماری|دستاویز|فارم|معاہدہ|پالیسی")
FINDING_PATTERN = r"score|risk|fix|gap|missing|compliant|audit|report|finding|islah|theek|خطرہ|اسکور|اصلاح|رپورٹ"


@dataclass
class QAResult:
    language: str
    english_query: str
    route: dict
    sources: list[dict] = field(default_factory=list)
    stream: object = None


def translate_to_english(text: str) -> str:
    return llm.chat(text, system=prompts.TRANSLATE_TO_EN, model=config.FAST_MODEL, max_tokens=120).strip().strip('"')


def route(question_en: str, original: str, audit: dict | None, has_doc: bool) -> dict:
    q = f"{question_en} {original}".lower()
    fws = [fw for fw, p in FW_PATTERNS.items() if re.search(p, q, flags=re.I)]
    if not fws and audit:
        fws = list(audit.get("frameworks", []))
    use_doc = has_doc and bool(re.search(DOC_PATTERN, q, flags=re.I))
    use_findings = bool(audit) and (use_doc or bool(re.search(FINDING_PATTERN, q, flags=re.I)))
    return {"frameworks": fws or ["GDPR", "HIPAA", "PDPB"], "law": True, "document": use_doc or (has_doc and not fws),
            "findings": use_findings}


def _finding_sources(question_en: str, audit: dict, k: int = 4) -> list[dict]:
    words = set(re.findall(r"[a-z]{4,}", question_en.lower()))
    scored = []
    for rid, f in audit.get("findings", {}).items():
        r = BY_ID[rid]
        text = f"{r['title']['en']} {r['must']} {' '.join(r['keywords'])}".lower()
        overlap = sum(w in text for w in words)
        weight = {"missing": 2, "partial": 1, "met": 0}[f["status"]]
        scored.append((overlap * 3 + weight, rid, f))
    scored.sort(reverse=True)
    out = []
    for _, rid, f in scored[:k]:
        r = BY_ID[rid]
        out.append({"kind": "finding", "label": f"Audit finding {rid}",
                    "text": f"{r['framework']} {r['detail']} - {r['title']['en']}: {f['status'].upper()}. "
                            f"{f['reason']} Fix: {r['fix']['en']}"})
    return out


def answer(question: str, *, tools, doc_index=None, audit: dict | None = None, history: list[dict] | None = None,
           language: str | None = None) -> QAResult:
    lang = language or detect_language(question)
    q_en = question if lang == "en" else translate_to_english(question)
    rt = route(q_en, question, audit, doc_index is not None)

    def law_search(fw):
        res = tools.call("search_regulations", query=q_en, framework=fw, top_k=3 if len(rt["frameworks"]) > 1 else 4)
        return [{"kind": "law", "label": f"{r['framework']} {r['ref']} - {r['title']}", "text": r["text"],
                 "url": r.get("url", ""), "similarity": r["similarity"]} for r in res.get("results", [])]

    jobs = {fw: (law_search, fw) for fw in rt["frameworks"]}
    sources: list[dict] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {k: pool.submit(fn, arg) for k, (fn, arg) in jobs.items()}
        doc_hits = doc_index.search(q_en, k=3, extra_queries=[question] if lang != "en" else None) \
            if rt["document"] and doc_index is not None else []
        law = [s for f in futs.values() for s in f.result()]
    # Keep the best 2 passages of every framework searched, then fill up to 6 by similarity, so one law
    # cannot crowd out another (e.g. PDPB's 14-day erasure deadline next to GDPR Art. 17).
    by_fw: dict[str, list] = {}
    for s_ in sorted(law, key=lambda s_: -s_["similarity"]):
        by_fw.setdefault(s_["label"].split()[0], []).append(s_)
    picked = [x for lst in by_fw.values() for x in lst[:2]]
    picked += [x for x in sorted(law, key=lambda s_: -s_["similarity"]) if x not in picked][: max(0, 6 - len(picked))]
    sources += picked
    sources += [{"kind": "document", "label": f"Your document, clause {h.id}", "text": h.text} for h in doc_hits]
    if rt["findings"] and audit:
        sources += _finding_sources(q_en, audit)

    ctx = "\n\n".join(f"[{i}] ({s['label']})\n{s['text'][:900]}" for i, s in enumerate(sources, 1))
    msgs = [{"role": m["role"], "content": m["content"][:600]} for m in (history or [])[-4:]]
    msgs.append({"role": "user", "content": f"CONTEXT:\n{ctx}\n\nQUESTION: {q_en}\n\n{WRITE_IN['en']}"})
    # The small model reasons and cites best in English, so it always answers in English. For Urdu and
    # Roman Urdu the Translator agent then rewrites that grounded answer (keeping the [n] citations).
    english = llm.chat_stream(msgs, system=prompts.QA_SYSTEM, model=config.LLM_MODEL, max_tokens=320)
    if lang == "en":
        stream = english
    else:
        def stream():
            text = "".join(english)
            yield from translator.translate_stream(text, lang)
        stream = stream()
    return QAResult(language=lang, english_query=q_en, route=rt, sources=sources, stream=stream)
