"""Check benchmark scoring and writer probes without an Ollama server."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import benchmark_models


class TestModelBenchmark(unittest.TestCase):
    def test_audit_risk_and_roman_urdu_output_are_recorded(self):
        cases = [("requirement", "passage", "partial"), ("requirement", "passage", "met")]
        roman = "Aap apna data mitane ki darkhwast kar sakte hain [1]."
        with patch.object(benchmark_models, "AUDIT_CASES", cases), patch(
            "nigran.llm.chat", side_effect=["ok", "اردو", "Is the form compliant?", roman]
        ), patch("nigran.llm.chat_json", side_effect=[{"status": "met"}, {"status": "met"}]):
            result = benchmark_models.bench_llm("local-test-model")

        self.assertEqual(result["audit_accuracy"], "1/2")
        self.assertEqual(result["audit_false_compliance"], 1)
        self.assertEqual(result["roman_writing_sample"], roman)
        self.assertTrue(result["roman_writing_has_citation"])
        self.assertEqual(result["roman_translation"], "Is the form compliant?")
