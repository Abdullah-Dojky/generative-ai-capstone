"""Hybrid retrieval used by every RAG step.

* Dense: multilingual embeddings (EmbeddingGemma via Ollama) -> cosine similarity.
  Works across languages, so an Urdu question finds English law text.
* Sparse: BM25 keyword search (exact legal terms like "72 hours", "§ 164.508").
* Fusion: Reciprocal Rank Fusion (RRF) of the two rankings.

`HybridIndex` is an in-memory index (used for uploaded documents).
The regulation knowledge base (`kb.py`) persists the same chunks in ChromaDB.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
from rank_bm25 import BM25Okapi

from . import config, llm

_STOP = set("""a an the and or of to in on for by with from as at is are be been was were this that these those it its
we our us you your they their he she his her them which who whom what when where how why not no any all may shall will
can must should would could such other than then there here into upon about under over also if each per""".split())
_URDU_STOP = set("کا کی کے میں ہے ہیں اور کو سے پر یہ وہ کہ نہیں بھی تو ہو گا گی ایک جو".split())


def tokenize(text: str) -> list[str]:
    text = text.lower()
    toks = re.findall(r"[a-z0-9]+(?:[.'][a-z0-9]+)*|[؀-ۿ]+", text)
    out = []
    for t in toks:
        if t in _STOP or t in _URDU_STOP or len(t) < 2 and not t.isdigit():
            continue
        if t.isascii() and len(t) > 4:  # light stemming
            for suf in ("ations", "ation", "ings", "ing", "ies", "ed", "es", "s"):
                if t.endswith(suf) and len(t) - len(suf) >= 4:
                    t = t[: -len(suf)]
                    break
        out.append(t)
    return out


def rrf(rankings: list[list[int]], k: int = 60) -> dict[int, float]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank + 1)
    return scores


def split_text(text: str, max_chars: int = config.CHUNK_CHARS, overlap: int = 120) -> list[str]:
    """Split on paragraph / sentence boundaries into chunks of about max_chars."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []
    paras = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    pieces: list[str] = []
    for p in paras:
        if len(p) <= max_chars:
            pieces.append(p)
        else:  # long paragraph -> sentences (English . ; Urdu ۔)
            sents = re.split(r"(?<=[.;:۔؟?!])\s+", p)
            buf = ""
            for s in sents:
                if len(buf) + len(s) > max_chars and buf:
                    pieces.append(buf.strip())
                    buf = ""
                while len(s) > max_chars:  # a run-on "sentence" (tables, lists without punctuation)
                    pieces.append(s[:max_chars])
                    s = s[max_chars - overlap:]
                buf += " " + s
            if buf.strip():
                pieces.append(buf.strip())
    chunks, cur = [], ""
    for p in pieces:
        if len(cur) + len(p) + 1 > max_chars and cur:
            chunks.append(cur.strip())
            tail = cur[-overlap:]
            cur = tail[tail.find(" ") + 1:] if " " in tail else ""
        cur += ("\n" if cur else "") + p
    if cur.strip():
        chunks.append(cur.strip())
    return chunks


@dataclass
class Hit:
    id: str
    text: str
    meta: dict
    score: float
    dense: float = 0.0


@dataclass
class HybridIndex:
    """In-memory dense + BM25 index."""
    ids: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    metas: list[dict] = field(default_factory=list)
    vectors: np.ndarray | None = None
    bm25: BM25Okapi | None = None

    def build(self, ids, texts, metas, vectors=None):
        self.ids, self.texts, self.metas = list(ids), list(texts), list(metas)
        if vectors is None:
            vectors = llm.embed(self.texts, kind="doc") if self.texts else []
        v = np.asarray(vectors, dtype=np.float32)
        if len(v):
            v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-9
        self.vectors = v
        self.bm25 = BM25Okapi([tokenize(t) or ["_"] for t in self.texts]) if self.texts else None
        return self

    def __len__(self):
        return len(self.texts)

    def search(self, query: str, k: int = config.TOP_K, where: dict | None = None,
               extra_queries: list[str] | None = None, qvec: list[float] | None = None) -> list[Hit]:
        if not self.texts:
            return []
        allowed = np.arange(len(self.texts))
        if where:
            allowed = np.array([i for i, m in enumerate(self.metas)
                                if all(m.get(key) == val for key, val in where.items())], dtype=int)
            if not len(allowed):
                return []
        queries = [query] + list(extra_queries or [])
        rankings = []
        dense_best = np.zeros(len(self.texts), dtype=np.float32)
        for qi, q in enumerate(queries):
            v = np.asarray(qvec if (qi == 0 and qvec is not None) else llm.embed_query(q), dtype=np.float32)
            v /= np.linalg.norm(v) + 1e-9
            sims = self.vectors[allowed] @ v
            dense_best[allowed] = np.maximum(dense_best[allowed], sims)
            rankings.append([int(allowed[i]) for i in np.argsort(-sims)[: max(k * 4, 20)]])
            bm = self.bm25.get_scores(tokenize(q))[allowed]
            order = [int(allowed[i]) for i in np.argsort(-bm)[: max(k * 4, 20)] if bm[i] > 0]
            if order:
                rankings.append(order)
        fused = rrf(rankings)
        best = sorted(fused, key=lambda i: -fused[i])[:k]
        return [Hit(self.ids[i], self.texts[i], self.metas[i], fused[i], float(dense_best[i])) for i in best]
