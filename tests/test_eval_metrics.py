"""Regression checks for evaluation metrics on saved verdicts."""
import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nigran.evaluation import counts_as_false_compliance, dashboard_row
from eval import run_eval


class TestFalseCompliance(unittest.TestCase):
    def test_partial_requirement_marked_met_counts(self):
        self.assertTrue(counts_as_false_compliance({"pred": "met", "acceptable": ["partial"]}))

    def test_alternate_acceptable_label_is_respected(self):
        self.assertFalse(counts_as_false_compliance({"pred": "met", "acceptable": ["partial", "met"]}))

    def test_saved_run_recounts_all_incorrect_met_verdicts(self):
        source = ROOT / "eval" / "results" / "qwen1.7b-v4.json"
        saved = json.loads(source.read_text(encoding="utf-8"))
        self.assertEqual(saved["summary"]["false_compliance"], 1)
        displayed = dashboard_row("qwen1.7b-v4", saved)
        self.assertEqual(displayed["false_compliance"], 7)
        self.assertEqual(displayed["requirements"], 66)
        self.assertIsNone(displayed["not_evaluated"])

    def test_runner_keeps_labels_for_requirements_skipped_by_the_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "eval").mkdir()
            samples = root / "data" / "samples"
            samples.mkdir(parents=True)
            (samples / "sample.txt").write_text("Privacy notice", encoding="utf-8")
            gold = {"file": "sample.txt", "doc_type": "privacy_notice", "frameworks": ["GDPR"],
                    "coordinator_must_include": ["GDPR"], "labels": {"GDPR-A": ["partial"]}}
            (root / "eval" / "gold.json").write_text(json.dumps({"documents": [gold]}), encoding="utf-8")
            state = {"findings": {}, "evidence": {}, "doc_type": "privacy_notice", "frameworks": ["GDPR"],
                     "scores": {"overall": 0}, "timings": {"coordinator": 0.5}}
            tools = Mock()
            fake_modules = {
                "nigran.documents": types.SimpleNamespace(load_document=lambda data, name: data.decode()),
                "nigran.graph": types.SimpleNamespace(run_audit=Mock(return_value=state)),
                "nigran.mcp_client": types.SimpleNamespace(connect=Mock(return_value=tools)),
            }
            with patch.dict(sys.modules, fake_modules), patch.object(run_eval, "ROOT", root), \
                    patch.object(sys, "argv", ["run_eval.py", "--tag", "coverage"]), \
                    patch("nigran.llm.chat"), contextlib.redirect_stdout(io.StringIO()):
                run_eval.main()
            result = json.loads((root / "eval" / "results" / "coverage.json").read_text(encoding="utf-8"))
            self.assertEqual(result["rows"][0]["pred"], "not_evaluated")
            self.assertEqual(result["summary"]["requirements"], 1)
            self.assertEqual(result["summary"]["not_evaluated"], 1)
            self.assertEqual(result["summary"]["accuracy"], 0)
            self.assertIsNone(result["summary"]["doc_type_accuracy"])
            self.assertEqual(result["documents"][0]["timings"], {"coordinator": 0.5})
