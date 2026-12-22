"""Nigran AI - Streamlit control panel.

    streamlit run app.py        (or: python run.py, which also starts the fast Ollama server)
"""
from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

import streamlit as st

from nigran import config, llm
from nigran.evaluation import dashboard_row
from nigran.language import LANGS, RISK, STATUS, is_rtl, label, t
from nigran.regulations.checklists import BY_ID, DOC_TYPES

st.set_page_config(page_title="Nigran AI - Compliance Audit Agent", page_icon="🛡️", layout="wide")

# ----------------------------------------------------------------------------- app-specific text
TXT = {
    "lang": {"en": "Language", "ur": "زبان", "roman": "Zaban"},
    "tab_audit": {"en": "🔍 Audit a document", "ur": "🔍 دستاویز کا آڈٹ", "roman": "🔍 Document ka audit"},
    "tab_real": {"en": "🔎 Reality Check", "ur": "🔎 سچائی کی جانچ", "roman": "🔎 Sachai ki jaanch"},
    "real_intro": {"en": "A policy can look perfect and still be untrue. Enter a website: Nigran opens it like a first-time visitor, records which companies receive data, and compares that with the site's own privacy policy.",
                   "ur": "پالیسی دیکھنے میں مکمل ہو کر بھی غلط ہو سکتی ہے۔ ویب سائٹ کا پتہ لکھیں: نگران اسے نئے صارف کی طرح کھولتا ہے، دیکھتا ہے کہ ڈیٹا کن کمپنیوں کو جاتا ہے، اور اس کا موازنہ ویب سائٹ کی اپنی پرائیویسی پالیسی سے کرتا ہے۔",
                   "roman": "Policy dekhne mein mukammal ho kar bhi jhooti ho sakti hai. Website likhein: Nigran usay naye visitor ki tarah kholta hai, dekhta hai ke data kin companies ko jata hai, aur is ka muqabla website ki apni privacy policy se karta hai."},
    "real_run": {"en": "Check this website", "ur": "ویب سائٹ چیک کریں", "roman": "Website check karein"},
    "real_demo": {"en": "Use the demo clinic", "ur": "نمونہ کلینک آزمائیں", "roman": "Demo clinic try karein"},
    "real_tracking": {"en": "Tracking companies", "ur": "ٹریکنگ کمپنیاں", "roman": "Tracking companies"},
    "real_named": {"en": "Named in the policy", "ur": "پالیسی میں نام موجود", "roman": "Policy mein naam"},
    "real_hidden": {"en": "Not disclosed", "ur": "ظاہر نہیں کی گئیں", "roman": "Zahir nahi ki gayin"},
    "real_broken": {"en": "Broken promises", "ur": "ٹوٹے ہوئے وعدے", "roman": "Toote hue waday"},
    "real_did": {"en": "What the website did", "ur": "ویب سائٹ نے کیا کیا", "roman": "Website ne kya kiya"},
    "real_says": {"en": "What the policy says", "ur": "پالیسی کیا کہتی ہے", "roman": "Policy kya kehti hai"},
    "real_nothing": {"en": "Nothing about this.", "ur": "اس بارے میں کچھ نہیں۔", "roman": "Is bare mein kuch nahi."},
    "real_draft": {"en": "Suggested policy section (built only from the recorded facts)", "ur": "پالیسی کے لیے تجویز کردہ حصہ (صرف ریکارڈ شدہ حقائق سے)", "roman": "Policy ke liye tajweez karda hissa (sirf recorded facts se)"},
    "real_audit": {"en": "Audit this policy against the laws", "ur": "اس پالیسی کا قوانین کے مطابق آڈٹ کریں", "roman": "Is policy ka qawaneen ke mutabiq audit karein"},
    "tab_chat": {"en": "💬 Ask Nigran", "ur": "💬 نگران سے پوچھیں", "roman": "💬 Nigran se poochein"},
    "tab_laws": {"en": "📚 Regulations", "ur": "📚 قوانین", "roman": "📚 Qawaneen"},
    "tab_how": {"en": "🧠 How it works", "ur": "🧠 یہ کیسے کام کرتا ہے", "roman": "🧠 Ye kaise kaam karta hai"},
    "upload": {"en": "Upload a document (PDF, DOCX, TXT, MD, HTML)", "ur": "دستاویز اپ لوڈ کریں (PDF, DOCX, TXT, MD, HTML)",
               "roman": "Document upload karein (PDF, DOCX, TXT, MD, HTML)"},
    "or_sample": {"en": "...or try a sample document", "ur": "...یا نمونے کی دستاویز آزمائیں", "roman": "...ya sample document try karein"},
    "run": {"en": "Run compliance audit", "ur": "تعمیلی آڈٹ شروع کریں", "roman": "Compliance audit shuru karein"},
    "auto": {"en": "Auto (Coordinator decides)", "ur": "خودکار (کوآرڈینیٹر فیصلہ کرے)", "roman": "Auto (Coordinator faisla kare)"},
    "agents_working": {"en": "Agents at work...", "ur": "ایجنٹس کام کر رہے ہیں...", "roman": "Agents kaam kar rahe hain..."},
    "done": {"en": "Audit complete", "ur": "آڈٹ مکمل", "roman": "Audit mukammal"},
    "ask_ph": {"en": "Ask about GDPR, HIPAA, Pakistan's PDPB or your document...",
               "ur": "GDPR، HIPAA، پاکستان کے PDPB یا اپنی دستاویز کے بارے میں پوچھیں...",
               "roman": "GDPR, HIPAA, Pakistan ke PDPB ya apne document ke bare mein poochein..."},
    "sources": {"en": "Sources", "ur": "حوالہ جات", "roman": "Hawala jaat"},
    "download": {"en": "Download report", "ur": "رپورٹ ڈاؤن لوڈ کریں", "roman": "Report download karein"},
    "filter": {"en": "Show", "ur": "دکھائیں", "roman": "Dikhayein"},
    "gaps_only": {"en": "Gaps only", "ur": "صرف خامیاں", "roman": "Sirf khamiyan"},
    "all": {"en": "All", "ur": "سب", "roman": "Sab"},
    "trace": {"en": "Agent trace & MCP tool calls", "ur": "ایجنٹ ٹریس اور MCP کالز", "roman": "Agent trace aur MCP calls"},
    "examples": {"en": "Try:", "ur": "مثالیں:", "roman": "Misalein:"},
}


