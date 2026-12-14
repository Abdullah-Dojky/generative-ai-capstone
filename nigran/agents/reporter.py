"""Agent 7 - Report Writer.

Writes the executive summary in the user's language (English, Urdu or Roman Urdu)
from the verified findings only. Structured parts of the report (statuses, titles,
fixes) are already localised in the checklist, so the model only writes prose.
A language check catches replies in the wrong script and falls back to a template.
"""
from __future__ import annotations

import re

from .. import config as settings, llm
from ..language import RISK, SEVERITY, STATUS, WRITE_IN, label
from ..regulations.checklists import BY_ID, DOC_TYPES
from . import prompts
from .base import AuditState, ctx_of, timed, trace


def urdu_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    return sum("؀" <= c <= "ۿ" for c in letters) / max(1, len(letters))


FOREIGN_SCRIPT = re.compile(r"[\u0400-\u04ff\u0900-\u0dff\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")


def language_ok(text: str, lang: str) -> bool:
    """Right script for the language, and no stray Cyrillic / Devanagari / CJK fragments."""
    if not text or FOREIGN_SCRIPT.search(text):
        return False
    return urdu_ratio(text) > 0.75 if lang == "ur" else urdu_ratio(text) < 0.1


def clean_summary(text: str) -> str:
    text = re.sub(r"^\s*(#+|\*\*)[^\n]*\n", "", text.strip())  # drop a title line
    return text.replace("**", "").strip()


def template_summary(state: AuditState, lang: str) -> str:
    s = state["scores"]
    c = s["counts"]
    top = [BY_ID[r]["title"].get(lang, BY_ID[r]["title"]["en"]) for r in state["priorities"][:3]]
    fws = ", ".join(state["frameworks"])
    risk = label(RISK, s["risk"], lang)
    if lang == "ur":
        return (f"اس دستاویز کو {fws} کے مطابق جانچا گیا۔ مجموعی تعمیلی اسکور {s['overall']}/100 ہے ({risk})۔ "
                f"{c['met']} تقاضے پورے، {c['partial']} جزوی اور {c['missing']} غیر موجود ہیں۔ "
                f"سب سے پہلے یہ درست کریں: {'، '.join(top)}۔")
    if lang == "roman":
        return (f"Is document ko {fws} ke mutabiq check kiya gaya. Majmooi compliance score {s['overall']}/100 hai ({risk}). "
                f"{c['met']} taqazay pooray, {c['partial']} juzvi aur {c['missing']} maujood nahi hain. "
                f"Sab se pehle ye theek karein: {', '.join(top)}.")
    return (f"The document was audited against {fws}. Overall compliance score is {s['overall']}/100 ({risk}). "
            f"{c['met']} requirements are met, {c['partial']} partially met and {c['missing']} missing. "
            f"Fix first: {'; '.join(top)}.")


def report_writer(state: AuditState, config) -> dict:
    ctx = ctx_of(config)
    out: dict = {}
    with timed(out, "report_writer"):
        lang = state.get("language", "en")
        s = state["scores"]
        f = state["findings"]
        gaps = "\n".join(
            f"- [{BY_ID[r]['severity']}] {BY_ID[r]['framework']} {BY_ID[r]['detail']}: {BY_ID[r]['title']['en']} "
            f"-> {f[r]['status']}" for r in state["priorities"][:6]) or "- none"
        facts = (f"Document: {state.get('filename')} ({DOC_TYPES[state['doc_type']]['en']})\n"
                 f"Laws checked: {', '.join(state['frameworks'])}\n"
                 f"Overall score: {s['overall']}/100, risk: {s['risk']}\n"
                 f"Per law: " + "; ".join(f"{k} {v['score']}/100" for k, v in s["frameworks"].items()) + "\n"
                 f"Counts: {s['counts']['met']} met, {s['counts']['partial']} partial, {s['counts']['missing']} missing\n"
                 f"Most important gaps:\n{gaps}")
        model = settings.writer_model(lang)
        ctx.emit("Report Writer", f"Writing executive summary in {lang} with {model}...")
        summary, ok = "", False
        for attempt in range(2):  # one retry at temperature 0 if the script check fails
            try:
                summary = clean_summary(llm.chat(
                    f"FACTS:\n{facts}\n\n{WRITE_IN[lang]}", system=prompts.SUMMARY_SYSTEM, model=model,
                    max_tokens=320 if lang == "ur" else 220, temperature=0.2 if attempt == 0 else 0.0))
            except Exception as e:  # noqa: BLE001
                ctx.emit("Report Writer", f"LLM failed ({e})")
                break
            ok = language_ok(summary, lang)
            if ok:
                break
            ctx.emit("Report Writer", "Language check failed (wrong or mixed script); retrying...")
        if not ok:
            ctx.emit("Report Writer", "Using the verified template summary")
            summary = template_summary(state, lang)
        out.update({"summary": summary,
                    "trace": [trace("Report Writer", "Executive summary written",
                                    model=model, language=lang, template_fallback=not ok)]})
    return out


__all__ = ["report_writer", "template_summary", "STATUS", "SEVERITY"]
