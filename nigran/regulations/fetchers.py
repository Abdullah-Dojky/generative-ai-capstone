"""Live fetchers for the regulatory knowledge base.

Each fetcher downloads the law from a public source, caches the raw file under
data/regulations/raw/, and returns a list of *provisions*:

    {"framework", "ref", "title", "text", "url", "group", "source", "fetched"}

Sources
* GDPR  - Regulation (EU) 2016/679, official text republished per article at gdpr-info.eu
          (EUR-Lex blocks automated clients with a bot challenge).
* HIPAA - 45 CFR Parts 160 and 164, live from the official eCFR API (ecfr.gov), which
          also reports the latest amendment date, so updates can be detected.
* PDPB  - Pakistan Personal Data Protection Bill 2023 (MoITT final draft, May 2023),
          from the Ministry's PDF (Wayback Machine copy, the original link was removed).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup, NavigableString

from .. import config

UA = {"User-Agent": "Nigran-Compliance-Research/1.0 (academic capstone; offline cache)",
      "Accept-Encoding": "gzip, deflate"}

FRAMEWORKS = {
    "GDPR": {
        "name": "EU General Data Protection Regulation (2016/679)",
        "jurisdiction": "European Union",
        "source": "https://gdpr-info.eu/ (official text of Regulation (EU) 2016/679)",
    },
    "HIPAA": {
        "name": "US HIPAA Privacy, Security & Breach Notification Rules (45 CFR 160, 164)",
        "jurisdiction": "United States",
        "source": "https://www.ecfr.gov/ (Electronic Code of Federal Regulations API)",
    },
    "PDPB": {
        "name": "Pakistan Personal Data Protection Bill 2023 (MoITT final draft)",
        "jurisdiction": "Pakistan",
        "source": "https://moitt.gov.pk/ (Final Draft Personal Data Protection Bill, May 2023)",
    },
}

GDPR_CHAPTERS = [
    (1, 4, "Chapter I - General provisions"), (5, 11, "Chapter II - Principles"),
    (12, 23, "Chapter III - Rights of the data subject"), (24, 43, "Chapter IV - Controller and processor"),
    (44, 50, "Chapter V - Transfers to third countries"), (51, 59, "Chapter VI - Supervisory authorities"),
    (60, 76, "Chapter VII - Cooperation and consistency"), (77, 84, "Chapter VIII - Remedies, liability and penalties"),
    (85, 91, "Chapter IX - Specific processing situations"), (92, 93, "Chapter X - Delegated acts"),
    (94, 99, "Chapter XI - Final provisions"),
]


def _today() -> str:
    return dt.date.today().isoformat()


def _get(url: str, **kw) -> requests.Response:
    for attempt in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=60, **kw)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Could not download {url}")


def _clean(t: str) -> str:
    t = t.replace(" ", " ").replace("’", "'").replace("‘", "'")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# ------------------------------------------------------------------ GDPR
def _gdpr_html_to_text(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "lxml")
    title_el = soup.select_one("h1 .dsgvo-title")
    title = title_el.get_text(" ", strip=True) if title_el else ""
    body = soup.select_one(".entry-content")
    if body is None:
        return title, ""
    for bad in body.select("script, style, .footnotes, sup"):
        bad.decompose()
    for nav in body.find_all("div", recursive=False):  # recitals, page navigation
        nav.decompose()
    lines: list[str] = []

    def add(depth: int, text: str, label: str = "") -> None:
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            lines.append("    " * depth + (f"{label} " if label else "") + text)

    # Read every block in page order. The site's markup is uneven: some lists are wrapped in
    # extra empty <ol> layers (Art. 6, 14) and Art. 28 closes its main list too early, which
    # leaves paragraphs 4-10 as loose <li> tags. `count` carries the numbering across both.
    def walk(node, depth: int, count: list[int]) -> None:
        for el in node.children:
            name = getattr(el, "name", None)
            if name == "li":
                count[0] += 1
                i = count[0]
                item(el, depth, f"{i}." if depth == 0 else f"({chr(96 + i)})" if depth == 1 else f"({_roman(i)})")
            elif name in ("ol", "ul"):
                walk(el, depth, count)
            elif name:
                add(depth, el.get_text(" ", strip=True))
            elif type(el) is NavigableString:
                add(depth, str(el))

    def item(li, depth: int, label: str) -> None:
        buf: list[str] = []

        def flush() -> None:
            nonlocal label
            if "".join(buf).strip():
                add(depth, " ".join(buf), label)
                label = ""
            buf.clear()

        for el in li.children:
            name = getattr(el, "name", None)
            if name in ("ol", "ul"):
                flush()
                walk(el, depth + 1, [0])
            elif name == "p":
                flush()
                add(depth, el.get_text(" ", strip=True), label)
                label = ""
            elif name:
                buf.append(el.get_text(" ", strip=True))
            elif type(el) is NavigableString:
                buf.append(str(el).strip())
        flush()

    walk(body, 0, [0])
    text = "\n".join(l for l in lines if l.strip())
    text = re.sub(r"\s+([,.;:)])", r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    return title, _clean(text)


def _roman(n: int) -> str:
    vals = [(10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    out = ""
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out


def fetch_gdpr(refresh: bool = False, delay: float = 0.25) -> list[dict]:
    raw_dir = config.REG_RAW / "gdpr"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for n in range(1, 100):
        f = raw_dir / f"art-{n}.html"
        url = f"https://gdpr-info.eu/art-{n}-gdpr/"
        if refresh or not f.exists():
            f.write_text(_get(url).text, encoding="utf-8")
            time.sleep(delay)
        title, text = _gdpr_html_to_text(f.read_text(encoding="utf-8"))
        chapter = next((c for a, b, c in GDPR_CHAPTERS if a <= n <= b), "")
        out.append({
            "framework": "GDPR", "ref": f"Art. {n}", "title": title, "text": text, "url": url,
            "group": chapter, "source": FRAMEWORKS["GDPR"]["source"], "fetched": _mtime(f),
        })
    return out


# ------------------------------------------------------------------ HIPAA (eCFR)
ECFR_VERSIONS = "https://www.ecfr.gov/api/versioner/v1/versions/title-45.json?part={part}"
ECFR_FULL = "https://www.ecfr.gov/api/versioner/v1/full/{date}/title-45.xml?part={part}"
HIPAA_SUBPARTS = {"160": {"A", "B", "C", "D", "E"}, "164": {"A", "C", "D", "E"}}


def ecfr_latest_date(part: str) -> str:
    """Most recent amendment date of a CFR part (the 'live database' freshness check)."""
    data = _get(ECFR_VERSIONS.format(part=part)).json()
    dates = [v.get("date") or v.get("amendment_date") for v in data.get("content_versions", [])]
    dates = [d for d in dates if d]
    return max(dates) if dates else _today()


def _ecfr_text(el) -> str:
    parts = []
    for p in el.find_all(["P", "FP"]):
        parts.append(p.get_text(" ", strip=True))
    return _clean("\n".join(parts))


def fetch_hipaa(refresh: bool = False) -> list[dict]:
    raw_dir = config.REG_RAW / "hipaa"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for part in ("160", "164"):
        f = raw_dir / f"part-{part}.xml"
        meta = raw_dir / f"part-{part}.json"
        if refresh or not f.exists():
            try:
                date = ecfr_latest_date(part)
            except Exception:
                date = _today()
            # Use the newest date the API has published (never a future date).
            date = min(date, _today())
            f.write_text(_get(ECFR_FULL.format(date=date, part=part)).text, encoding="utf-8")
            meta.write_text(json.dumps({"amended": date, "fetched": _today()}), encoding="utf-8")
        info = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
        soup = BeautifulSoup(f.read_text(encoding="utf-8"), "lxml-xml")
        for sub in soup.find_all("DIV6"):
            if sub.get("N") not in HIPAA_SUBPARTS[part]:
                continue
            sub_head = sub.find("HEAD").get_text(" ", strip=True) if sub.find("HEAD") else ""
            for sec in sub.find_all("DIV8"):
                head = sec.find("HEAD").get_text(" ", strip=True) if sec.find("HEAD") else ""
                n = sec.get("N", "")
                title = re.sub(r"^§\s*[\d.]+\s*", "", head).strip()
                text = _ecfr_text(sec)
                if not text or "[Reserved]" in head:
                    continue
                out.append({
                    "framework": "HIPAA", "ref": f"§ {n}", "title": title, "text": text,
                    "url": f"https://www.ecfr.gov/current/title-45/section-{n}",
                    "group": f"45 CFR Part {part} {sub_head}", "source": FRAMEWORKS["HIPAA"]["source"],
                    "fetched": info.get("fetched", _mtime(f)), "amended": info.get("amended", ""),
                })
    return out


# ------------------------------------------------------------------ Pakistan PDPB 2023
PDPB_URL = ("https://web.archive.org/web/20250828214923id_/https://www.moitt.gov.pk/SiteImage/Misc/files/"
            "Final%20Draft%20Personal%20Data%20Protection%20Bill%20May%202023.pdf")


def fetch_pdpb(refresh: bool = False) -> list[dict]:
    import pymupdf

    raw_dir = config.REG_RAW / "pdpb"
    raw_dir.mkdir(parents=True, exist_ok=True)
    f = raw_dir / "pdpb-2023.pdf"
    if refresh or not f.exists():
        f.write_bytes(_get(PDPB_URL).content)
    doc = pymupdf.open(f)
    pages = [p.get_text() for p in doc]
    # Drop the cover page and the table of contents (pages before "Statement of Objectives" body).
    full = "\n".join(pages)
    full = full.replace("–", "-").replace("—", "-").replace("�", "'")
    full = re.sub(r"\n\s*\d{1,2}\s*\n", "\n", full)          # page numbers
    full = re.sub(r"[ \t]+", " ", full)
    m0 = re.search(r"CHAPTER I\s*\n\s*PRELIMINARY", full)
    body = full[m0.start():] if m0 else full
    # Section headings look like: "7. Notice to the data subject. -" (section 1 is written "(1)").
    pat = re.compile(r"(?m)^\s*\(?(\d{1,2})[.)]\s+([A-Z][^\n]{2,120}?)(?:\.\s*-|\s*-\s)")
    marks = [(m.start(), m.group(1), m.group(2).strip()) for m in pat.finditer(body)]
    # Keep the first occurrence of each increasing section number (skips nested "1." lists).
    secs, last = [], 0
    for pos, num, title in marks:
        if int(num) == last + 1:
            secs.append((pos, num, title))
            last = int(num)
    chapter_pat = re.compile(r"(?m)^\s*CHAPTER\s+([IVXL]+)\s*\n\s*([A-Z][A-Z ,&'-]+)")
    chapters = [(m.start(), f"Chapter {m.group(1)} - {m.group(2).strip().title()}") for m in chapter_pat.finditer(body)]
    out = []
    for i, (pos, num, title) in enumerate(secs):
        end = secs[i + 1][0] if i + 1 < len(secs) else len(body)
        text = body[pos:end]
        text = re.sub(r"(?m)^\s*CHAPTER\s+[IVXL]+\s*\n.*$", "", text)
        text = _clean(re.sub(r"\n(?!\s*\(|\s*\d+\.)", " ", text))
        chap = ""
        for cpos, cname in chapters:
            if cpos <= pos:
                chap = cname
        out.append({
            "framework": "PDPB", "ref": f"Sec. {num}", "title": title, "text": text,
            "url": "https://moitt.gov.pk/ (Final Draft PDPB 2023, archived)", "group": chap,
            "source": FRAMEWORKS["PDPB"]["source"], "fetched": _mtime(f),
        })
    return out


def _mtime(f: Path) -> str:
    return dt.date.fromtimestamp(f.stat().st_mtime).isoformat()


FETCHERS = {"GDPR": fetch_gdpr, "HIPAA": fetch_hipaa, "PDPB": fetch_pdpb}


def fetch_all(refresh: bool = False, frameworks=None) -> dict[str, list[dict]]:
    res = {}
    for fw in frameworks or FETCHERS:
        if not refresh and (cached := load_processed(fw)):
            res[fw] = cached
            continue
        provs = FETCHERS[fw](refresh=refresh)
        (config.REG_PROCESSED / f"{fw.lower()}.json").write_text(
            json.dumps(provs, ensure_ascii=False, indent=1), encoding="utf-8")
        res[fw] = provs
    return res


def load_processed(fw: str) -> list[dict]:
    f = config.REG_PROCESSED / f"{fw.lower()}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
