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

## 4. QA candidate shortlist

The newest-sort [Ollama catalogue](https://ollama.com/search?o=newest) surfaced
LFM3 as a recent CPU-sized agent candidate. The following model metadata is
published by the model providers. Disk size is distinct from peak working
memory, and published language coverage does not establish Urdu quality.

| Model and role | Download and context | Published language coverage and licence | Nigran accuracy, speed and Urdu quality |
|---|---|---|---|
| `qwen3:1.7b` current agents | 1.4 GB; local context is set to 4,096 | Current multilingual baseline | Published project run 78.8%, 4.28 s/requirement. The project's Urdu writing probe reported garbled meaning. |
| `gemma3:4b` current Urdu and Roman Urdu writer | 3.4 GB | Current multilingual baseline | Project probe reported fluent Urdu, 11.4 s for the Urdu probe. Dedicated Roman Urdu output quality was not scored separately. |
| `embeddinggemma` current retriever | 2K context | Current multilingual baseline | Project top-1 English 2/2, Urdu 6/6, Roman Urdu 2/4, 70 ms/query. |
| [`lfm3:1.7b`](https://ollama.com/library/lfm3:1.7b) agent | 1.1 GB Q4, 256K | English and 15 other listed languages. Urdu is absent from the list. LFM Open License v1.0. | Pending |
| [`qwen3.5:2b`](https://ollama.com/library/qwen3.5/tags) agent and multilingual | 1.9 GB Q4, 256K | Family lists 201 languages and dialects. Apache 2.0. | Pending |
| [`qwen3.5:4b`](https://ollama.com/library/qwen3.5:4b) multilingual writer | 3.3 GB Q4, 256K | Same Qwen3.5 family. Apache 2.0. | Pending |
| [`qwen3-embedding:0.6b`](https://ollama.com/library/qwen3-embedding/tags) retriever | 639 MB, 32K | Family lists more than 100 languages. Urdu retrieval needs a direct test. See [upstream model card](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) for Apache 2.0 licence. | Pending |

The baseline model choices remain in the local `.env`. The benchmark stopped
at the Ollama warmup, so no candidate was promoted. Benchmark both current
models and shortlist candidates on the same CPU. Change one role at a
time, rebuild the knowledge base for a changed embedding model, and
compare the full gold set using incorrect `met` verdicts, accuracy, and
runtime in that order. For Urdu and Roman Urdu, score factual accuracy,
readability, script and retained citations independently. The benchmark now
captures both an English translation of a Roman Urdu question and a Roman Urdu
writing sample. It records writing speed and whether the sample retained its
citation. A fluent speaker should review the sample for meaning and readability.

When comparing embeddings, run `python scripts/build_kb.py` with each
embedding configuration. A normal rebuild reuses the bundled processed
regulatory snapshots, so every candidate sees the same law text. Use
`--refresh` only when intentionally updating that corpus.
