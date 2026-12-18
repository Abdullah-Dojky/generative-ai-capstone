"""Builds the A4 course poster as a PDF.   python poster/build_poster.py

Edit DETAILS below, then run it again. Needs Playwright and Microsoft Edge (or Chrome).
"""
import base64
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ------------------------------------------------------------------ edit these
STUDENTS = [
    # name, roll number, KSBL email
    ("Abdullah Abdul Wahid", "B04-0923-000007", "b040007aw@ksbl.edu.pk"),
    ("Sarib Javed", "B04-0923-000041", "b040041sj@ksbl.edu.pk"),
]
SEMESTER = "Semester 7"
SESSION = "Fall 2026"
FILE_NAME = "../CS4106_Poster_B04-0923-000007_Dojky.pdf"
# -----------------------------------------------------------------------------


def img(name: str) -> str:
    kind = "svg+xml" if name.endswith("svg") else "png"
    return f"data:image/{kind};base64," + base64.b64encode((HERE / "img" / name).read_bytes()).decode()


NAVY, DEEP, GOLD, CREAM, GREEN, RED = "#1D3A66", "#12284B", "#B8892B", "#FBF4DE", "#2F6B3E", "#A32A2A"


def box(x, y, w, title, sub, kind="agent", h=10.6):
    fill, edge, ink = {"agent": (NAVY, NAVY, "#fff"), "io": (CREAM, GOLD, DEEP), "rule": ("#fff", NAVY, DEEP),
                       "out": (GOLD, GOLD, "#fff")}[kind]
    if kind == "out":
        ink = DEEP
        fill = "#E9C872"
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="1.4" fill="{fill}" stroke="{edge}" stroke-width=".45"/>'
            f'<text x="{x + w / 2}" y="{y + 4.5}" fill="{ink}" class="b">{title}</text>'
            f'<text x="{x + w / 2}" y="{y + 8.7}" fill="{ink}">{sub}</text>')


def arrow(d, both=False, dash=False):
    return (f'<path d="{d}" fill="none" stroke="{GOLD}" stroke-width=".7" marker-end="url(#a)"'
            + (' marker-start="url(#a)"' if both else "") + (' stroke-dasharray="1.6 1"' if dash else "") + "/>")


def label(x, y, text, anchor="middle"):
    return f'<text x="{x}" y="{y}" class="l" style="text-anchor:{anchor}">{text}</text>'