def L(key: str) -> str:
    d = TXT.get(key)
    return (d.get(lang) or d["en"]) if d else t(key, lang)


EXAMPLES = {
    "en": ["How fast must a data breach be reported under GDPR and Pakistan's PDPB?",
           "What must a HIPAA authorization form contain?", "What should I fix first in my document?"],
    "ur": ["ڈیٹا لیک ہونے کی صورت میں کتنے گھنٹوں میں اطلاع دینی ضروری ہے؟",
           "بچوں کا ڈیٹا جمع کرنے کے لیے کیا شرائط ہیں؟", "میری دستاویز میں سب سے پہلے کیا درست کروں؟"],
    "roman": ["Kya customer apna data delete karwa sakta hai? Kitne din mein?",
              "HIPAA authorization form mein kya kya hona chahiye?", "Mere document mein sab se pehle kya theek karun?"],
}

# ----------------------------------------------------------------------------- styling
st.markdown("""
<style>
:root{--navy:#1D3A66;--deep:#12284B;--gold:#B8892B;--gold2:#E9C872;--cream:#FBF4DE;--line:#DDE3EC;--ink:#1F2937;--muted:#5B6779}
html,body,[class*="css"],.stApp{font-family:'Segoe UI',system-ui,sans-serif}
.block-container{padding-top:1.6rem;padding-bottom:3rem;max-width:1180px}
header[data-testid="stHeader"]{background:transparent}
#MainMenu,footer,[data-testid="stStatusWidget"],[data-testid="stDecoration"]{visibility:hidden;height:0}
h1,h2,h3,h4{font-family:'Bahnschrift','Segoe UI',sans-serif;color:var(--deep);letter-spacing:.1px}
/* header */
.hero{position:relative;background:linear-gradient(120deg,var(--deep) 0%,var(--navy) 70%,#2A4F86 100%);color:#fff;padding:1.5rem 1.8rem 1.35rem;border-radius:16px;
 margin-bottom:1.1rem;box-shadow:0 10px 30px rgba(18,40,75,.18);overflow:hidden;border-bottom:4px solid var(--gold)}
.hero:after{content:"";position:absolute;right:-60px;top:-60px;width:220px;height:220px;border-radius:50%;background:radial-gradient(circle,rgba(233,200,114,.22),transparent 70%)}
.hero .brand{display:flex;align-items:baseline;gap:.8rem;flex-wrap:wrap}
.hero h1{color:#fff;margin:0;font-size:2.05rem;font-weight:700;line-height:1.1}
.hero .ur{font-family:'Urdu Typesetting','Jameel Noori Nastaleeq',serif;color:var(--gold2);font-size:2.1rem;line-height:1}
.hero .kicker{color:var(--gold2);font:600 .78rem 'Bahnschrift','Segoe UI';letter-spacing:.14em;text-transform:uppercase;margin-bottom:.35rem}
.hero p{margin:.5rem 0 .8rem;opacity:.9;max-width:780px;font-size:1rem;line-height:1.5}
.chips span{display:inline-block;margin:.15rem .35rem .15rem 0;padding:.22rem .7rem;border-radius:999px;font-size:.78rem;background:rgba(255,255,255,.1);
 border:1px solid rgba(233,200,114,.45);color:#F5E7C4}
/* tabs */
.stTabs [data-baseweb="tab-list"]{gap:.35rem;border-bottom:1px solid var(--line)}
.stTabs [data-baseweb="tab"]{height:2.7rem;padding:0 1rem;border-radius:10px 10px 0 0;font-weight:600;color:var(--muted)}
.stTabs [aria-selected="true"]{color:var(--deep)!important;background:#fff}
.stTabs [data-baseweb="tab-highlight"]{background:var(--gold);height:3px}
.stTabs [data-baseweb="tab-panel"]{padding-top:1.2rem}
/* cards */
[data-testid="stMetric"]{background:#fff;border:1px solid var(--line);border-top:3px solid var(--navy);border-radius:12px;padding:.85rem 1rem;box-shadow:0 2px 6px rgba(18,40,75,.05)}
[data-testid="stMetricLabel"] p{color:var(--muted);font-size:.8rem;text-transform:uppercase;letter-spacing:.05em;font-weight:600}
[data-testid="stMetricValue"]{color:var(--deep);font-family:'Bahnschrift','Segoe UI';font-weight:700}
[data-testid="stExpander"] details{background:#fff;border:1px solid var(--line);border-radius:12px}
[data-testid="stExpander"] summary:hover{color:var(--navy)}
[data-testid="stFileUploaderDropzone"]{background:#fff;border:1.5px dashed #B7C3D6;border-radius:12px}
.stButton>button,.stDownloadButton>button{border-radius:10px;font-weight:600;border:1px solid #C9D3E2}
.stButton>button[kind="primary"]{background:linear-gradient(120deg,var(--deep),var(--navy));border:0;box-shadow:0 4px 12px rgba(29,58,102,.25)}
.stButton>button[kind="primary"]:hover{background:var(--gold);color:#fff}
.stButton>button[kind="primary"] p{color:#fff}
.stButton>button[kind="primary"]:disabled{background:#C9D3E2;box-shadow:none}.stButton>button[kind="primary"]:disabled p{color:#5B6779}
[data-testid="stProgress"] div[role="progressbar"]>div>div{background:var(--gold)}
[data-testid="stAlert"]{border-radius:12px}
hr{border-color:var(--line)}
/* sidebar */
[data-testid="stSidebar"]{background:linear-gradient(180deg,var(--deep),#17325C);}
[data-testid="stSidebar"] *{color:#E6ECF5}
[data-testid="stSidebar"] code{background:rgba(255,255,255,.1);color:var(--gold2)}
[data-testid="stSidebar"] .stButton>button{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.25)}
[data-testid="stSidebar"] .stButton>button p{color:#fff}
[data-testid="stSidebar"] hr{border-color:rgba(255,255,255,.15)}
.side-h{font:600 .74rem 'Bahnschrift','Segoe UI';letter-spacing:.14em;text-transform:uppercase;color:var(--gold2)!important;margin:.2rem 0 .5rem}
.stat{display:flex;justify-content:space-between;align-items:center;padding:.38rem 0;border-bottom:1px solid rgba(255,255,255,.08);font-size:.86rem}
.stat b{font-weight:500}.stat i{font-style:normal;font-size:.76rem;color:var(--gold2)!important;font-family:Consolas,monospace}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#4ADE80;margin-right:.5rem;box-shadow:0 0 0 3px rgba(74,222,128,.18)}
.dot.off{background:#F87171;box-shadow:0 0 0 3px rgba(248,113,113,.2)}
/* existing pieces */
.urdu, .urdu *{direction:rtl;text-align:right;font-family:'Jameel Noori Nastaleeq','Noto Nastaliq Urdu','Urdu Typesetting','Segoe UI',sans-serif;line-height:2.1;font-size:1.08rem}
.pill{display:inline-block;padding:.14rem .6rem;border-radius:999px;font-size:.76rem;font-weight:700;margin-right:.25rem}
.met{background:#DCFCE7;color:#166534}.partial{background:#FEF3C7;color:#92400E}.missing{background:#FEE2E2;color:#991B1B}
.sev-critical{background:#7F1D1D;color:#fff}.sev-high{background:#C2410C;color:#fff}.sev-medium{background:#CA8A04;color:#fff}.sev-low{background:#64748B;color:#fff}
.agent{display:inline-block;padding:.38rem .8rem;margin:.15rem;border-radius:999px;background:#fff;color:var(--muted);font-size:.82rem;font-weight:600;border:1px solid var(--line)}
.agent.on{background:var(--navy);color:#fff;border-color:var(--navy);box-shadow:0 0 0 4px rgba(29,58,102,.15)}
.agent.done{background:var(--cream);color:#7D5C18;border-color:var(--gold2)}
.quote{border-left:4px solid var(--gold);padding:.55rem .9rem;background:var(--cream);border-radius:0 8px 8px 0;color:#3B3220}
.law{font-size:.86rem;color:#334155;background:#F4F7FB;border:1px solid var(--line);padding:.7rem .9rem;border-radius:10px;white-space:pre-wrap;max-height:320px;overflow:auto}
</style>""", unsafe_allow_html=True)


