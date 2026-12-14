"""Thin Ollama client: chat, structured JSON output and embeddings.

Speed choices for a CPU-only laptop:
* `think=False` turns off Qwen3's hidden reasoning (otherwise it writes hundreds of
  tokens before answering).
* `num_predict` caps output length per call; `keep_alive` keeps models in RAM.
* JSON-schema constrained decoding (`format=`) makes small models return valid JSON.
* Embeddings are cached on disk-less LRU and sent in batches.
"""
from __future__ import annotations

import json
import re
import threading
import time
from functools import lru_cache
from typing import Any

import requests

from . import config

_session = requests.Session()
_stats_lock = threading.Lock()
STATS = {"llm_calls": 0, "llm_seconds": 0.0, "embed_calls": 0, "prompt_tokens": 0, "output_tokens": 0}


class OllamaError(RuntimeError):
    pass


_base_url = config.OLLAMA_URL


def base_url() -> str:
    return _base_url


def _post(path: str, payload: dict, timeout: int = 600) -> dict:
    global _base_url
    url = _base_url  # the URL this request uses (other threads may switch _base_url meanwhile)
    try:
        r = _session.post(f"{url}{path}", json=payload, timeout=timeout)
    except requests.ConnectionError as e:
        if url != config.OLLAMA_FALLBACK_URL:
            _base_url = config.OLLAMA_FALLBACK_URL  # dedicated fast server not running
            return _post(path, payload, timeout)
        raise OllamaError(f"Cannot reach Ollama at {url}. Start it with `ollama serve`.") from e
    if r.status_code != 200:
        raise OllamaError(f"Ollama {path} failed ({r.status_code}): {r.text[:300]}")
    return r.json()


def chat(
    messages: list[dict] | str,
    *,
    model: str | None = None,
    system: str | None = None,
    schema: dict | None = None,
    temperature: float = 0.0,
    max_tokens: int = 400,
    num_ctx: int | None = None,
) -> str:
    """One chat completion. Returns the assistant text (JSON text if `schema`)."""
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    if system:
        messages = [{"role": "system", "content": system}] + messages
    payload: dict[str, Any] = {
        "model": model or config.LLM_MODEL,
        "messages": messages,
        "stream": False,
        "think": False,
        "keep_alive": config.KEEP_ALIVE,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
            "num_ctx": num_ctx or config.NUM_CTX,
            "top_k": 20,
        },
    }
    if schema is not None:
        payload["format"] = schema
    t0 = time.perf_counter()
    try:
        data = _post("/api/chat", payload)
    except OllamaError as e:
        # Models without a thinking mode reject the `think` flag on some versions.
        if "think" in str(e).lower():
            payload.pop("think", None)
            data = _post("/api/chat", payload)
        else:
            raise
    dt = time.perf_counter() - t0
    with _stats_lock:
        STATS["llm_calls"] += 1
        STATS["llm_seconds"] += dt
        STATS["prompt_tokens"] += int(data.get("prompt_eval_count") or 0)
        STATS["output_tokens"] += int(data.get("eval_count") or 0)
    text = (data.get("message") or {}).get("content", "")
    # Defensive: strip any <think> block if a model ignores think=False.
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def chat_json(prompt: str, schema: dict, **kw) -> dict:
    """Chat with JSON-schema constrained output, parsed to a dict (never raises on bad JSON)."""
    text = chat(prompt, schema=schema, **kw)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return {}


# ---------------------------------------------------------------- embeddings
# EmbeddingGemma was trained with task prompts; using them improves retrieval.
def _prefix(text: str, kind: str, model: str) -> str:
    if "embeddinggemma" in model:
        return f"task: search result | query: {text}" if kind == "query" else f"title: none | text: {text}"
    if "nomic" in model:
        return f"search_query: {text}" if kind == "query" else f"search_document: {text}"
    return text


def embed(texts: list[str], kind: str = "doc", model: str | None = None, batch: int = 32) -> list[list[float]]:
    model = model or config.EMBED_MODEL
    out: list[list[float]] = []
    for i in range(0, len(texts), batch):
        part = [_prefix(t, kind, model) for t in texts[i : i + batch]]
        data = _post("/api/embed", {"model": model, "input": part, "keep_alive": config.KEEP_ALIVE, "truncate": True})
        out.extend(data["embeddings"])
        with _stats_lock:
            STATS["embed_calls"] += 1
    return out


@lru_cache(maxsize=4096)
def _embed_query_cached(text: str, model: str) -> tuple[float, ...]:
    return tuple(embed([text], kind="query", model=model)[0])


def embed_query(text: str, model: str | None = None) -> list[float]:
    return list(_embed_query_cached(text, model or config.EMBED_MODEL))


# ---------------------------------------------------------------- health
def list_models() -> list[str]:
    try:
        r = _session.get(f"{_base_url}/api/tags", timeout=5)
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        if _base_url != config.OLLAMA_FALLBACK_URL:
            _set_fallback()
            return list_models()
        return []


def _set_fallback():
    global _base_url
    _base_url = config.OLLAMA_FALLBACK_URL


def health() -> dict:
    models = list_models()
    def has(name: str) -> bool:
        base = name if ":" in name else name + ":latest"
        return any(m == name or m == base for m in models)
    return {
        "ollama": bool(models),
        "url": _base_url,
        "parallel_server": _base_url == config.OLLAMA_URL,
        "llm": has(config.LLM_MODEL),
        "embed": has(config.EMBED_MODEL),
        "models": models,
    }


def warmup() -> None:
    """Load both models into RAM so the first user request is fast."""
    try:
        chat("hi", max_tokens=1)
        embed_query("warmup")
    except Exception:
        pass


def chat_stream(messages: list[dict] | str, *, model: str | None = None, system: str | None = None,
                temperature: float = 0.2, max_tokens: int = 400):
    """Yield the answer piece by piece (lower perceived latency in the UI)."""
    global _base_url
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    if system:
        messages = [{"role": "system", "content": system}] + messages
    payload = {"model": model or config.LLM_MODEL, "messages": messages, "stream": True, "think": False,
               "keep_alive": config.KEEP_ALIVE,
               "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": config.NUM_CTX}}
    if "qwen" not in payload["model"]:
        payload.pop("think")
    t0 = time.perf_counter()
    try:
        r = _session.post(f"{_base_url}/api/chat", json=payload, stream=True, timeout=600)
    except requests.ConnectionError:
        _set_fallback()
        r = _session.post(f"{_base_url}/api/chat", json=payload, stream=True, timeout=600)
    r.raise_for_status()
    for line in r.iter_lines():
        if not line:
            continue
        data = json.loads(line)
        piece = (data.get("message") or {}).get("content", "")
        if piece:
            yield piece
        if data.get("done"):
            with _stats_lock:
                STATS["llm_calls"] += 1
                STATS["llm_seconds"] += time.perf_counter() - t0
                STATS["output_tokens"] += int(data.get("eval_count") or 0)
            break
