"""Uploaded-document handling: parse files to text, split into clauses, index for RAG."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

from . import config
from .retrieval import HybridIndex, split_text

SUPPORTED = (".pdf", ".docx", ".txt", ".md", ".html", ".htm")


def load_document(data: bytes, filename: str) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        import pymupdf
        doc = pymupdf.open(stream=data, filetype="pdf")
        pages = [p.get_text("text", sort=True) for p in doc]
        text = "\n\n".join(pages)
        if len(text.strip()) < 50 * max(1, len(pages)) * 0.2:
            raise ValueError("This PDF has almost no text layer (scanned image?). Please upload a text-based PDF or DOCX.")
    elif name.endswith(".docx"):
        import docx
        d = docx.Document(io.BytesIO(data))
        parts = []
        for block in d.element.body.iterchildren():
            tag = block.tag.rsplit("}", 1)[-1]
            if tag == "p":
                txt = "".join(n.text or "" for n in block.iter() if n.tag.endswith("}t"))
                parts.append(txt)
            elif tag == "tbl":
                for row in block.iter():
                    if row.tag.endswith("}tr"):
                        cells = []
                        for cell in row.iter():
                            if cell.tag.endswith("}tc"):
                                cells.append("".join(n.text or "" for n in cell.iter() if n.tag.endswith("}t")).strip())
                        parts.append(" | ".join(cells))
        text = "\n".join(parts)
    elif name.endswith((".html", ".htm")):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(data, "lxml")
        for s in soup(["script", "style", "nav", "footer"]):
            s.decompose()
        text = soup.get_text("\n")
    else:
        for enc in ("utf-8-sig", "utf-16", "cp1252"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = data.decode("utf-8", errors="replace")
    text = text.replace("\r", "").replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()
    if not text:
        raise ValueError("No text could be extracted from this file.")
    return text[: config.MAX_DOC_CHARS]


_HEADING = re.compile(
    r"^(#{1,6}\s+.+|(\d+(\.\d+)*|[IVX]+|[A-Z])[.)]\s+[A-Z؀-ۿ].{0,90}|[A-Z][A-Z0-9 ,&/'()-]{3,80}|"
    r"(Section|Article|Clause|Part|Schedule|Annex)\s+\S+.{0,80})$")


def _is_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 100 or s.endswith((".", ",", ";")) and not re.match(r"^\d+(\.\d+)*\.\s", s):
        return False
    if _HEADING.match(s):
        return True
    # Short Title-Case or Urdu line without final punctuation.
    words = s.split()
    if 1 <= len(words) <= 9 and not s.endswith((".", ":", "۔")):
        caps = sum(w[:1].isupper() for w in words if w[:1].isalpha())
        urdu = bool(re.search(r"[؀-ۿ]", s))
        return caps >= max(1, len(words) * 0.6) or (urdu and len(words) <= 6)
    return False


@dataclass
class Clause:
    id: str
    heading: str
    text: str
    order: int


def segment(text: str, max_chars: int = 700) -> list[Clause]:
    """Split a document into heading-aware clauses (each fits one retrieval chunk)."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in text.split("\n"):
        if _is_heading(line) and len(line.strip()) > 2:
            sections.append((line.strip().lstrip("#").strip(), []))
        else:
            sections[-1][1].append(line)
    clauses, n = [], 0
    for heading, lines in sections:
        body = "\n".join(lines).strip()
        if not body and heading:
            body = heading
        if not body:
            continue
        for part in split_text(body, max_chars, overlap=80):
            n += 1
            clauses.append(Clause(f"C{n}", heading, part, n))
    return clauses


class DocumentIndex:
    """RAG index over one uploaded document's clauses."""

    def __init__(self, clauses: list[Clause]):
        self.clauses = clauses
        self.by_id = {c.id: c for c in clauses}
        texts = [(f"{c.heading}\n{c.text}" if c.heading and c.heading not in c.text else c.text) for c in clauses]
        self.index = HybridIndex().build([c.id for c in clauses], texts,
                                         [{"heading": c.heading, "order": c.order} for c in clauses])

    def search(self, query: str, k: int = 3, extra_queries=None):
        return self.index.search(query, k=k, extra_queries=extra_queries)