# ----------------------------------------------------------------------------- resources
@st.cache_resource(show_spinner="Starting the regulatory MCP server...")
def get_tools():
    from nigran.mcp_client import connect
    return connect()


@st.cache_resource(show_spinner=False)
def warm():
    """Load the models in the background, so the page opens at once."""
    import threading

    threading.Thread(target=llm.warmup, daemon=True, name="warmup").start()
    return True


def wrap(text: str, lng: str) -> str:
    import html
    body = html.escape(text).replace("\n", "<br>")
    return f'<div class="urdu">{body}</div>' if is_rtl(lng) else f"<div>{body}</div>"


# ----------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown('<div class="side-h">Language / زبان</div>', unsafe_allow_html=True)
    lang = st.radio("Language", label_visibility="collapsed", options=list(LANGS), format_func=lambda k: LANGS[k], horizontal=False,
                    key="lang")
    st.divider()
    health = llm.health()
    tools = get_tools() if health["ollama"] else None
    def _stat(ok, name, val):
        return f'<div class="stat"><b><span class="dot{"" if ok else " off"}"></span>{name}</b><i>{val}</i></div>'
    st.markdown('<div class="side-h">System status</div>'
                + _stat(health["ollama"], "Ollama", "parallel x4" if health.get("parallel_server") else "local")
                + _stat(health["llm"], "Agents", config.LLM_MODEL)
                + _stat(health["embed"], "Embeddings", config.EMBED_MODEL)
                + _stat(True, "Urdu writer", config.writer_model("ur"))
                + (_stat(True, "Law tools", tools.transport) if tools is not None else ""),
                unsafe_allow_html=True)
    if not health["ollama"]:
        st.error("Ollama is not running. Start it (`ollama serve`) and reload.")
        st.stop()
    missing = [m for m, ok in [(config.LLM_MODEL, health["llm"]), (config.EMBED_MODEL, health["embed"])] if not ok]
    if missing:
        st.error("Missing models: " + ", ".join(missing) + ". Run setup.bat (or `ollama pull <model>`).")
        st.stop()
    warm()
    st.divider()
    kb_info = tools.call("list_frameworks")["frameworks"]
    st.markdown('<div class="side-h">Law library</div>' + "".join(
        _stat(True, fw, f"{info.get('chunks', 0)} passages") for fw, info in kb_info.items()), unsafe_allow_html=True)
    st.write("")
    c1, c2 = st.columns(2)
    if c1.button("Updates", use_container_width=True):
        with st.spinner("Asking live sources..."):
            st.session_state["updates"] = tools.call("check_for_updates")
    if c2.button("Sync laws", use_container_width=True):
        with st.spinner("Downloading & re-indexing..."):
            st.session_state["updates"] = tools.call("sync_regulations")
    if "updates" in st.session_state:
        with st.expander("Live source check", expanded=True):
            st.json(st.session_state["updates"])

