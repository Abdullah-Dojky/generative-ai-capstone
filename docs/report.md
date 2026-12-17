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
eight tools: `list_frameworks`, `search_regulations`, `get_provision`, `get_checklist`,
`check_for_updates`, `sync_regulations`, `audit_document` and `scan_website`, plus a `regulation://{framework}/{ref}`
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
| GDPR | gdpr-info.eu, one page per article (EUR-Lex blocks bots) | 99 articles | 309 |
| HIPAA | eCFR versioner API, 45 CFR Parts 160 and 164 | 101 sections | 546 |
| PDPB 2023 | MoITT draft PDF (via a Wayback snapshot, the original link is dead) | 59 sections | 126 |

On top of the raw law text there is a hand-written checklist of 51 requirements (23 GDPR, 17 HIPAA, 11 PDPB) (`checklists.py`). Each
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
  the document. The QA revision uses contiguous normalized wording for verification. An unverified
  "met" becomes "partial".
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
| v1 | Baseline pipeline | 0.591 | 0.530 | 13 | 0 | 5.03 |
| v2 | Keyword rerank, absence detector | 0.727 | 0.667 | 10 | 1 | 3.47 |
| v2 with gemma3:4b auditor | Bigger model, same pipeline | 0.682 | 0.621 | 17 | 1 | 7.77 |
| v3 | Critic: vague wording, keyword grounding | 0.758 | 0.682 | 5 | 0 | 4.78 |
| v4 | Urdu keywords for every requirement | 0.788 | 0.727 | 7 | 0 | 4.28 |
| Current | Stricter quote check, Document Guard | 0.818 | 0.742 | 4 | 0 | 5.18 |

These counts were corrected in December 2026. Earlier versions of this report counted only some of the
wrong "met" verdicts (for example 1 instead of 7 for v4).

A full run of v4 after the coordinator and report-writer fixes gave the same
accuracy (0.788, strict 0.727, 7 false compliance). Its timing is not counted, because a chat test was
using the same Ollama server during that run.

Other results: document type 5 of 5 correct, framework recall 1.0, and every "met" or "partial" verdict
quoted text that really exists in the document (grounded = 1.0).

The biggest gains came from the pipeline, not the model. Swapping the 1.7B auditor for a 4B one made
accuracy worse and doubled the time. Better retrieval, the absence detector and the Critic took accuracy
from 0.59 to 0.79 and false compliance from 13 to 7.

What still goes wrong:

* Over-strict "partial" on clauses a lawyer would accept as met (HIPAA notice N02 and N04). This is
  the safer error direction for a compliance tool.
* The Urdu document is the hardest (0.64). The model sometimes calls a short Urdu clause "met" where the
  gold label is "partial".
* "partial" versus "missing" on topics that are mentioned only in passing.

There are 76 automated tests (`pytest -q`). They cover language detection, parsing, retrieval fusion,
quote verification, risk levels, checklist integrity and the MCP tools over a real stdio connection.

### 6.1 Comparison with one prompt, a new document, and the website study

We also ran a single-prompt baseline, a new 25-label document that was never used for tuning, a prompt
injection test and a study of 40 Pakistani websites. The tables and their limits are in
[defence.md](defence.md) and [threat_model.md](threat_model.md). On the new document Nigran scored 0.60
with 1 wrong "met". This is lower than on the 5 tuning documents and is the more honest number.

### 6.2 Reality Check

`nigran/website.py` opens a site in a clean browser, clicks nothing, and records outside companies,
cookies, form fields and the privacy policy. `agents/reality.py` then compares each recorded company with
the policy (named, described in general words, or not disclosed) and looks for promises the facts
contradict. It uses rules and no LLM. On 22 hand-labelled sentences the first version of the rules and
qwen3:1.7b both caught all 10 broken promises, but the model also accused all 12 honest sentences and the
rules accused 1. The rules were improved afterwards using these sentences and real policies, so their
present score on this set is not an independent test.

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

* The audit reads what a document says. Reality Check adds one visit to the website, but it cannot see
  inside a company's systems. It is a pre-audit, not legal advice.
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

## QA review and module priorities

The local QA branch starts from upstream commit `c36917c`. The saved
`qwen1.7b-v4` run covers 66 requirements across five documents. It records 52
acceptable verdicts, 48 primary-label matches, and 282.7 seconds total (4.28
seconds per requirement). Recounting the same rows found seven wrong `met`
verdicts. The original metric counted one because it considered only primary
`missing` labels. These historical numbers use the original Critic.

| Saved run | Accuracy | Old false-compliance count | All incorrect met verdicts | Seconds per requirement |
|---|---:|---:|---:|---:|
| qwen1.7b-v1 | 59.1% | 5 | 13 | 5.03 |
| qwen1.7b-v2 | 72.7% | 2 | 10 | 3.47 |
| gemma4b-v2 | 68.2% | 3 | 17 | 7.77 |
| qwen1.7b-v3 | 75.8% | 1 | 5 | 4.78 |
| qwen1.7b-v4 | 78.8% | 1 | 7 | 4.28 |

