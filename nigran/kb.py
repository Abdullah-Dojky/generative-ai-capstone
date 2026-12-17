"""Regulatory knowledge base: live-fetched law text -> chunks -> ChromaDB (dense) + BM25 (sparse).

The MCP server (`mcp_server.py`) is the only component that talks to this module at
run time; agents reach the law through MCP tools.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time

import chromadb
import numpy as np
from rank_bm25 import BM25Okapi

from . import config, llm
from .regulations import fetchers
from .retrieval import Hit, rrf, split_text, tokenize

COLLECTION = "regulations_" + config.EMBED_MODEL.replace(":", "_").replace("/", "_").replace(".", "_")
MANIFEST = config.REG_PROCESSED / f"manifest_{COLLECTION}.json"


def chunk_provisions(provs: list[dict]) -> list[dict]:
    chunks = []
    for p in provs:
        header = f"{p['framework']} {p['ref']} - {p['title']}"
        parts = split_text(p["text"], config.CHUNK_CHARS)
        for i, part in enumerate(parts):
            chunks.append({
                "id": f"{p['framework']}|{p['ref']}|{i}",
                "text": f"{header}\n{part}",
                "meta": {"framework": p["framework"], "ref": p["ref"], "title": p["title"][:200],
                         "url": p.get("url", ""), "group": p.get("group", ""), "part": i, "n_parts": len(parts)},
            })
    return chunks


def _hash(provs: list[dict]) -> str:
    h = hashlib.sha256()
    for p in provs:
        h.update((p["ref"] + p["text"]).encode("utf-8"))
    return h.hexdigest()[:16]


class RegulationKB:
    def __init__(self):
        self.client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        self.col = self.client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
        self.provisions: dict[str, dict[str, dict]] = {}
        self._lock = threading.Lock()
        self._load_sparse()

    # ---------------------------------------------------------------- build / update
    def manifest(self) -> dict:
        return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}

    def build(self, frameworks=None, refresh: bool = False, progress=print) -> dict:
        """Fetch (or reuse cached) law text and (re)index frameworks whose text changed."""
        frameworks = frameworks or list(fetchers.FETCHERS)
        man = self.manifest()
        report = {}
        for fw in frameworks:
            t0 = time.time()
            provs = fetchers.fetch_all(refresh=refresh, frameworks=[fw])[fw]
            digest = _hash(provs)
            chunks = chunk_provisions(provs)
            # Compare with the index itself: the manifest comes with the repo, so after a `git pull`
            # it can describe newer law text than the index on this computer holds.
            if self._indexed(fw) == {c["id"]: c["text"] for c in chunks}:
                report[fw] = {"status": "unchanged", "provisions": len(provs), "chunks": len(chunks)}
                progress(f"{fw}: unchanged ({len(provs)} provisions)")
                continue
            progress(f"{fw}: embedding {len(chunks)} chunks with {config.EMBED_MODEL} ...")
            vecs = llm.embed([c["text"] for c in chunks], kind="doc")
            with self._lock:
                old = self.col.get(where={"framework": fw}, include=[])["ids"]
                for i in range(0, len(old), 2000):
                    self.col.delete(ids=old[i:i + 2000])
                for i in range(0, len(chunks), 500):
                    part = chunks[i:i + 500]
                    self.col.add(ids=[c["id"] for c in part], documents=[c["text"] for c in part],
                                 metadatas=[c["meta"] for c in part], embeddings=vecs[i:i + 500])
            man[fw] = {"hash": digest, "provisions": len(provs), "chunks": len(chunks),
                       "indexed": time.strftime("%Y-%m-%d %H:%M"), "source": fetchers.FRAMEWORKS[fw]["source"],
                       "amended": max((p.get("amended", "") for p in provs), default="")}
            report[fw] = {"status": "indexed", "provisions": len(provs), "chunks": len(chunks),
                          "seconds": round(time.time() - t0, 1)}
            progress(f"{fw}: indexed {len(chunks)} chunks in {time.time() - t0:.0f}s")
        MANIFEST.write_text(json.dumps(man, indent=1), encoding="utf-8")
        self._load_sparse()
        return report

    def _indexed(self, fw: str) -> dict[str, str]:
        data = self.col.get(where={"framework": fw}, include=["documents"])
        return dict(zip(data["ids"], data["documents"]))

    def _load_sparse(self):
        data = self.col.get(include=["documents", "metadatas"])
        self.ids, self.docs, self.metas = data["ids"], data["documents"], data["metadatas"]
        self.bm25 = BM25Okapi([tokenize(d) or ["_"] for d in self.docs]) if self.docs else None
        self.provisions = {fw: {p["ref"]: p for p in fetchers.load_processed(fw)} for fw in fetchers.FETCHERS}

    # ---------------------------------------------------------------- query
    def search(self, query: str, framework: str | None = None, ref: str | None = None,
               k: int = config.TOP_K) -> list[Hit]:
        if not self.docs:
            return []
        where = {}
        if framework:
            where["framework"] = framework.upper()
        if ref:
            where["ref"] = ref
        cw = None if not where else (where if len(where) == 1 else {"$and": [{k_: v} for k_, v in where.items()]})
        n = min(max(k * 4, 20), len(self.docs))
        qv = llm.embed_query(query)
        res = self.col.query(query_embeddings=[qv], n_results=n, where=cw, include=["distances"])
        pos = {cid: i for i, cid in enumerate(self.ids)}
        dense_rank = [pos[c] for c in res["ids"][0] if c in pos]
        dense_sim = {pos[c]: 1 - d for c, d in zip(res["ids"][0], res["distances"][0]) if c in pos}
        rankings = [dense_rank]
        bm = self.bm25.get_scores(tokenize(query))
        allowed = [i for i, m in enumerate(self.metas) if all(m.get(a) == b for a, b in where.items())]
        sparse = sorted((i for i in allowed if bm[i] > 0), key=lambda i: -bm[i])[:n]
        if sparse:
            rankings.append(sparse)
        fused = rrf(rankings)
        best = sorted(fused, key=lambda i: -fused[i])[:k]
        return [Hit(self.ids[i], self.docs[i], self.metas[i], fused[i], dense_sim.get(i, 0.0)) for i in best]

    def get_provision(self, framework: str, ref: str) -> dict | None:
        provs = self.provisions.get(framework.upper(), {})
        if ref in provs:
            return provs[ref]
        norm = lambda s: s.lower().replace("article", "art.").replace("section", "sec.").replace(" ", "").replace("§", "")
        for r, p in provs.items():
            if norm(r) == norm(ref):
                return p
        return None

    def stats(self) -> dict:
        man = self.manifest()
        return {fw: {**fetchers.FRAMEWORKS[fw], **man.get(fw, {})} for fw in fetchers.FETCHERS}


_KB: RegulationKB | None = None
_KB_LOCK = threading.Lock()


def get_kb() -> RegulationKB:
    global _KB
    with _KB_LOCK:  # MCP tools run in worker threads; create the Chroma client only once
        if _KB is None:
            _KB = RegulationKB()
    return _KB
