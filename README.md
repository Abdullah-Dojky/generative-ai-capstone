# 🛡️ Nigran AI: Autonomous Regulatory Compliance & Audit Agent

> *Nigran (نگران) means "the one who oversees" in Urdu.*

Small businesses, clinics and fintech startups pay auditors to check whether their contracts, intake forms
and privacy policies follow the law. **Nigran** does a strict first-pass audit on a normal laptop, fully
offline:

1. Upload a document (PDF, DOCX, TXT, Markdown or HTML, in English or Urdu).
2. A team of **7 cooperating AI agents** breaks it into clauses, finds out which laws apply, retrieves the
   exact legal text through an **MCP server**, judges every requirement, cross-examines its own verdicts
   and scores the risk.
3. You get a **compliance report** in **English, Urdu (اردو) or Roman Urdu**: a score, risk level, the
   evidence quoted from your document, the text of the law, and a concrete fix for every gap.
4. Ask follow-up questions in any of the three languages. The chat answers from the law and your
   document, with citations.

All models run locally in **Ollama** (`qwen3:1.7b`, `gemma3:4b`, `embeddinggemma`). No cloud API, no
API key, and no data leaves the machine.

**Two checks, not one.** Most tools only read the policy. Nigran also opens the website and compares what it
does with what the policy says (**Reality Check** tab). In our test of 34 Pakistani websites, 28 contacted
tracking companies before any click, and the policies named the company in 21 of 75 cases. See
[docs/defence.md](docs/defence.md) for the research, the results and their limits.

| | Covered |
|---|---|
| 🇪🇺 **GDPR** | Regulation (EU) 2016/679, all 99 articles |
| 🇺🇸 **HIPAA** | 45 CFR Parts 160 and 164 (Privacy, Security and Breach Notification Rules), 101 sections, **live from the eCFR API**. Not included: Part 162 (electronic billing formats) and the summary table in Appendix A of the Security Rule |
| 🇵🇰 **PDPB** | Pakistan Personal Data Protection Bill 2023 (MoITT final draft), all 59 sections |
| Documents | privacy policies / notices, intake & consent forms, contracts (DPA, BAA, vendor agreements) |
| Checklist | 51 strict requirements, each tied to a provision, a grading rubric and a fix in 3 languages |

---

## Quick start (Windows)