The v3 and v4 runs used the same agent model with different pipeline settings.
V3 had two fewer incorrect met verdicts. V4 had better overall accuracy and
speed on those saved runs. Include v3 as a comparator in a fresh safety-first
evaluation before choosing between their settings.

| Area | Example and observed cause | Fix or follow-up |
|---|---|---|
| Coordinator | A generic medical privacy notice containing “patient” and “medical” can trigger HIPAA through keyword counts. The older default evaluator passes the gold document type and framework into the workflow. | The evaluator now identifies its coordinator mode and reports classifier metrics only with `--coordinator`. Add fixtures for negated mentions, generic templates, and confirmed jurisdiction. Ask the user to confirm uncertain scopes. |
| Document Analyst | DOCX paragraphs are flattened to text even when styled as headings. Table rows use pipes, and image-only PDFs have no supported extraction path. | Preserve heading styles, tables, and page coordinates in structured clauses. Add equivalent PDF/DOCX fixtures and opt-in OCR. |
| Regulatory Researcher | Only three ranked clauses reach the auditor on the first pass. A relevant exception ranked fourth is omitted. A failed law lookup can produce blank citation text. | Label evidence spans, measure recall at each cutoff, try adjacent-clause expansion, and mark missing source text explicitly. The saved outcomes alone cannot attribute individual failures to retrieval. |
| Compliance Auditor | Fintech GDPR-N09 returned `met` against gold `partial`. The Urdu notice had four incorrect `met` verdicts across 11 labels. | Require explicit evidence for each must-have element. The revised evaluator counts all incorrect `met` verdicts and keeps missing predictions in its denominator. |
| Critic | The original code accepted “72 months” from a clause saying “24 months.” Unordered token overlap also accepted removal of “not.” | Applied contiguous normalized matching. Evidence still needs a separate test for whether an authentic quote proves the requirement. |
| Risk Analyst | An empty checklist returns 100, and a critical `partial` gets half credit without contributing to the critical-missing escalation. | Show an unscored state for missing checklists. Calibrate critical partials on reviewer-ranked fixtures and show each score contribution. |
| Report Writer and chat | Script checks can accept a fluent but factually wrong Urdu sentence. Chat requests citations through the prompt, so test citation numbers and translated facts independently. | Validate IDs, numbers, and named frameworks against structured input. Add native-reader evaluation for Urdu and Roman Urdu. |
| Speed | The fintech sample took 79.5 seconds, the longest saved document run. The Urdu sample took 65.8 seconds for 11 labels. Saved results lack per-stage timings, so they cannot establish the slowest agent. | New runs persist and display per-stage timings. Compare auditor, retrieval, and reflection costs with repeated warm CPU runs. |
| UI | The old saved-run table displayed the narrow false-compliance metric without a way to inspect errors. Interactive latency was not measured locally. | Applied a saved-run dashboard with metric definitions, error drill-down and stage timings when available. Verify in Streamlit with a live audit. |

The module ranking weighs practical value and how clearly it demonstrates the
agent, RAG and MCP design against the work required.

| Rank | Module and status | Integration | Test | Work and value |
|---|---|---|---|---|
| 1 | Evaluation dashboard upgrade, implemented locally | Reads saved evaluation outcomes from the existing How it works view | Replay v4 and confirm all seven wrong met verdicts and case drill-down. Run paired baseline and ablation jobs on the same fixtures. | Low effort, high value for finding regressions. New baseline/ablation runs remain pending. |
| 2 | Clause Rewriter, implemented locally | Auditor gaps, document RAG evidence and MCP law text feed a rewrite agent. The Critic reviews its proposed text against the same rubric. | Deterministic checks cover evidence handoff, placeholders, vague wording, missing law, malformed responses and audit immutability. Live quality and UI checks remain pending. | Medium effort, high value and clear agent handoff. |
| 3 | Applicability evidence and confirmation, implemented locally | An optional Coordinator preview surfaces the document type and verbatim framework keyword excerpts. Accepting it fills the existing override controls before the Researcher requests checklists. | Controlled-model tests cover negation, duplicate evidence, a proposal with no keyword evidence, and late Urdu evidence. Live classification and Streamlit checks remain pending. | Medium effort, high value for reviewing uncertain scope. |
| 4 | Document comparison, report-level version implemented locally | The audit view compares a previously exported report with the current one by requirement ID, including old and new document evidence. It separates scope and regulatory-evidence changes. Clause alignment and reuse of prior model calls remain future extensions. | Automated tests cover improvements, regressions, unchanged findings, changed source text, scope changes, and malformed reports. | Low effort for report-level comparison, high remediation value. |
| 5 | Offline OCR | Analyst detects scans, obtains text and coordinates from an installed OCR engine, and marks low-confidence passages. | English and Urdu scans, rotated pages, tables, and low-confidence fallback. | Medium effort, high intake value where scans are common. |
| 6 | Versioned regulatory updates | A scheduled acquisition step stages official source changes. MCP serves a pinned local corpus version during offline audits. | Changed provisions, interrupted sync, rollback, unchanged rerun, and exact snapshot replay. | High effort, high provenance value. Scheduled acquisition requires connectivity. |
| 7 | Cross-law mapping | Researcher returns related provisions via MCP. The Critic checks shared fixes against each requirement independently. | Equivalent duties and superficially similar duties with different exceptions. | Medium to high effort, high value for multi-law remediation. |
| 8 | Audit history | Persist opt-in report metadata and law/model versions locally and show progress over time. | Repeat runs, deleted history, version comparisons, and no source-text retention by default. | Medium effort, moderate value. |
| 9 | Additional regulatory coverage | Add one versioned official corpus, checklist, and jurisdiction router at a time for SBP, UAE, or Saudi rules. | Source integrity, checklist coverage, reviewed gold fixtures, and routing. | High effort, high value once core accuracy improves. |
| 10 | Offline Urdu voice input | Feed a local transcription into the existing chat router and show it for correction before answering. | Urdu, code-switching, background noise, script handling, and CPU latency. | Medium to high effort, lower impact on audit quality. |

