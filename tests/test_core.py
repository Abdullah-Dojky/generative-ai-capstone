"""Deterministic unit tests (no LLM needed). Run: pytest -q"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from nigran.agents.critic import verify_quote  # noqa: E402
from nigran.agents.risk import risk_level  # noqa: E402
from nigran.documents import load_document, segment  # noqa: E402
from nigran.language import detect_language  # noqa: E402
from nigran.regulations.checklists import DOC_TYPES, REQUIREMENTS, SEVERITY_WEIGHT  # noqa: E402
from nigran.retrieval import rrf, split_text, tokenize  # noqa: E402


@pytest.mark.parametrize("text,lang", [
    ("Is my privacy policy compliant with GDPR?", "en"),
    ("کیا میری پرائیویسی پالیسی قانون کے مطابق ہے؟", "ur"),
    ("kya meri privacy policy GDPR ke mutabiq hai?", "roman"),
    ("Mujhe batao data breach ki report kitne ghanton mein deni hoti hai", "roman"),
    ("The processor shall notify the controller without undue delay.", "en"),
    ("HIPAA authorization form mein kya hona chahiye?", "roman"),
])
def test_language_detection(text, lang):
    assert detect_language(text) == lang


def test_checklist_integrity():
    ids = [r["id"] for r in REQUIREMENTS]
    assert len(ids) == len(set(ids)), "duplicate requirement ids"
    for r in REQUIREMENTS:
        assert r["framework"] in {"GDPR", "HIPAA", "PDPB"}
        assert r["severity"] in SEVERITY_WEIGHT
        assert set(r["doc_types"]) <= set(DOC_TYPES)
        for field in ("title", "fix"):
            assert {"en", "ur", "roman"} <= set(r[field]), f"{r['id']} {field} not trilingual"
        assert any("؀" <= c <= "ۿ" for c in r["title"]["ur"]), f"{r['id']} Urdu title not in Urdu script"
        assert r["keywords"] and r["must"] and r["met_if"] and r["partial_if"]


def test_every_doc_type_has_requirements_per_framework():
    for dt in DOC_TYPES:
        for fw in ("GDPR", "HIPAA", "PDPB"):
            assert any(fw == r["framework"] and dt in r["doc_types"] for r in REQUIREMENTS), (fw, dt)


def test_split_text_respects_size():
    text = ("This is a sentence about data retention. " * 80).strip()
    chunks = split_text(text, 300)
    assert len(chunks) > 3 and all(len(c) <= 420 for c in chunks)


def test_tokenize_urdu_and_english():
    toks = tokenize("Retention of personal data کی مدت")
    assert "retention" in toks and "مدت" in toks and "of" not in toks


def test_rrf_prefers_consensus():
    scores = rrf([[1, 2, 3], [2, 1, 3], [2, 3, 1]])
    assert max(scores, key=scores.get) == 2


def test_segment_sample_policy():
    p = ROOT / "data" / "samples" / "fintech_privacy_policy.md"
    clauses = segment(load_document(p.read_bytes(), p.name))
    headings = {c.heading for c in clauses}
    assert {"Who We Are", "Security", "Children"} <= headings


def test_load_document_rejects_empty():
    with pytest.raises(ValueError):
        load_document(b"   ", "empty.txt")


def test_verify_quote():
    clauses = [{"id": "C1", "text": "We keep your account data for 24 months after closure, then delete it."}]
    assert verify_quote("keep your account data for 24 months after closure", clauses) == (True, "C1")
    assert verify_quote("We encrypt everything with AES-256 and rotate keys daily", clauses)[0] is False
    assert verify_quote("", clauses)[0] is False


def test_risk_levels():
    assert risk_level(95, 0) == "low"
    assert risk_level(75, 0) == "moderate"
    assert risk_level(90, 1) == "high"
    assert risk_level(30, 0) == "critical"
    assert risk_level(80, 2) == "critical"
