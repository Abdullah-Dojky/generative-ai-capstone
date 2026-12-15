"""Check evidence verification without starting Ollama."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nigran.agents.critic import verify_quote


class TestCriticQuotes(unittest.TestCase):
    def test_altered_or_reordered_evidence_is_rejected(self):
        clauses = [
            {"id": "C1", "text": "We keep account data for 24 months after closure."},
            {"id": "C2", "text": "We do not encrypt backups before transferring them."},
        ]
        for quote in (
            "We keep account data for 72 months after closure.",
            "We do encrypt backups before transferring them.",
            "Account data we keep for 24 months after closure.",
        ):
            with self.subTest(quote=quote):
                self.assertEqual(verify_quote(quote, clauses), (False, None))

    def test_contiguous_quotes_survive_case_and_punctuation_normalization(self):
        clauses = [{"id": "C1", "text": "We retain account data, for 24 months."}]
        self.assertEqual(verify_quote("RETAIN ACCOUNT DATA for 24 months", clauses), (True, "C1"))

    def test_urdu_quote_must_match_the_document(self):
        clauses = [{"id": "C1", "text": "ہم معلومات صرف دو سال تک محفوظ رکھتے ہیں۔"}]
        self.assertEqual(verify_quote("معلومات صرف دو سال تک", clauses), (True, "C1"))
        self.assertEqual(verify_quote("معلومات صرف تین سال تک", clauses), (False, None))
