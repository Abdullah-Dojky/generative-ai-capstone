"""Integration tests for the regulatory MCP server (needs Ollama for embeddings and a built knowledge base)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from nigran import llm  # noqa: E402

pytestmark = pytest.mark.skipif(not llm.health()["embed"], reason="Ollama / embedding model not available")


@pytest.fixture(scope="module")
def client():
    from nigran.mcp_client import MCPRegulatoryClient
    c = MCPRegulatoryClient()
    yield c
    c.close()


def test_tools_listed(client):
    names = {t.name for t in client.tools}
    assert {"search_regulations", "get_provision", "get_checklist", "check_for_updates", "audit_document"} <= names


def test_get_provision(client):
    p = client.call("get_provision", framework="GDPR", ref="Art. 33")
    assert "72 hours" in p["text"]


@pytest.mark.parametrize("query,expected", [
    ("How fast must a personal data breach be notified?", {"Art. 33", "Sec. 13"}),
    ("ڈیٹا لیک ہونے کی اطلاع کتنے گھنٹوں میں دینی ہوتی ہے؟", {"Art. 33", "Sec. 13", "Art. 34"}),
    ("right to revoke an authorization for disclosure of health information", {"§ 164.508"}),
])
def test_search_regulations(client, query, expected):
    res = client.call("search_regulations", query=query, top_k=3)
    assert {r["ref"] for r in res["results"]} & expected


def test_checklist_filter(client):
    res = client.call("get_checklist", framework="HIPAA", doc_type="contract")
    assert res["count"] >= 5 and all(r["framework"] == "HIPAA" for r in res["requirements"])