st.markdown(f'''<div class="hero"><div class="kicker">Regulatory compliance &amp; audit agent</div>
<div class="brand"><h1>Nigran AI</h1><span class="ur">نگران</span></div><p>{t("tagline", lang)}</p>
<div class="chips"><span>GDPR · HIPAA · Pakistan PDPB</span><span>7 AI agents</span><span>Website Reality Check</span>
<span>English · اردو · Roman Urdu</span><span>Runs 100% on this laptop</span></div></div>''', unsafe_allow_html=True)
if is_rtl(lang):
    st.markdown('<style>.hero{direction:rtl;text-align:right}</style>', unsafe_allow_html=True)

tab_audit, tab_real, tab_chat, tab_laws, tab_how = st.tabs([L(k).split(" ", 1)[1] for k in ("tab_audit", "tab_real", "tab_chat", "tab_laws", "tab_how")])

AGENT_ORDER = ["Coordinator", "Document Analyst", "Regulatory Researcher", "Compliance Auditor", "Critic",
               "Risk Analyst", "Report Writer"]


def agent_bar(active: str | None, done: set[str]) -> str:
    return "".join(f'<span class="agent {"on" if a == active else "done" if a in done else ""}">{a}</span>'
                   for a in AGENT_ORDER)


# ============================================================================ AUDIT TAB
with tab_audit:
    c1, c2 = st.columns([3, 2])
    with c1:
        up = st.file_uploader(L("upload"), type=["pdf", "docx", "txt", "md", "html", "htm"])
    with c2:
        samples = sorted(p.name for p in config.SAMPLES.glob("*.*"))
        sample = st.selectbox(L("or_sample"), ["-"] + samples)

    preview = st.button("Review suggested scope", disabled=up is None and sample == "-")
    saved_scope = st.session_state.get("audit_scope_preview")
    if preview or saved_scope:
        if up is not None:
            scope_data, scope_name = up.getvalue(), up.name
        elif sample != "-":
            scope_data, scope_name = (config.SAMPLES / sample).read_bytes(), sample
        else:
            scope_data, scope_name = b"", ""
        scope_key = (scope_name, hashlib.sha256(scope_data).hexdigest())
        applied_scope = st.session_state.get("applied_scope_key")
        if applied_scope and applied_scope != scope_key:
            st.session_state.pop("audit_frameworks", None)
            st.session_state.pop("audit_doc_type", None)
            st.session_state.pop("applied_scope_key", None)
        if preview:
            from nigran.agents.scope import preview_scope
            from nigran.documents import load_document

            st.session_state.pop("audit_scope_preview", None)
            saved_scope = None
            try:
                with st.spinner("Reviewing document type and framework signals..."):
                    suggestion = preview_scope(load_document(scope_data, scope_name), scope_name)
                saved_scope = (scope_key, suggestion)
                st.session_state["audit_scope_preview"] = saved_scope
            except (llm.OllamaError, ValueError) as exc:
                st.error(str(exc))
        if saved_scope and saved_scope[0] == scope_key:
            suggestion = saved_scope[1]
            with st.expander("Suggested audit scope", expanded=True):
                st.write(DOC_TYPES[suggestion["doc_type"]][lang])
                st.caption("Review the wording and confirm the organization's jurisdiction and role before applying the scope.")
                for row in suggestion["signals"]:
                    st.text(f"{row['framework']} · {row['keyword_hits']} keyword hits")
                    for excerpt in row["excerpts"]:
                        st.text(excerpt)
                if st.button("Use suggested scope"):
                    st.session_state["audit_frameworks"] = suggestion["frameworks"]
                    st.session_state["audit_doc_type"] = suggestion["doc_type"]
                    st.session_state["applied_scope_key"] = scope_key

    c3, c4 = st.columns(2)
    fw_choice = c3.multiselect(t("frameworks", lang), ["GDPR", "HIPAA", "PDPB"],
                              placeholder=L("auto"), key="audit_frameworks")
    dt_choice = c4.selectbox(t("doc_type", lang), ["auto"] + list(DOC_TYPES), key="audit_doc_type",
                             format_func=lambda k: L("auto") if k == "auto" else DOC_TYPES[k][lang])
    run = st.button(L("run"), type="primary", use_container_width=True)

    if run:
        from nigran.documents import load_document
        from nigran.graph import stream_audit
        try:
            if up is not None:
                data, name = up.getvalue(), up.name
            elif sample != "-":
                data, name = (config.SAMPLES / sample).read_bytes(), sample
            else:
                st.warning("Upload a file or choose a sample first.")
                st.stop()
            text = load_document(data, name)
        except ValueError as e:
            st.error(str(e))
            st.stop()
        bar = st.empty()
        done: set[str] = set()
        bar.markdown(agent_bar("Coordinator", done), unsafe_allow_html=True)
        final = None
        with st.status(L("agents_working"), expanded=True) as status:
            current = None
            for kind, payload in stream_audit(text, name, frameworks=fw_choice or None, language=lang,
                                              doc_type=None if dt_choice == "auto" else dt_choice, tools=tools):
                if kind == "event":
                    agent, msg = payload
                    if agent != current:
                        if current and not (current == "Compliance Auditor" and agent == "Critic"):
                            done.add(current)
                        if current == "Critic" and agent == "Compliance Auditor":
                            done.discard("Compliance Auditor")
                        if agent == "Critic":
                            done.add("Compliance Auditor")
                        current = agent
                        bar.markdown(agent_bar(agent, done), unsafe_allow_html=True)
                    st.markdown(f"**{agent}** · {msg}")
                else:
                    final = payload
            done.update(AGENT_ORDER)
            bar.markdown(agent_bar(None, done), unsafe_allow_html=True)
            status.update(label=f"{L('done')} · {final['elapsed']} s", state="complete", expanded=False)
        st.session_state["audit"] = final
        st.session_state["chat"] = []

    audit = st.session_state.get("audit")
    if audit:
        from nigran.report import findings_rows, to_html, to_json, to_markdown
        rl = audit["language"]
        s = audit["scores"]
        st.divider()
        st.subheader(f"{t('report', lang)} · {audit['filename']}")
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric(t("score", lang), f"{s['overall']}/100")
        k2.metric("Risk", label(RISK, s["risk"], lang))
        k3.metric(label(STATUS, "met", lang), s["counts"]["met"])
        k4.metric(label(STATUS, "partial", lang), s["counts"]["partial"])
        k5.metric(label(STATUS, "missing", lang), s["counts"]["missing"])
        st.caption(f"{t('doc_type', lang)}: **{DOC_TYPES[audit['doc_type']][lang]}** · "
                   f"{t('frameworks', lang)}: **{', '.join(audit['frameworks'])}** · ⏱ {audit['elapsed']} s · "
                   f"{audit['llm_stats']['llm_calls']} LLM calls · {len(audit['mcp_calls'])} MCP calls")
        if audit.get("quarantined"):
            st.warning("**Document Guard:** this document contains text that tries to instruct the auditor. "
                       "It was removed before the audit.")
            for q in audit["quarantined"]:
                st.text("• " + q)
        fcols = st.columns(len(s["frameworks"]))
        for col, (fw, v) in zip(fcols, s["frameworks"].items()):
            with col:
                st.markdown(f"**{fw}** · {label(RISK, v['risk'], lang)}")
                st.progress(v["score"] / 100, text=f"{v['score']}/100 · ✅{v['met']} ⚠️{v['partial']} ❌{v['missing']}")

        st.markdown(f"#### {t('summary', lang)}")
        st.markdown(wrap(audit["summary"], rl), unsafe_allow_html=True)

        if audit["priorities"]:
            st.markdown(f"#### {t('priority', lang)}")
            items = []
            for i, rid in enumerate(audit["priorities"][:5], 1):
                r = BY_ID[rid]
                items.append(f"{i}. [{r['severity'].upper()}] {r['title'][rl]} ({r['framework']} {r['detail']}) - {r['fix'][rl]}")
            st.markdown(wrap("\n".join(items), rl), unsafe_allow_html=True)

        st.markdown(f"#### {t('findings', lang)}")
        flt = st.radio(L("filter"), ["gaps", "all"], horizontal=True,
                       format_func=lambda k: L("gaps_only") if k == "gaps" else L("all"))
        for row in findings_rows(audit):
            if flt == "gaps" and row["status"] == "met":
                continue
            icon = {"met": "✅", "partial": "⚠️", "missing": "❌"}[row["status"]]
            with st.expander(f"{icon} {row['framework']} · {row['title']} — {row['status_label']}"):
                st.markdown(f'<span class="pill {row["status"]}">{row["status_label"]}</span>'
                            f'<span class="pill sev-{row["severity"]}">{row["severity_label"]}</span>'
                            f'<code>{row["framework"]} {row["ref"]}</code>'
                            + (" · 🔁 re-checked by Critic" if row["rounds"] > 1 else ""), unsafe_allow_html=True)
                st.markdown(f"**{t('evidence', lang)}**")
                if row["quote"]:
                    st.markdown(f'<div class="quote">“{html.escape(row["quote"])}” <small>({row["clause"]} {html.escape(row["clause_heading"])})</small></div>',
                                unsafe_allow_html=True)
                else:
                    st.caption(t("no_evidence", lang))
                st.markdown(f"**{t('reason', lang)}:** {row['reason']}")
                if row["status"] != "met":
                    st.markdown(f"**{t('fix', lang)}**")
                    st.markdown(wrap(row["fix"], rl), unsafe_allow_html=True)
                    if row["law_text"].strip():
                        if st.button("Draft a revised clause", key=f"rewrite_{row['id']}"):
                            from nigran.agents.rewriter import rewrite_gap

                            try:
                                with st.spinner("Drafting and checking the clause on this device..."):
                                    draft = rewrite_gap(audit, row["id"])
                                audit.setdefault("rewrite_drafts", {})[row["id"]] = draft
                            except (llm.OllamaError, ValueError) as exc:
                                st.error(str(exc))
                        draft = audit.get("rewrite_drafts", {}).get(row["id"])
                        if draft:
                            st.caption("Draft for document-owner review")
                            st.code(draft["draft"], language=None)
                            status = "Follow-up required" if draft["needs_review"] else "Rubric addressed in draft"
                            st.text(f"Critic · {status} · {draft['seconds']:.2f} s")
                            st.text(draft["review_note"])
                st.markdown(f"**{t('law', lang)}** ([source]({row['law_url']}))" if row["law_url"].startswith("http")
                            else f"**{t('law', lang)}**")
                st.markdown(f'<div class="law">{row["law_text"][:1200]}</div>', unsafe_allow_html=True)

        st.markdown(f"#### {L('download')}")
        d1, d2, d3 = st.columns(3)
        stem = Path(audit["filename"]).stem
        d1.download_button("Markdown", to_markdown(audit), f"{stem}_compliance_report.md", use_container_width=True)
        d2.download_button("HTML (print to PDF)", to_html(audit), f"{stem}_compliance_report.html",
                           mime="text/html", use_container_width=True)
        d3.download_button("JSON", to_json(audit), f"{stem}_compliance_report.json", mime="application/json",
                           use_container_width=True)

        with st.expander("Compare with a previous audit"):
            previous = st.file_uploader("Previous Nigran JSON report", type=["json"], key="comparison_report")
            if previous is not None:
                from nigran.comparison import compare_reports

                try:
                    previous_report = json.loads(previous.getvalue())
                    comparison = compare_reports(previous_report, json.loads(to_json(audit)))
                except (UnicodeError, ValueError) as exc:
                    st.error(f"Could not compare reports. {exc}")
                else:
                    st.caption("Verdict changes are shown for requirements with matching regulatory evidence.")
                    st.dataframe(comparison, hide_index=True, use_container_width=True)

        with st.expander(L("trace")):
            st.markdown("**Coordinator reasoning:** " + (audit.get("plan_reasoning") or "-"))
            st.markdown("**Seconds per agent**")
            st.bar_chart(audit["timings"], horizontal=True)
            st.markdown("**Agent trace**")
            for ev in audit["trace"]:
                st.markdown(f"`{ev['t']}` **{ev['agent']}** - {ev['message']}")
            st.markdown(f"**MCP tool calls** ({audit['mcp_transport']})")
            st.dataframe([{"tool": c["tool"], "args": json.dumps(c["args"], ensure_ascii=False)[:120], "ms": c["ms"]}
                          for c in audit["mcp_calls"]], use_container_width=True, hide_index=True)
            st.markdown("**LLM usage**")
            st.json(audit["llm_stats"])

