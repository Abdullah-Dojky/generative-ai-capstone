# Model selection study

Hardware: Intel Core i7-1165G7 (4 cores), 40 GB RAM, Intel Iris Xe (no CUDA GPU): **CPU-only inference**.
Goal: the smallest models that are still accurate, because every agent call costs seconds on a CPU.
Reproduce with `python scripts/benchmark_models.py --llm <models> --embed <models>` (raw numbers in
`docs/benchmark_results.json`).

## 1. Generator LLMs

Three probes that match what the agents do: a JSON audit verdict (4 cases), a short Urdu explanation and
a Roman-Urdu-to-English translation.

| Model | Size | Audit JSON (4 cases) | s / verdict | Urdu output | s | Roman Urdu -> English |
|---|---|---|---|---|---|---|
| qwen3:0.6b | 0.5 GB | 2/4 (3/4 with evidence-first prompt) | 2.2 | answered in English, no Urdu | 1.8 | correct |
| **qwen3:1.7b** | 1.4 GB | 2/4 | 3.3 | Urdu script but meaning garbled | 4.5 | **correct** |
| gemma3:1b | 0.8 GB | 2/4 | 2.2 | mixed scripts (Devanagari/Cyrillic slips) | 3.6 | correct |
| **gemma3:4b** | 3.4 GB | 2/4 (**4/4** with evidence-first prompt) | 6.1 | **fluent, correct Urdu** | 11.4 | correct |
| qwen3:4b-instruct | 2.5 GB | 3/4 | 6.0 | correct but repetitive | 25.3 | correct |

Findings
* Asking for **evidence -> reason -> verdict** (in that order) in a JSON schema helps small models
  considerably (gemma3:4b went from 2/4 to 4/4). The final auditor prompt uses this order.
* Only `gemma3:4b` writes Urdu that a reader would accept, so it is used **only** as the writer for
  Urdu / Roman Urdu prose (one call per report or answer). Everything else runs on `qwen3:1.7b`.
* Qwen3's "thinking" mode is disabled (`think: false`); it would add hundreds of hidden tokens per call.

## 2. Embedding models (cross-lingual retrieval)

12 queries (English, Urdu, Roman Urdu) against 8 English legal passages.

| Model | EN top-1 | Urdu top-1 | Roman Urdu top-1 | MRR | ms / query | Max input |
|---|---|---|---|---|---|---|
| nomic-embed-text | 1/2 | **0/6** | 2/4 | 0.46 | 44 | 8k tokens |
| paraphrase-multilingual | 2/2 | 6/6 | 2/4 | 0.90 | 45 | **128 tokens** |
| **embeddinggemma** | 2/2 | **6/6** | 2/4 | 0.87 | 70 | 2k tokens |

* The English-only `nomic-embed-text` fails completely on Urdu, which shows why a multilingual model
  is needed.
* `paraphrase-multilingual` scores slightly higher but truncates at 128 tokens, which would cut legal
  chunks of about 200 tokens. `embeddinggemma` (300M) handles 2k tokens and is the choice.
* Roman Urdu is weak for every embedder (2/4), so the Q&A agent first translates Roman Urdu and Urdu
  questions to English with `qwen3:1.7b` (about 0.8 s) and searches with both versions.

## 3. Throughput: parallel Ollama

| Setting | 1 call | 2 calls | 4 calls |
|---|---|---|---|
| Default Ollama (requests queued) | 2.8 s | 5.4 s | 10.1 s |
| `OLLAMA_NUM_PARALLEL=4` | 3.4 s | 3.8 s | **5.4 s** |

Batched decoding almost doubles throughput on this CPU, so `run.py` starts a dedicated Ollama instance on
port 11435 with `OLLAMA_NUM_PARALLEL=4` and the auditor runs 4 requirements at a time.
