"""Central settings. Every value can be overridden with an environment variable
or a `.env` file in the project root, so agent code never changes when you swap
models (same idea as config.py in the CS4106 Software House guide)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REG_RAW = DATA / "regulations" / "raw"
REG_PROCESSED = DATA / "regulations" / "processed"
CHROMA_DIR = DATA / "chroma"
SAMPLES = DATA / "samples"
REPORTS = DATA / "reports"


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

# run.py starts a dedicated Ollama on port 11435 with OLLAMA_NUM_PARALLEL=4 (about 2x faster for the
# parallel auditor). If it is not running we fall back to the normal Ollama on 11434.
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11435")
OLLAMA_FALLBACK_URL = os.getenv("OLLAMA_FALLBACK_URL", "http://127.0.0.1:11434")

# Small, fast models (CPU-only laptop). See docs/model_selection.md for the benchmark.
LLM_MODEL = os.getenv("NIGRAN_LLM", "qwen3:1.7b")          # agents: auditor, coordinator, reporter, Q&A
FAST_MODEL = os.getenv("NIGRAN_FAST_LLM", "qwen3:1.7b")    # translation / query rewriting
EMBED_MODEL = os.getenv("NIGRAN_EMBED", "embeddinggemma")  # multilingual (EN / Urdu) embeddings

# Report/answer writer per language. Small Qwen writes good English; Urdu script needs Gemma.
WRITER_MODELS = {
    "en": os.getenv("NIGRAN_WRITER_EN", LLM_MODEL),
    "ur": os.getenv("NIGRAN_WRITER_UR", "gemma3:4b"),
    "roman": os.getenv("NIGRAN_WRITER_ROMAN", "gemma3:4b"),
}


def writer_model(lang: str) -> str:
    return WRITER_MODELS.get(lang, LLM_MODEL)


NUM_CTX = int(os.getenv("NIGRAN_NUM_CTX", "4096"))
KEEP_ALIVE = os.getenv("NIGRAN_KEEP_ALIVE", "30m")
LLM_WORKERS = int(os.getenv("NIGRAN_LLM_WORKERS", "4"))     # parallel auditor calls

# Retrieval
CHUNK_CHARS = int(os.getenv("NIGRAN_CHUNK_CHARS", "900"))
TOP_K = int(os.getenv("NIGRAN_TOP_K", "5"))

# Guardrails
MAX_REFLECTION_ROUNDS = int(os.getenv("NIGRAN_MAX_REFLECTION", "1"))
MAX_DOC_CHARS = int(os.getenv("NIGRAN_MAX_DOC_CHARS", "200000"))

for d in (REG_RAW, REG_PROCESSED, CHROMA_DIR, SAMPLES, REPORTS):
    d.mkdir(parents=True, exist_ok=True)