# ============================================================================ REALITY CHECK TAB
with tab_real:
    st.markdown(wrap(L("real_intro"), lang), unsafe_allow_html=True)
    r1, r2, r3 = st.columns([4, 1.4, 1.4], vertical_alignment="bottom")
    site_url = r1.text_input("Website", placeholder="https://example.com", key="real_url")
    go = r2.button(L("real_run"), type="primary", use_container_width=True, disabled=not site_url.strip())
    demo = r3.button(L("real_demo"), use_container_width=True)
    if go or demo:
        from nigran.agents.reality import reality_check
        from nigran.website import DEMO_URL

        with st.status(L("agents_working"), expanded=True) as status:
            result = reality_check(DEMO_URL if demo else site_url.strip(), tools=tools, language=lang,
                                   emit=lambda agent, msg: st.text(f"{agent} · {msg}"))
            status.update(label=result.get("error") or f"{L('done')} · {result['seconds']} s",
                          state="error" if "error" in result else "complete", expanded="error" in result)
        st.session_state["reality"] = None if "error" in result else result

    real = st.session_state.get("reality")
    if real:
        from nigran.agents.reality import to_markdown as reality_markdown

        scan = real["scan"]
        st.subheader(scan["title"] or scan["site"])
        st.caption(f"{scan['final_url']} · {scan['scanned']} · policy: {scan['policy_url'] or '-'}")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(L("real_tracking"), real["companies"])
        k2.metric(L("real_named"), real["named"])
        k3.metric(L("real_hidden"), real["undisclosed"])
        k4.metric(L("real_broken"), real["contradictions"])
        icons = {"critical": "🛑", "high": "❌", "medium": "⚠️", "low": "🔹", "ok": "✅"}
        for i, f in enumerate(real["findings"]):
            with st.expander(f"{icons[f['severity']]} {f['title']}", expanded=f["severity"] == "critical"):
                left, right = st.columns(2)
                left.markdown(f"**{L('real_did')}**")
                left.text(f["observed"])
                right.markdown(f"**{L('real_says')}**")
                if f["quote"]:
                    right.markdown(f'<div class="quote">“{html.escape(f["quote"])}”</div>', unsafe_allow_html=True)
                else:
                    right.text(L("real_nothing"))
                if f["note"]:
                    st.caption(f["note"])
                st.markdown(f"**{t('fix', real['language'])}**")
                st.markdown(wrap(f["fix"], real["language"]), unsafe_allow_html=True)
                for fw, ref in f["law"]:
                    law = real["law"][f"{fw} {ref}"]
                    st.caption(f"{fw} {ref} · {law['title']}")
        if real["disclosure_text"]:
            st.markdown(f"#### {L('real_draft')}")
            st.code(real["disclosure_text"], language=None, wrap_lines=True)
        b1, b2 = st.columns(2)
        b1.download_button(L("download"), reality_markdown(real), f"{scan['site']}_reality_check.md", use_container_width=True)
        if real["policy_text"] and b2.button(L("real_audit"), use_container_width=True):
            from nigran.graph import run_audit

            with st.spinner(L("agents_working")):
                st.session_state["audit"] = run_audit(real["policy_text"], f"{scan['site']} privacy policy", language=lang,
                                                      doc_type="privacy_notice", tools=tools)
            st.session_state["chat"] = []
            st.session_state["reality_note"] = True
            st.rerun()
        if st.session_state.pop("reality_note", False):
            st.success(f"{L('done')} → {L('tab_audit')}")
        st.caption("One automated visit to the home page, with nothing clicked. These are leads for human review, not legal findings.")

    study_file = config.ROOT / "eval" / "results" / "field_study" / "summary.json"
    if study_file.exists():
        study = json.loads(study_file.read_text(encoding="utf-8"))
        a = study["all"]
        st.divider()
        st.markdown(f"#### Our field study: {a['sites_scanned']} Pakistani websites, December 2026")
        f1, f2, f3 = st.columns(3)
        f1.metric("Contacted trackers before any consent", f"{a['pct_with_trackers']:.0f}%")
        f2.metric("Tracker data flows named in the policy", f"{a['pct_flows_named']:.0f}%")
        f3.metric("Trackers but no visible cookie banner", f"{a['pct_tracking_without_visible_consent_banner']:.0f}%")
        st.dataframe([{"Sector": k, "Websites": v["sites_scanned"], "With trackers": v["sites_with_trackers"],
                       "Data flows": v["tracker_flows"], "Named in policy": v["flows_named"]}
                      for k, v in study["sectors"].items()], hide_index=True, use_container_width=True)
        st.caption("A hand-picked sample, so it shows a pattern, not a national average. Any mention of a company counted as "
                   "naming it. Results for single sites are not published.")