def diagram() -> str:
    w, g = 31, 9.75                       # box width, gap
    X = [i * (w + g) for i in range(5)]
    Y = [0.4, 15.8, 31.2, 47.4]
    mid = lambda i: X[i] + w / 2
    p = []
    # row 0: chat + law store
    p += [box(X[0], Y[0], w, "You ask", "EN / Urdu / Roman", "io"), box(X[1], Y[0], w, "Q&amp;A agents", "answer with sources"),
          box(X[3], Y[0], w, "MCP server", "8 tools", "rule"), box(X[4], Y[0], w, "Law store", "ChromaDB + BM25", "rule")]
    p += [arrow(f"M{X[0] + w + 1.6} 5.7H{X[1] - 1.6}", True), arrow(f"M{X[1] + w + 1.6} 5.7H{X[3] - 1.6}", True),
          arrow(f"M{X[3] + w + 1.6} 5.7H{X[4] - 1.6}", True), label(mid(2), 4.4, "question / law text")]
    # row 1: audit, left to right
    r1 = [("Your document", "policy, form, contract", "io"), ("Document Guard", "removes tricks", "rule"),
          ("1 Coordinator", "picks the laws", "agent"), ("2 Analyst", "splits into clauses", "agent"),
          ("3 Researcher", "finds the evidence", "agent")]
    p += [box(X[i], Y[1], w, *b) for i, b in enumerate(r1)]
    p += [arrow(f"M{X[i] + w + .6} {Y[1] + 5.3}H{X[i + 1] - 1.6}") for i in range(4)]
    p += [arrow(f"M{X[3] + w - 3} {Y[0] + 11.2}V13.3H{mid(4)}V{Y[1] - 1.6}"), label(X[3] + w - 4.5, 14.7, "rules + law text", "end")]
    # row 2: audit, right to left
    r2 = [("Report", "score, quotes, fixes", "out"), ("7 Writer", "3 languages", "agent"), ("6 Risk Analyst", "score by formula", "agent"),
          ("5 Critic", "checks every quote", "agent"), ("4 Auditor", "met / partial / missing", "agent")]
    p += [box(X[i], Y[2], w, *b) for i, b in enumerate(r2)]
    p += [arrow(f"M{mid(4)} {Y[1] + 11.2}V{Y[2] - 1.6}"), label(mid(4) - 1.5, 30, "clauses + law", "end")]
    p += [arrow(f"M{X[i + 1] - .6} {Y[2] + 5.3}H{X[i] + w + 1.6}") for i in range(3)]
    p += [arrow(f"M{X[4] - .6} {Y[2] + 3.4}H{X[3] + w + 1.6}"), arrow(f"M{X[3] + w - 6} {Y[2] + 11.2}V44.6H{X[4] + 6}V{Y[2] + 12.2}", dash=True),
          label(X[3] + w - 7.5, 45.8, "doubt: re-check", "end")]
    # row 3: reality check, right to left
    r3 = [("Findings", "promises it breaks", "out"), ("Reality Check", "policy against facts", "rule"), ("Real browser", "visits, clicks nothing", "rule"),
          ("Your website", "any web address", "io")]
    p += [box(X[i], Y[3], w, *b) for i, b in enumerate(r3)]
    p += [arrow(f"M{X[i + 1] - .6} {Y[3] + 5.3}H{X[i] + w + 1.6}") for i in range(3)]
    # legend
    lx = X[4]
    p += [f'<rect x="{lx}" y="48.2" width="4" height="3.4" rx=".6" fill="{NAVY}"/>', label(lx + 5.5, 51.2, "Agent", "start"),
          f'<rect x="{lx}" y="53.4" width="4" height="3.4" rx=".6" fill="#fff" stroke="{NAVY}" stroke-width=".4"/>', label(lx + 5.5, 56.4, "Tool or fixed rules", "start")]
    return (f'<svg viewBox="-.4 0 194.8 58.4" class="dia"><defs><marker id="a" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="3.4" '
            f'markerHeight="3.4" orient="auto-start-reverse"><path d="M0 0L6 3L0 6z" fill="{GOLD}"/></marker></defs>{"".join(p)}</svg>')


def bars() -> str:
    rows = [("One prompt, same model", 27, RED), ("One prompt, larger model", 10, "#8A94A6"), ("Nigran AI", 4, GREEN)]
    out = []
    for name, n, c in rows:
        strong = ' class="me"' if name == "Nigran AI" else ""
        out.append(f'<div{strong}><span>{name}</span><i style="width:{n / 27 * 38}mm;background:{c}"></i><b>{n}</b></div>')
    return '<div class="bars">' + "".join(out) + "</div>"


def dots() -> str:
    return '<div class="dots">' + "".join(f'<i class="{"on" if i < 28 else ""}"></i>' for i in range(34)) + "</div>"


def ul(*items):
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def sec(title, body, cls=""):
    return f'<section class="{cls}"><h2>{title}</h2>{body}</section>'


students = "".join(f"<div><b>{n}</b><span>{r}</span><span>{e}</span></div>" for n, r, e in STUDENTS)

