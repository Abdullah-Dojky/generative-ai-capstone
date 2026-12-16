"""Nigran Regulatory MCP server.

Exposes the regulatory knowledge base (GDPR, HIPAA, Pakistan PDPB) and the full
multi-agent audit as Model Context Protocol tools, so any MCP client can use them:
the Nigran agents themselves, Claude Desktop, Claude Code, Cursor, etc.

Run (stdio):   python -m nigran.mcp_server
Claude Desktop config: see docs/mcp.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.mcpserver import MCPServer  # noqa: E402

from nigran import regtools  # noqa: E402

server = MCPServer(
    "nigran-regulatory",
    instructions=(
        "Regulatory compliance knowledge base built from the official texts of the EU GDPR, the US HIPAA "
        "Privacy/Security/Breach rules (live from eCFR) and Pakistan's Personal Data Protection Bill 2023. "
        "Use search_regulations for semantic + keyword search (works for English and Urdu queries), "
        "get_provision for the full text of one article/section, get_checklist for audit requirements, "
        "check_for_updates / sync_regulations to keep the law current, and audit_document to run the "
        "complete multi-agent compliance audit on a file."
    ),
)


def _j(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1)


@server.tool()
def list_frameworks() -> str:
    """List the regulatory frameworks in the knowledge base with source, size and last sync date."""
    return _j(regtools.list_frameworks())


@server.tool()
def search_regulations(query: str, framework: str = "", ref: str = "", top_k: int = 5) -> str:
    """Hybrid (multilingual embedding + BM25) search over regulation text.

    Args:
        query: question or keywords, in English or Urdu.
        framework: optional filter - GDPR, HIPAA or PDPB.
        ref: optional provision filter, e.g. "Art. 13", "§ 164.520", "Sec. 7".
        top_k: number of passages (1-15).
    """
    return _j(regtools.search_regulations(query, framework or None, ref or None, top_k))


@server.tool()
def get_provision(framework: str, ref: str) -> str:
    """Full text of one provision, e.g. framework="GDPR", ref="Art. 17"; "HIPAA", "§ 164.508"; "PDPB", "Sec. 13"."""
    return _j(regtools.get_provision(framework, ref))


@server.tool()
def get_checklist(framework: str = "", doc_type: str = "") -> str:
    """Strict audit checklist. doc_type: privacy_notice, consent_form or contract."""
    return _j(regtools.get_checklist(framework or None, doc_type or None))


@server.tool()
def check_for_updates(framework: str = "") -> str:
    """Check the live official sources (eCFR API etc.) for amendments since the last sync."""
    return _j(regtools.check_for_updates(framework or None))


@server.tool()
def sync_regulations(framework: str = "") -> str:
    """Re-download a framework (or all) from its live source and re-index changed text."""
    return _j(regtools.sync_regulations(framework or None))


@server.tool()
def scan_website(url: str) -> str:
    """Open a public website in a clean headless browser, click nothing, and record what it really does.

    Returns the third parties contacted, known trackers, cookies set before consent, the personal data its forms
    ask for, and the text of its privacy policy. Private network addresses are refused.
    """
    return _j(regtools.scan_website(url))


@server.tool()
def audit_document(file_path: str, frameworks: str = "", language: str = "en") -> str:
    """Run the full Nigran multi-agent compliance audit on a local file (PDF, DOCX, TXT, MD, HTML).

    Args:
        file_path: absolute path of the document.
        frameworks: comma-separated subset of GDPR,HIPAA,PDPB (empty = let the coordinator decide).
        language: report language - en, ur (Urdu) or roman (Roman Urdu).
    """
    from nigran.documents import load_document
    from nigran.graph import run_audit
    from nigran.report import to_markdown

    path = Path(file_path)
    text = load_document(path.read_bytes(), path.name)
    fws = [f.strip().upper() for f in frameworks.split(",") if f.strip()] or None
    state = run_audit(text, path.name, frameworks=fws, language=language, tools=regtools.LocalRegulatoryTools())
    return to_markdown(state)


@server.resource("regulation://{framework}/{ref}", name="regulation", mime_type="application/json")
def regulation_resource(framework: str, ref: str) -> str:
    """A provision as a resource, e.g. regulation://GDPR/Art. 13"""
    return _j(regtools.get_provision(framework, ref))


if __name__ == "__main__":
    server.run()