# ============================================================================ CHAT TAB
with tab_chat:
    from nigran.agents.qa import answer as qa_answer
    audit = st.session_state.get("audit")
    if audit:
        st.caption(f"📎 Context: audit of **{audit['filename']}** ({', '.join(audit['frameworks'])})")
    chat = st.session_state.setdefault("chat", [])
    st.caption(L("examples") + "  " + "  ·  ".join(f"“{e}”" for e in EXAMPLES[lang]))
    ex_cols = st.columns(len(EXAMPLES[lang]))
    clicked = None
    for c, e in zip(ex_cols, EXAMPLES[lang]):
        if c.button(e[:48] + ("..." if len(e) > 48 else ""), key=f"ex_{e}", use_container_width=True):
            clicked = e
    for m in chat:
        with st.chat_message(m["role"]):
            st.markdown(wrap(m["content"], m.get("lang", "en")), unsafe_allow_html=True)
            if m.get("sources"):
                with st.expander(L("sources")):
                    for i, s_ in enumerate(m["sources"], 1):
                        st.markdown(f"**[{i}] {s_['label']}**")
                        st.caption(s_["text"][:500])
    q = st.chat_input(L("ask_ph")) or clicked
    if q:
        chat.append({"role": "user", "content": q, "lang": "ur" if is_rtl(lang) and any("؀" <= c <= "ۿ" for c in q) else "en"})
        with st.chat_message("user"):
            st.markdown(wrap(q, chat[-1]["lang"]), unsafe_allow_html=True)
        with st.chat_message("assistant"):
            with st.spinner("Language → Router → Retrievers (MCP + document) → Answer..."):
                res = qa_answer(q, tools=tools, doc_index=(audit or {}).get("_doc_index"), audit=audit,
                                history=[{"role": m["role"], "content": m["content"]} for m in chat[:-1]])
            st.caption(f"🌐 {LANGS[res.language]} · route: law({', '.join(res.route['frameworks'])})"
                       + (" + document" if res.route["document"] else "") + (" + audit findings" if res.route["findings"] else "")
                       + (f" · English query: “{res.english_query}”" if res.language != "en" else ""))
            if res.language == "ur":
                st.markdown('<style>[data-testid="stChatMessage"]:last-of-type [data-testid="stMarkdownContainer"]{direction:rtl;text-align:right}</style>',
                            unsafe_allow_html=True)
            text = st.write_stream(res.stream)
            with st.expander(L("sources")):
                for i, s_ in enumerate(res.sources, 1):
                    st.markdown(f"**[{i}] {s_['label']}**")
                    st.caption(s_["text"][:500])
        chat.append({"role": "assistant", "content": text, "lang": res.language, "sources": res.sources})