CSS = f"""
@page{{size:210mm 297mm;margin:0}}
@font-face{{font-family:Bahn;src:url('file:///C:/Windows/Fonts/bahnschrift.ttf');font-weight:300 700;font-stretch:75% 100%}}
*{{box-sizing:border-box;margin:0;padding:0}}
html{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
body{{width:210mm;height:297mm;font:400 10.1pt/1.25 Bahn,'Segoe UI',sans-serif;font-stretch:87%;color:#1c2736;background:#fff;display:flex;flex-direction:column;overflow:hidden}}
header{{background:{DEEP};color:#fff;align-items:center;padding:3.6mm 8mm 3mm;display:grid;grid-template-columns:1fr 22mm;gap:6mm;border-bottom:1.4mm solid {GOLD};position:relative}}
header .k{{font-size:10.5pt;letter-spacing:.06em;color:#E9C872;font-weight:600}}
h1{{font-size:27pt;line-height:1.05;font-weight:700;margin:1mm 0 .6mm;display:flex;align-items:baseline;gap:4mm}}
h1 em{{font:400 25pt/1 'Urdu Typesetting','Times New Roman',serif;color:#E9C872}}
header .t{{font-size:14pt;line-height:1.2;font-weight:400}}
header .m{{font-size:10pt;margin-top:1.6mm;color:#d5deec}}
.qr{{background:#fff;border-radius:1.2mm;padding:1.4mm;text-align:center;color:{DEEP};font-size:10pt;line-height:1.1;font-weight:600;align-self:center}}
.qr img{{width:100%;display:block;margin-bottom:.8mm}}
.who{{display:grid;grid-template-columns:1fr 1fr auto;gap:6mm;background:{CREAM};padding:1.6mm 8mm;color:{DEEP}}}
.who div{{display:flex;flex-wrap:wrap;column-gap:2.4mm}} .who b{{width:100%;font-size:11.5pt}}
main{{flex:1;padding:2.6mm 8mm 2mm;display:flex;flex-direction:column;justify-content:space-between;gap:1.6mm}}
.two{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:7mm}}
.col{{display:flex;flex-direction:column;justify-content:space-between;gap:1.6mm}}
h2{{font-size:12.5pt;line-height:1.1;font-weight:700;color:{NAVY};border-bottom:.5mm solid {GOLD};padding-bottom:.7mm;margin-bottom:1.2mm}}
ul{{list-style:none}} li{{padding-left:3.4mm;position:relative;margin-bottom:.35mm}}
li:before{{content:"";position:absolute;left:0;top:1.55mm;width:1.5mm;height:1.5mm;background:{GOLD}}}
li b,p b,td b{{color:{NAVY}}}
.shot{{width:100%;display:block;border:.35mm solid #c6cfdd;border-radius:1mm}}
.cap{{font-size:10pt;color:#44516a;margin-top:.7mm}}
.dia{{width:100%;display:block}} .dia text{{font-family:Bahn;font-size:3.55px;font-stretch:80%;text-anchor:middle}}
.dia .b{{font-weight:700;font-size:3.9px}} .dia .l{{fill:#44516a}}
.bars div{{display:flex;align-items:center;gap:1.6mm;height:4.7mm}} .bars span{{width:41mm}} .bars i{{height:3.2mm;border-radius:.4mm}} .me{{font-weight:700;color:{GREEN}}}
.dots{{display:flex;gap:.85mm;margin:.9mm 0 .5mm}} .dots i{{width:1.95mm;height:1.95mm;border-radius:50%;border:.3mm solid {RED}}} .dots .on{{background:{RED}}}
table{{border-collapse:collapse;width:100%}} td{{padding:.1mm 0;vertical-align:top;border-bottom:.2mm solid #dbe1ea}} td:first-child{{width:17mm;font-weight:700;color:{NAVY}}}
footer{{background:{DEEP};color:#fff;font-size:10pt;padding:1.7mm 8mm;display:flex;justify-content:space-between}}
"""

HTML = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Nigran AI - CS4106 course project poster</title><style>{CSS}</style></head><body>
<header><div><div class="k">KARACHI SCHOOL OF BUSINESS &amp; LEADERSHIP</div>
<h1>Nigran AI <em lang="ur" dir="rtl">نگران</em></h1>
<div class="t">A multi-agent AI auditor for privacy policies and the websites behind them</div>
<div class="m">Foundations of Generative AI (CS4106) &nbsp;|&nbsp; BS Computer Science, {SEMESTER}, {SESSION} &nbsp;|&nbsp; Applied Generative-AI Project</div></div>
<div class="qr"><img src="{img('qr.svg')}" alt="QR code to the code repository">Scan for code</div></header>
<div class="who">{students}<div><b>Dr. Azhar Dilshad</b><span>Course Instructor</span></div></div>
<main>
<div class="two">
 <div class="col">
 {sec("Abstract", "<p>Small companies publish privacy policies no lawyer has checked, and their websites may not follow them. Nigran (Urdu for “watchman”) audits a document against GDPR, HIPAA and Pakistan’s draft PDPB, then visits the website and compares facts with promises. Local models keep documents on the laptop.</p>")}
 {sec("Objectives", ul("Check documents against <b>51 legal rules</b> from 3 laws", "Accept “met” only with a <b>quote checked by code</b>", "Give fewer wrong “met” verdicts than one AI prompt", "Compare real website tracking with the site’s policy"))}
 </div>
 {sec("Running application: Reality Check", f'<img class="shot" src="{img("app.png")}" alt="Reality Check result for the fictional demo clinic">')}
