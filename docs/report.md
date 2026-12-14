# Nigran AI: Technical Report

Autonomous regulatory compliance and audit agent. Multi-agent RAG on local Ollama models, with an MCP
server for regulatory data, working in English, Urdu and Roman Urdu.

## 1. Problem

Small companies in Pakistan write privacy policies, patient intake forms and data processing contracts
without a lawyer. They often serve users in the EU or handle health data, so three laws can apply at
once: the EU GDPR, the US HIPAA Privacy Rule and Pakistan's Personal Data Protection Bill (PDPB 2023
draft). Reading the document against each law clause by clause is slow and needs legal training.

Nigran takes the document, finds which laws apply, checks every requirement of those laws against the
text, and writes a strict report with a score, quoted evidence, the exact legal reference and a fix for
each gap. The report and a chat assistant are available in English, Urdu and Roman Urdu.

A hard constraint shaped the design: everything runs locally on a laptop CPU (Intel i7-1165G7, 4 cores,
no GPU). No document leaves the machine, which matters for contracts and patient forms, but every model
call costs seconds.

## 2. Architecture

The audit is a LangGraph state machine with seven agents and one reflection loop:

| # | Agent | Job | Model |
|---|---|---|---|
| 1 | Coordinator | Language, document type, which laws apply (LLM decision plus keyword evidence) | qwen3:1.7b |
| 2 | Document Analyst | Splits the document into clauses, builds a hybrid index, flags sensitive data | embeddinggemma |
| 3 | Regulatory Researcher | Gets checklists and law text through MCP, retrieves the best clauses per requirement | embeddinggemma |
| 4 | Compliance Auditor | One JSON verdict per requirement: passage, quote, reason, status. 4 run in parallel | qwen3:1.7b |
| 5 | Critic | Verifies every quote, flags vague wording, sends doubtful verdicts back (max 1 round) | rules |
| 6 | Risk Analyst | Severity-weighted score per law, risk level, ranked priorities | code |
| 7 | Report Writer | Executive summary in the chosen language, with a script check and template fallback | qwen3:1.7b / gemma3:4b |

The chat side has its own small pipeline: language detection, translation of the question to English,
a router (which laws, the uploaded document, the audit findings), parallel retrieval, a cited English
answer, and a Translator agent for Urdu and Roman Urdu.

### 2.1 Why these agent boundaries

Each agent has one job that can be tested alone. Only two agents (Coordinator, Auditor) make decisions
with an LLM. The Critic and the Risk Analyst are deliberately rule-based. A 1.7B model is not a
reliable judge of its own output, but string matching is. Scores also have to be reproducible, so they
come from code and not from a model.

### 2.2 MCP server

`nigran/mcp_server.py` is an MCP server (`nigran-regulatory`, MCP Python SDK 2.3, stdio transport) with
seven tools: `list_frameworks`, `search_regulations`, `get_provision`, `get_checklist`,
`check_for_updates`, `sync_regulations` and `audit_document`, plus a `regulation://{framework}/{ref}`
resource. The agents never touch the knowledge base directly. They call these tools through
`mcp_client.py`, the same way any other MCP client (Claude Desktop, an IDE) could. An audit makes
about 12 to 30 MCP calls, and the UI lists each one with its arguments and timing.

`check_for_updates` asks the live sources for their latest version (for example the eCFR amendment date
for 45 CFR Part 164) and compares it with the stored copy. `sync_regulations` re-downloads and
re-indexes only what changed. The server falls back to an in-process tool layer if the subprocess cannot
start, so the app still works.

### 2.3 Regulatory data

| Law | Source | Units | Chunks |
|---|---|---|---|
| GDPR | gdpr-info.eu, one page per article (EUR-Lex blocks bots) | 99 articles | 300 |
| HIPAA | eCFR versioner API, 45 CFR Parts 160 and 164 | 96 sections | 534 |
| PDPB 2023 | MoITT draft PDF (via a Wayback snapshot, the original link is dead) | 59 sections | 126 |

On top of the raw law text there is a hand-written checklist of 46 requirements (`checklists.py`). Each
one has the legal reference, a severity, the document types it applies to, a rubric (what counts as met
and as partial), search queries, English and Urdu keywords, and the title and fix in all three languages.
Storing the structured parts in three languages means statuses and fixes are never machine-translated.

## 3. Retrieval

Two indexes are used: one for the law (ChromaDB, persistent) and one built per document in memory.
Both are hybrid: dense vectors from `embeddinggemma` plus BM25, fused with Reciprocal Rank Fusion
(k = 60).

Three changes made retrieval work for this task:

1. Several queries per requirement. The requirement text, its "must" sentence and its Urdu keywords are
   each searched, then fused. This lets an English requirement find a clause in an Urdu document.
2. Keyword-aware reranking. RRF alone diluted strong exact matches (PDPB-02 kept missing the sharing
   clause). The final score is `rrf_score / top_score + 0.25 * min(keyword_hits, 3)`.
3. Task prefixes for embeddinggemma (`task: search result | query:` and `title: none | text:`), which the
   model was trained with.

Law retrieval takes about 70 ms. Document indexing takes a few seconds per document.

## 4. Model selection

Full numbers are in `docs/model_selection.md`. Short version:

* Agents: `qwen3:1.7b` with thinking turned off and JSON-schema constrained output. 3.3 s per verdict.
  `gemma3:4b` was also tested as the auditor and was both slower and less accurate (table below).
* Urdu prose: only `gemma3:4b` wrote Urdu a reader would accept. It is used just for the summary and the
  translation step, so it runs once per report or answer.
* Embeddings: `embeddinggemma` found the right passage for 6 of 6 Urdu queries. The English-only
  `nomic-embed-text` found 0 of 6. Roman Urdu was weak for every embedder (2 of 4), so Roman Urdu
  questions are translated to English before search.
* Speed: a second Ollama server on port 11435 with `OLLAMA_NUM_PARALLEL=4` runs four auditor calls at
  once. Four calls take 5.4 s instead of 10.1 s. If it is not running, the client falls back to the
  normal Ollama on port 11434.

## 5. Guardrails

* The Auditor sees only retrieved passages and has to quote one. The Critic checks the quote against
  the document (exact match or at least 80% token overlap). An unverified "met" becomes "partial".
* Vague promises ("as long as necessary", "industry-standard security", "we take privacy seriously") are
  detected by pattern and cannot count as fully met.
* An absence detector marks a requirement "missing" without an LLM call when no clause has any of its
  keywords and the best similarity is under 0.40. This removed most hallucinated "met" verdicts on
  topics the document never mentions.
* Doubtful verdicts get one more round with more passages and the Critic's note. The loop is bounded.
* Generated text in the wrong script (Hindi, Bengali, Cyrillic, CJK fragments) is stripped. A summary
  that fails the script check is regenerated once, then replaced with a template built from verified
  facts.

## 6. Evaluation

`eval/gold.json` holds 66 hand-labelled verdicts over 5 fictional documents: a fintech privacy policy,
a clinic intake form, a SaaS data processing agreement, a HIPAA notice of privacy practices and an Urdu
privacy notice. Where a careful auditor could reasonably pick two labels, both are accepted
("accuracy"). "Strict accuracy" only accepts the first label. A **false compliance** is the worst
error: the gold label says partial or missing but the system says met.

The table shows how the design changed the numbers (same documents, same labels):

| Version | Change | Accuracy | Strict | False compliance | False alarm | s / requirement |
|---|---|---|---|---|---|---|
| v1 | Baseline pipeline | 0.591 | 0.530 | 5 | 0 | 5.03 |
| v2 | Keyword rerank, absence detector | 0.727 | 0.667 | 2 | 1 | 3.47 |
| v2 with gemma3:4b auditor | Bigger model, same pipeline | 0.682 | 0.621 | 3 | 1 | 7.77 |
| v3 | Critic: vague wording, keyword grounding | 0.758 | 0.682 | 1 | 0 | 4.78 |
| v4 | Urdu keywords for every requirement | 0.788 | 0.727 | 1 | 0 | 4.28 |

v4 is the final version. A last full run after the coordinator and report-writer fixes gave the same
accuracy (0.788, strict 0.727, 1 false compliance). Its timing is not counted, because a chat test was
using the same Ollama server during that run.

Other results: document type 5 of 5 correct, framework recall 1.0, and every "met" or "partial" verdict
quoted text that really exists in the document (grounded = 1.0).

The biggest gains came from the pipeline, not the model. Swapping the 1.7B auditor for a 4B one made
accuracy worse and doubled the time. Better retrieval, the absence detector and the Critic took accuracy
from 0.59 to 0.79 and false compliance from 5 to 1.

What still goes wrong:

* Over-strict "partial" on clauses a lawyer would accept as met (HIPAA notice N02 and N04). This is
  the safer error direction for a compliance tool.
* The Urdu document is the hardest (0.64). The model sometimes calls a short Urdu clause "met" where the
  gold label is "partial".
* "partial" versus "missing" on topics that are mentioned only in passing.

There are 21 automated tests (`pytest -q`). They cover language detection, parsing, retrieval fusion,
quote verification, risk levels, checklist integrity and the MCP tools over a real stdio connection.

## 7. Speed

| Step | Typical time |
|---|---|
| MCP server start and connect | about 2 s |
| Full audit, one law (about 10 requirements) | 35 to 50 s |
| Full audit, two laws (about 20 requirements) | 60 to 90 s |
| Chat answer in English | 10 to 20 s, first words after a few seconds |
| Chat answer in Urdu / Roman Urdu | 20 to 40 s (extra translation step) |

All of this runs on a 4-core laptop CPU with no GPU.

## 8. Limitations

* It reads what a document says, not what a company does. It is a pre-audit, not legal advice.
* The PDPB is still a draft. When the final Act is published, `sync_regulations` and the checklist both
  need updating.
* The gold set is small (66 labels, 5 documents) and was labelled by us, so the numbers show the trend
  between versions more than the true accuracy on real documents.
* Urdu output from a 4B model is readable but not always polished. Legal terms sometimes come out
  literally.
* Scanned PDFs need OCR first.

## 9. How to run

```
setup.bat          (creates .venv, installs requirements, pulls the Ollama models)
run.bat            (starts the fast Ollama server, builds the knowledge base if empty, opens the UI)
python eval/run_eval.py --tag mytest
python scripts/audit_cli.py data/samples/clinic_intake_form.md --lang ur
python scripts/ask.py "Kya customer apna data delete karwa sakta hai?"
pytest -q
```