# ============================================================================ REGULATIONS TAB
with tab_laws:
    c1, c2 = st.columns([1, 3])
    fw = c1.selectbox("Framework", ["GDPR", "HIPAA", "PDPB"])
    info = kb_info.get(fw, {})
    c2.markdown(f"**{info.get('name', fw)}**  \n{info.get('jurisdiction', '')} · {info.get('provisions', '?')} provisions · "
                f"{info.get('chunks', '?')} chunks · source: {info.get('source', '')}")
    qs = st.text_input("🔎 Semantic + keyword search (English or Urdu)", placeholder="e.g. right to erasure / حذف کا حق")
    if qs:
        res = tools.call("search_regulations", query=qs, framework=fw, top_k=5)
        for r in res["results"]:
            with st.expander(f"{r['ref']} - {r['title']}  (similarity {r['similarity']})"):
                st.markdown(f'<div class="law">{r["text"]}</div>', unsafe_allow_html=True)
                if r.get("url", "").startswith("http"):
                    st.markdown(f"[Official source]({r['url']})")
    st.markdown("**Audit checklist**")
    cl = tools.call("get_checklist", framework=fw)["requirements"]
    st.dataframe([{"ID": r["id"], "Provision": r["detail"], "Severity": r["severity"],
                   "Requirement": r["title"][lang], "Applies to": ", ".join(r["doc_types"])} for r in cl],
                 use_container_width=True, hide_index=True)