### Before and after checks

| Change | Before | Local result | End-to-end result |
|---|---|---|---|
| Critic quote verification | A changed retention period was accepted. | Regression checks pass for changed numbers, reordered words, dropped negation, normalized English, and Urdu. | Accuracy and extra reflection cost require a fresh Ollama run. |
| Evaluator and dashboard | The saved run displayed one false compliance and silently skipped absent predictions. | The saved-run test displays seven on the same 66 rows. New runs retain every labelled requirement. | Full baseline and post-change runs stopped at missing `rank_bm25`. Streamlit rendering is unverified. |
| Clause Rewriter | Findings offered a checklist remediation tip. | A separate, on-demand draft receives the retrieved law and original passages and goes through a second Critic call. Five automated tests use controlled Ollama responses. | Draft latency and natural-language quality need a live Ollama run. Ordinary audits invoke zero rewrite calls. |
| Model benchmark | Roman Urdu was tested only as a source for English translation. | The probe now also captures a Roman Urdu prose sample, citation retention, generation time, and incorrect met predictions. | Ollama warmup still blocks model measurements. |
| Regulatory rebuild | A clean default rebuild called live fetchers despite 254 bundled provisions. This could block offline setup or change the text between embedding benchmarks. | The default path uses processed snapshots when present. Tests confirm all checklist references resolve in the bundled corpus and explicit refresh still calls the fetcher. | Building the live Chroma index still requires the project's dependencies and local embeddings. |
| Scope preview | Users could override the Coordinator but could not inspect its proposal before running an audit. | The optional preview exposes exact keyword excerpts and can populate the editable override controls. It uses the existing Coordinator decision rules and requires one separate local model call when requested. | Accuracy and latency of live scope previews require Ollama. |
| Document comparison | Reviewing two document revisions required reading both audit exports manually. | The comparison identifies improved and regressed verdicts from paired audit results and separates changes in scope or regulatory evidence. It does not run inference. | Unit tests pass. Live Streamlit rendering remains unverified. |
| Windows setup | A failed dependency install, model download, or index build could reach the success message. | Setup validates the Python version and stops with a failure exit code at the failing command. | The success path needs Python 3.11+, a package source, and Ollama. |

The available Python 3.10 environment lacks the project dependencies and
`pytest`. The Ollama benchmark stopped at its first model warmup because the
local endpoint could not be reached. For a valid comparison, run the full
suite and default/automatic evaluations on both revisions with the same
CPU settings, then compare stage times and changed verdicts. Keep the
original runtime behavior if the Critic change regresses pipeline accuracy
or speed on that comparison.

### Verified Windows offline run

The full pytest run passed 43 tests and 9 subtests with no skips, including six MCP integration tests. The local index built all 960 chunks. The five-document evaluation used qwen3:1.7b and embeddinggemma, with gold document-type and framework overrides. All 66 labelled requirements received verdicts. This run does not measure automatic Coordinator performance.

| Metric | Historical v4 | Verified QA branch |
|---|---:|---:|
| Urdu notice acceptable verdicts | 7/11 (63.6%) | 8/11 (72.7%) |
| Overall acceptable verdicts | 52/66 (78.8%) | 53/66 (80.3%) |
| Strict primary-label accuracy | 72.7% | 69.7% |
| False compliance using all acceptable labels | 7 | 5 |
| False compliance restricted to a primary missing label | 1 | 1 |
| Total runtime | 282.7 s | 996.0 s |
| Seconds per requirement | 4.28 s | 15.09 s |

The five incorrect met verdicts were GDPR-N09, GDPR-N10, and PDPB-04 in the fintech notice, PDPB-10 in the clinic intake form, and PDPB-04 in the Urdu notice. The historical count of seven was recalculated from the saved verdict rows using the current definition. The historical runtime did not come from a paired run on this PC, so the table does not establish the performance impact of the revision. Live UI checks and candidate-model comparisons remain pending.

Saved results are in [qa-live-verified.md](../eval/results/qa-live-verified.md).
