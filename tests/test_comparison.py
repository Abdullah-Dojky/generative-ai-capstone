"""Check report comparison independently of inference and Streamlit."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nigran.comparison import compare_reports


def finding(rid, status, law="Provision text", quote=""):
    return {"id": rid, "status": status, "framework": "GDPR", "ref": "Art. 13", "law_text": law, "quote": quote}


class TestReportComparison(unittest.TestCase):
    def test_verdict_changes_and_exact_evidence_are_reported(self):
        before = {"findings": [finding("A", "missing"), finding("B", "met"), finding("C", "partial")]}
        after = {"findings": [finding("A", "met", quote="New clause"), finding("B", "partial"), finding("C", "partial")]}
        rows = compare_reports(before, after)
        self.assertEqual([row["change"] for row in rows], ["Improved", "Regressed", "Unchanged"])
        self.assertEqual(rows[0]["current_evidence"], "New clause")

    def test_scope_and_regulatory_evidence_changes_are_separate(self):
        before = {"findings": [finding("A", "missing", "Old text"), finding("B", "partial"), finding("C", "missing", "")]}
        after = {"findings": [finding("A", "met"), finding("C", "met", ""), finding("D", "met")]}
        self.assertEqual([row["change"] for row in compare_reports(before, after)], [
            "Regulatory evidence changed", "Removed from audit scope",
            "Regulatory evidence unavailable", "Added to audit scope",
        ])

    def test_malformed_and_duplicate_findings_raise_readable_errors(self):
        valid = {"findings": [finding("A", "met")]}
        for invalid in ([], {"findings": []}, {"findings": [finding("A", [])]},
                        {"findings": [finding("A", "met"), finding("A", "partial")]}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                compare_reports(invalid, valid)