# ============================================================================ HOW IT WORKS TAB
with tab_how:
    st.markdown("### Multi-agent workflow (LangGraph)")
    st.graphviz_chart("""
digraph G { rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#EEF2F8", color="#1D3A66", fontname="Segoe UI"];
 doc [label="Uploaded document\\n(EN / Urdu)", shape=note, fillcolor="#FBF4DE"];
 C [label="1. Coordinator\\nlanguage, doc type,\\nwhich laws apply"];
 A [label="2. Document Analyst\\nclauses + multilingual\\nhybrid index"];
 R [label="3. Regulatory Researcher\\nRAG: law via MCP +\\ndocument evidence"];
 U [label="4. Compliance Auditor\\nLLM verdict per\\nrequirement (parallel)"];
 K [label="5. Critic\\nverify quotes,\\nchallenge verdicts"];
 S [label="6. Risk Analyst\\nweighted score"];
 W [label="7. Report Writer\\nsummary in EN/UR/Roman"];
 M [label="MCP server\\nnigran-regulatory", shape=component, fillcolor="#F6EBCF", color="#B8892B"];
 KB [label="ChromaDB + BM25\\nGDPR · HIPAA · PDPB", shape=cylinder, fillcolor="#F6EBCF", color="#B8892B"];
 live [label="Live sources\\neCFR API · gdpr-info.eu · MoITT", shape=folder, fillcolor="#f1f5f9"];
 doc -> C -> A -> R -> U -> K; K -> U [label="re-check\\n(max 1 round)", style=dashed, color="#B8892B"];
 K -> S -> W; R -> M [dir=both, color="#B8892B"]; M -> KB; live -> KB [label="sync", style=dashed]; }
""")
    st.markdown("""
| Layer | Choice | Why |
|---|---|---|
| Agents LLM | `qwen3:1.7b` (thinking off, JSON-schema output) | fast on CPU, reliable structured output |
| Urdu / Roman Urdu writer | `gemma3:4b` | best Urdu script quality among small models (see benchmark) |
| Embeddings | `embeddinggemma` (300M, multilingual) | Urdu queries retrieve English law (6/6 vs 0/6 for nomic-embed-text) |
| Retrieval | ChromaDB dense + BM25, Reciprocal Rank Fusion, keyword rerank | exact legal terms + cross-lingual meaning |
| Tools | MCP server (`nigran-regulatory`, stdio) | standard tool protocol; also usable from Claude Desktop |
| Orchestration | LangGraph state machine with a reflection loop | explicit, traceable hand-offs |
| Reality Check | real browser visit (Playwright) + rules, no LLM | the LLM judge accused all 12 honest test sentences, the rules accused none |
| Document Guard | rules run before any agent reads the text | a document cannot order the auditor to pass it |
| Guardrails | evidence-quote verification, absence detector, bounded reflection, severity-weighted deterministic scoring | no compliance claim without evidence |
""")
    res_dir = config.ROOT / "eval" / "results"
    results = sorted(res_dir.glob("*.json")) if res_dir.exists() else []
    if results:
        st.markdown("### Evaluation results (hand-labelled gold set)")
        runs = {}
        for p in results:
            try:
                saved = json.loads(p.read_text(encoding="utf-8"))
                runs[p.stem] = (dashboard_row(p.stem, saved), saved)
            except (OSError, ValueError, KeyError, TypeError):
                st.warning(f"Could not read saved evaluation {p.stem}.")
        if runs:
            st.caption("False compliance counts every met verdict outside the acceptable labels. "
                       "Blank coverage values indicate older runs that could omit unevaluated requirements. "
                       "Compare timings only for runs with comparable hardware and workload.")
            st.dataframe([row for row, _ in runs.values()], use_container_width=True, hide_index=True)
            selected = st.selectbox("Inspect a saved evaluation", list(runs), key="saved_eval_run")
            _, run = runs[selected]
            misses = [row for row in run["rows"] if not row["correct"]]
            if misses:
                st.dataframe(misses, use_container_width=True, hide_index=True)
            else:
                st.info("All recorded verdicts match an acceptable label.")
            timings = [
                {"document": doc["doc"], "stage": stage, "seconds": seconds}
                for doc in run.get("documents", [])
                for stage, seconds in sorted(doc.get("timings", {}).items(), key=lambda item: -item[1])
            ]
            if timings:
                st.dataframe(timings, use_container_width=True, hide_index=True)
