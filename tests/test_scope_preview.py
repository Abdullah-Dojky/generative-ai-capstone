"""Exercise the scope preview with the real Coordinator and controlled model output."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nigran.agents.scope import preview_scope


class TestScopePreview(unittest.TestCase):
    def test_keeps_negation_and_limits_duplicate_evidence(self):
        doc = (
            "Privacy notice\nWe are not a HIPAA covered entity.\n"
            "We are not a HIPAA covered entity.\nHIPAA may apply to some vendors.\n"
            "This sentence is a third HIPAA signal.\n"
        )
        with patch("nigran.llm.chat_json", return_value={"doc_type": "privacy_notice", "frameworks": ["HIPAA"]}):
            preview = preview_scope(doc, "notice.txt")
        self.assertEqual(preview["doc_type"], "privacy_notice")
        self.assertEqual(preview["frameworks"], ["HIPAA"])
        self.assertEqual(preview["signals"][0]["excerpts"],
                         ["We are not a HIPAA covered entity.", "HIPAA may apply to some vendors."])

    def test_flags_lack_of_document_signals_for_model_only_scope(self):
        with patch("nigran.llm.chat_json", return_value={"doc_type": "consent_form", "frameworks": ["GDPR"]}):
            preview = preview_scope("Please return this signed copy to us.", "form.txt")
        self.assertEqual(preview["signals"], [{"framework": "GDPR", "keyword_hits": 0, "excerpts": []}])

    def test_late_urdu_evidence_is_available_for_manual_review(self):
        line = "ہم کراچی میں شناختی کارڈ کی معلومات محفوظ رکھتے ہیں۔"
        text = "General document introduction. " * 110 + "\n" + line
        with patch("nigran.llm.chat_json", return_value={"doc_type": "privacy_notice", "frameworks": []}):
            preview = preview_scope(text, "notice.txt")
        self.assertEqual(preview["frameworks"], ["PDPB"])
        self.assertEqual(preview["signals"][0]["excerpts"], [line])