Requirements: Python 3.11+ and [Ollama](https://ollama.com/download).

```powershell
setup.bat      # one time: venv, packages, models (~4.5 GB), local knowledge base
run.bat        # starts the fast Ollama server + the web app at http://localhost:8501
```

Manual / other OS:

```bash
python -m venv .venv && .venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
ollama pull qwen3:1.7b && ollama pull gemma3:4b && ollama pull embeddinggemma
python scripts/build_kb.py       # build ChromaDB from the bundled law snapshots
python run.py                    # or: streamlit run app.py
```

Command line and MCP:

```powershell
python scripts/audit_cli.py data/samples/clinic_intake_form.md --lang ur --out report.md
python -m nigran.mcp_server      # the regulatory MCP server on its own (see docs/mcp.md)
```

---

## Architecture

```
                       ┌──────────────────────── LangGraph state machine ────────────────────────┐
 Document ──► 1 Coordinator ──► 2 Document Analyst ──► 3 Regulatory Researcher ──► 4 Compliance Auditor
 (EN / UR)    language, type,     clauses, hybrid        RAG over 2 sources:          verdict per requirement
              which laws apply    multilingual index     law (via MCP) + document     (parallel, JSON schema)
                                                                 │                          │      ▲
                                                                 │                          ▼      │ re-check
                                                        ┌────────▼────────┐          5 Critic ─────┘ (max 1 round)
                                                        │  MCP server     │          verifies quotes, challenges
                                                        │ nigran-         │          doubtful verdicts
                                                        │ regulatory      │                 │
                                                        └────────┬────────┘                 ▼
                                                        ChromaDB + BM25 ◄── sync ── 6 Risk Analyst ──► 7 Report Writer
                                                        GDPR·HIPAA·PDPB    live      weighted score      EN / اردو / Roman
                                                                         sources

 Chat:  question ─► Language agent ─► Router ─► Retrievers (law via MCP │ document │ audit findings) ─► Answer agent
```

| # | Agent | What it does | LLM? |
|---|---|---|---|
| 1 | **Coordinator** | Detects language, classifies the document type, decides which laws apply. The LLM decision is combined with keyword evidence so a law the text clearly triggers is never dropped | qwen3:1.7b |
| 2 | **Document Analyst** | Heading-aware clause segmentation; builds a dense + BM25 index; profiles sensitive data (health, CNIC, financial, biometric, children) | embeddings |
| 3 | **Regulatory Researcher** | Gets the checklist and the exact provision text **through MCP tools**; retrieves the best document clauses per requirement (English + Urdu query variants, keyword-aware rerank) | embeddings |
| 4 | **Compliance Auditor** | One structured JSON verdict per requirement: passage id, exact quote, reason, `met / partial / missing`. Runs 4 in parallel. A deterministic **absence detector** settles clearly missing topics without a model call | qwen3:1.7b |
| 5 | **Critic** | Reflection and hallucination guard: checks that each quote really exists in the document, challenges doubtful verdicts and sends them back to the Auditor (bounded loop), and downgrades any unverifiable "met" | rules |
| 6 | **Risk Analyst** | Severity-weighted score (critical 10, high 6, medium 3, low 1) per law and overall, risk level, ranked priorities. Deterministic, so reproducible | no |
| 7 | **Report Writer** | Executive summary in the chosen language from verified facts only, with a script check and a template fallback | qwen3:1.7b / gemma3:4b |
| 8 | **Q&A agents** | Language -> Router -> parallel Retrievers -> cited English answer -> Translator (Urdu / Roman Urdu), streamed | qwen3:1.7b + gemma3:4b |

### Multilingual design

* **Detection:** rule-based (Arabic-script ratio; a Roman-Urdu function-word lexicon). Instant.
* **Retrieval:** `embeddinggemma` maps Urdu and English into one space, so an Urdu question or an Urdu
  document matches English law text. BM25 keyword lists include Urdu terms. Roman Urdu questions are
  translated to English first, because no small embedder handles Roman Urdu well (see the benchmark).
* **Generation:** statuses, titles and fixes are stored in all three languages in the checklist
  (no translation errors). Only free-text prose is generated. The report summary is written by `gemma3:4b`
  for Urdu and Roman Urdu and by `qwen3:1.7b` for English. Chat answers are always reasoned in English
  (the small model cites best there) and then a separate **Translator agent** (`gemma3:4b`, few-shot,
  legal glossary) rewrites them, keeping the `[n]` citations.
* **Script guard:** any Hindi, Bengali, Cyrillic or CJK characters a small model drifts into are removed,
  and a summary in the wrong script is regenerated once and then replaced by the verified template.
  The Urdu report renders right-to-left.

### Guardrails against hallucination

* The auditor sees only retrieved passages and must quote one; the Critic verifies the quote against the
  document text as a contiguous sequence after case and punctuation normalization.
* A "met" verdict that cannot be verified is downgraded to "partial", so the report never claims
  compliance on invented evidence.
* Bounded reflection (`NIGRAN_MAX_REFLECTION=1`), LangGraph recursion limit, JSON-schema constrained
  decoding, capped output tokens.
* Scores come from deterministic code, not from the LLM.
* The **Document Guard** removes lines that try to give orders to the AI and shows them in the report. See
  [docs/threat_model.md](docs/threat_model.md), which also covers monitoring and cost.

---

## Evaluation

`python eval/run_eval.py` runs the full pipeline on 5 sample documents (66 hand-labelled requirement
verdicts in `eval/gold.json`; acceptable labels are listed where a reasonable auditor could differ).

| Metric | Result |
|---|---|
| Verdict accuracy (66 requirements, 5 documents) | **0.818** |
| Strict accuracy (first gold label only) | 0.742 |
| Wrong "met" verdicts | **4 of 66** |
| Accuracy on a new document never used for tuning (25 requirements) | **0.600**, 1 wrong "met" |
| One prompt, same model, same 66 requirements | 0.530, 27 wrong "met" |
| False alarms ("missing" when present) | 0 |
| Verdicts with a verified quote (grounded) | 0.868 |
| Document type / law detection | 5/5, recall 1.0 |
| Time per requirement (CPU only) | 5.2 s |

How we got there:

| Version | Change | Accuracy | False compliance | s / req |
|---|---|---|---|---|
| v1 | baseline | 0.591 | 13 | 5.03 |
| v2 | keyword rerank + absence detector | 0.727 | 10 | 3.47 |
| v2 + gemma3:4b auditor | bigger model | 0.682 | 17 | 7.77 |
| v3 | Critic: vague wording, keyword grounding | 0.758 | 5 | 4.78 |
| v4 | Urdu keywords for every requirement | 0.788 | 7 | 4.28 |
| December 2026 (current) | stricter quote check, Document Guard | 0.818 | 4 | 5.18 |

The pipeline mattered more than model size: the 4B auditor was worse and twice as slow. Details in
[docs/report.md](docs/report.md).

Unit and integration tests: `pytest -q` (language detection, parsing, retrieval fusion, quote
verification, risk levels, checklist integrity, MCP tools).

The **How it works** tab compares saved evaluation runs and shows incorrect verdicts. New
runs include per-stage timings, coordinator mode, and labelled requirements the pipeline did
not evaluate. The [technical report](docs/report.md#qa-review-and-module-priorities) records the
local verification scope and the remaining end-to-end checks.

For a partial or missing finding with retrieved law text, open the finding and select
**Draft a revised clause**. The local Clause Rewriter uses the audit evidence and rubric,
then the Critic reviews the proposal. Confirm any bracketed facts before using the wording.
The audit score remains based on the original document. Generated drafts are included in
the JSON download for review.

Use **Review suggested scope** before running an audit to see the Coordinator's suggested
type and frameworks alongside excerpts that triggered its keyword rules. **Use suggested
scope** fills the existing controls, which you can edit before running the audit.

After auditing a revised document, open **Compare with a previous audit** and
upload the earlier Nigran JSON report. It shows requirement-level verdict and
evidence changes. Rows with changed or unavailable regulatory evidence are
flagged separately.

## Project structure

```
app.py                        Streamlit UI (audit, multilingual chat, regulation browser, architecture)
run.py / run.bat / setup.bat  launchers
nigran/
  config.py                   all settings (env / .env)
  llm.py                      Ollama client: chat, JSON-schema output, streaming, embeddings
  language.py                 EN / Urdu / Roman Urdu detection, UI strings
  documents.py                PDF / DOCX / HTML / TXT parsing, clause segmentation, document index
  retrieval.py                hybrid retrieval (dense + BM25 + RRF)
  kb.py                       regulatory knowledge base (ChromaDB)
  regtools.py                 regulatory tool functions (shared by MCP and in-process)
  mcp_server.py               MCP server "nigran-regulatory"
  mcp_client.py               synchronous MCP client used by the agents
  graph.py                    LangGraph workflow
  report.py                   Markdown / HTML / JSON reports
  website.py                  opens a site in a real browser and records trackers, cookies and forms
  agents/reality.py           Reality Check: compares the recorded facts with the policy
  agents/guard.py             Document Guard against prompt injection
  agents/                     coordinator, analyst, researcher, auditor, critic, risk, reporter, qa,
                              translator, prompts
  regulations/fetchers.py     live fetchers (gdpr-info.eu, eCFR API, MoITT PDF)
  regulations/checklists.py   51 requirements with rubric, citation, severity, trilingual fixes
data/samples/                 5 fictional test documents (one in Urdu)
data/demo_site/               fictional clinic website for the Reality Check demo (works offline)
eval/                         gold labels, evaluation runner, results
scripts/                      build_kb.py, audit_cli.py, ask.py (chat from the terminal), benchmark_models.py
docs/                         defence.md, threat_model.md, model_selection.md, mcp.md, report.md
tests/                        pytest suite
```

## Limitations

* An automated pre-audit, **not legal advice**. Reality Check sees one page visit. It cannot
  see what an organisation does inside its own systems.
* Pakistan's PDPB is still a **draft bill**. Re-sync when the enacted Act is published.
* Small CPU models make mistakes. The evaluation section shows how often, and the Critic and absence
  detector exist to catch the most harmful ones (false "compliant" verdicts).
* Scanned (image-only) PDFs need OCR first.

## Credits

CS4106 Generative AI capstone. Built with Ollama, LangGraph, the MCP Python SDK, ChromaDB, rank-bm25 and
Streamlit. Law texts: gdpr-info.eu (EU GDPR), eCFR (US HHS rules), Ministry of IT & Telecom Pakistan (PDPB draft).