</div>
{sec("System architecture", diagram())}
<div class="two">
 <div class="col">
 {sec("Salient features", ul("<b>Reality Check:</b> finds promises a website breaks", "<b>Critic agent:</b> sends doubtful verdicts back", "<b>Document Guard:</b> blocks hidden orders to the AI", "<b>Three languages:</b> English, Urdu, Roman Urdu"))}
 {sec("Models, tools and frameworks", "<p><b>Models:</b> qwen3:1.7b, gemma3:4b, embeddinggemma (Ollama)<br><b>Agents and RAG:</b> LangGraph, MCP, ChromaDB, BM25<br><b>App:</b> Python, Streamlit, Playwright</p>")}
 {sec("Course outcomes (CLO, PLO, A1 to A5)", "<table><tr><td>CLO1</td><td>Applied RAG, prompts and agents to a real task</td></tr>"
   "<tr><td>CLO2</td><td>Compared models, measured errors and limits</td></tr><tr><td>CLO3</td><td>Designed a 7-agent system with guardrails</td></tr>"
   "<tr><td>PLO2/3/5</td><td>Computing knowledge, analysis, modern tools</td></tr>"
   "<tr><td>A1 to A5</td><td>Many tools, linked agents, new idea, privacy, law</td></tr></table>")}
 {sec("Reflection: what we learned", "<p>Design mattered more than model size: a bigger auditor model scored lower in the same pipeline. The hardest part was stopping a small model from saying “met” without proof.</p>")}
 </div>
 <div class="col">
 {sec("Evaluation and results", f'<img class="shot" src="{img("audit.png")}" alt="Audit result with the Document Guard warning">'
   f'<p style="margin-top:1.4mm"><b>Wrong “met” verdicts</b> on 66 hand-labelled rules</p>{bars()}'
   '<p>Accuracy: <b>82%</b>, against 53% and 71% for one prompt. New document: 60% against 52%. About 5 s per rule on a laptop CPU.</p>'
   f'{dots()}<p><b>28 of 34</b> Pakistani websites contacted trackers before any click.</p>')}
 {sec("Limits and future work", ul("60% on a new document, so a person must review", "Small test set, labelled by us and not by a lawyer", "<b>Next:</b> lawyer-checked labels, larger local model"))}
 </div>
</div>
</main>
<footer><span>Karachi School of Business &amp; Leadership &nbsp;·&nbsp; CS4106 Foundations of Generative AI &nbsp;·&nbsp; {SESSION}</span><span>Course Instructor: Dr. Azhar Dilshad</span></footer>
</body></html>"""


def main():
    from playwright.sync_api import sync_playwright
    page_file = HERE / "poster.html"
    page_file.write_text(HTML, encoding="utf-8")
    with sync_playwright() as p:
        for channel in ("msedge", "chrome"):
            try:
                browser = p.chromium.launch(channel=channel)
                break
            except Exception:
                browser = None
        page = browser.new_page(viewport={"width": 794, "height": 1123})
        page.goto(page_file.as_uri())
        page.evaluate("document.fonts.ready")
        over = page.evaluate("[document.querySelector('main').scrollHeight-document.querySelector('main').clientHeight, document.querySelector('footer').getBoundingClientRect().bottom]")
        print("Space left or over (px):", over[0], "| footer ends at", round(over[1]), "of 1123")
        page.pdf(path=str(HERE / FILE_NAME), width="210mm", height="297mm", print_background=True)
        browser.close()
    print("Saved", HERE / FILE_NAME)


if __name__ == "__main__":
    main()
