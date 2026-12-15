"""Exercise the rewrite and Critic handoff with deterministic model responses."""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nigran.agents.rewriter import rewrite_gap


class TestClauseRewriter(unittest.TestCase):
    def setUp(self):
        self.audit = {
            "doc_language": "en",
            "requirements": [{
                "id": "R1", "framework": "GDPR", "detail": "Article 13(2)(a)",
                "must": "State the retention period", "met_if": "A concrete period is provided",
            }],
            "findings": {"R1": {"status": "partial", "reason": "Period missing", "quote": "We keep records"}},
            "evidence": {"R1": {
                "law": {"text": "Disclose the retention period or the criteria used to determine it."},
                "passages": [{"id": "C1", "text": "We keep records."}],
            }},
            "scores": {"overall": 50},
        }

    def test_draft_and_critic_both_receive_retrieved_evidence(self):
        self.audit["findings"]["R1"]["quote_verified"] = True
        original = copy.deepcopy(self.audit)
        draft = "We keep account records for 24 months after closure."
        with patch("nigran.llm.chat_json", side_effect=[
            {"draft": draft}, {"rubric_covered": False, "note": "Confirm the 24-month period."},
        ]) as chat:
            output = rewrite_gap(self.audit, "R1")
        first = json.loads(chat.call_args_list[0].args[0])
        second = json.loads(chat.call_args_list[1].args[0])
        self.assertEqual(first["retrieved_clauses"][0]["id"], "C1")
        self.assertEqual(first["verified_quote"], "We keep records")
        self.assertEqual(second, {"draft": draft, "evidence": first})
        self.assertIn("retention period", first["provision"])
        self.assertTrue(output["needs_review"])
        self.assertEqual(self.audit, original)

    def test_placeholder_cannot_pass_even_if_critic_accepts_it(self):
        with patch("nigran.llm.chat_json", side_effect=[
            {"draft": "We keep records for [confirm period]."},
            {"rubric_covered": True, "note": "Accepted."},
        ]):
            self.assertTrue(rewrite_gap(self.audit, "R1")["needs_review"])

    def test_vague_wording_and_malformed_review_fail_closed(self):
        for draft, review in (
            ("We keep records as long as necessary.", {"rubric_covered": True, "note": "Accepted."}),
            ("We keep records for two years.", {}),
        ):
            with self.subTest(draft=draft), patch("nigran.llm.chat_json", side_effect=[{"draft": draft}, review]):
                self.assertTrue(rewrite_gap(self.audit, "R1")["needs_review"])

    def test_existing_compliance_or_missing_law_skips_calls(self):
        with patch("nigran.llm.chat_json") as chat:
            self.audit["findings"]["R1"]["status"] = "met"
            with self.assertRaisesRegex(ValueError, "partial or missing"):
                rewrite_gap(self.audit, "R1")
            self.audit["findings"]["R1"]["status"] = "missing"
            self.audit["evidence"]["R1"]["law"]["text"] = ""
            with self.assertRaisesRegex(ValueError, "did not retrieve"):
                rewrite_gap(self.audit, "R1")
        chat.assert_not_called()

    def test_malformed_draft_skips_critic(self):
        with patch("nigran.llm.chat_json", return_value={"draft": []}) as chat:
            with self.assertRaisesRegex(ValueError, "usable draft"):
                rewrite_gap(self.audit, "R1")
        self.assertEqual(chat.call_count, 1)
