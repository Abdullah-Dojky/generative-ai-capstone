# The `nigran-regulatory` MCP server

Nigran's agents never read the law files directly. They are **MCP clients**: the Regulatory Researcher
and the Q&A agent call tools on the `nigran-regulatory` server over the Model Context Protocol (stdio
transport). The same server can be plugged into any MCP host (Claude Desktop, Claude Code, Cursor...).

## Tools

| Tool | Purpose |
|---|---|
| `list_frameworks()` | Frameworks in the knowledge base, with source, size and last sync date |
| `search_regulations(query, framework?, ref?, top_k?)` | Hybrid search (multilingual embeddings + BM25, RRF). Works with English and Urdu queries |
| `get_provision(framework, ref)` | Full text of one provision, e.g. `GDPR` / `Art. 17`, `HIPAA` / `§ 164.508`, `PDPB` / `Sec. 13` |
| `get_checklist(framework?, doc_type?)` | The strict audit checklist (requirement, rubric, severity, citation, trilingual fix) |
| `check_for_updates(framework?)` | Asks the live official source (eCFR versioner API for HIPAA) whether the law changed since the last sync |
| `sync_regulations(framework?)` | Re-downloads from the live source and re-indexes only what changed |
| `audit_document(file_path, frameworks?, language?)` | Runs the complete 7-agent audit and returns the Markdown report |
| `scan_website(url)` | Opens a public website in a clean browser and returns trackers, cookies, form fields and the privacy policy text |

Resource template: `regulation://{framework}/{ref}`.

## Live sources

| Framework | Source | Notes |
|---|---|---|
| GDPR | gdpr-info.eu (official text of Regulation (EU) 2016/679), one page per article | EUR-Lex blocks automated clients with a bot challenge |
| HIPAA | `https://www.ecfr.gov/api/versioner/v1/` (45 CFR Parts 160 and 164, Part 160 Subparts A to E, Part 164 Subparts A, C, D, E) | The versions endpoint gives the latest amendment date, used by `check_for_updates` |
| PDPB | MoITT "Final Draft Personal Data Protection Bill, May 2023" (archived PDF) | A draft bill, not yet enacted law |

## Run it on its own

```powershell
.venv\Scripts\python -m nigran.mcp_server
```

## Use it from Claude Desktop

Add this to `%APPDATA%\Claude\claude_desktop_config.json` (adjust the path):

```json
{
  "mcpServers": {
    "nigran-regulatory": {
      "command": "C:\\Users\\<you>\\Desktop\\Generative Ai\\GenAi Capstone Project\\.venv\\Scripts\\python.exe",
      "args": ["-m", "nigran.mcp_server"],
      "cwd": "C:\\Users\\<you>\\Desktop\\Generative Ai\\GenAi Capstone Project",
      "env": {"PYTHONIOENCODING": "utf-8"}
    }
  }
}
```

Ollama must be running, because the server embeds search queries with `embeddinggemma`.
