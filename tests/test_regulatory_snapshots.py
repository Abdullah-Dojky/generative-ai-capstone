"""Check that offline re-indexing can reuse the bundled regulatory corpus."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nigran import config
from nigran.regulations import checklists, fetchers


class TestRegulatorySnapshots(unittest.TestCase):
    def test_default_load_covers_every_checklist_reference_without_fetching(self):
        with tempfile.TemporaryDirectory() as tmp:
            processed = Path(tmp)
            for framework in fetchers.FETCHERS:
                shutil.copyfile(config.REG_PROCESSED / f"{framework.lower()}.json",
                                processed / f"{framework.lower()}.json")
            forbidden = Mock(side_effect=AssertionError("unexpected source request"))
            with patch.object(config, "REG_PROCESSED", processed), patch.dict(
                fetchers.FETCHERS, dict.fromkeys(fetchers.FETCHERS, forbidden)
            ):
                snapshots = fetchers.fetch_all()

        forbidden.assert_not_called()
        refs = {fw: {row["ref"] for row in rows if row["text"].strip()} for fw, rows in snapshots.items()}
        for requirement in checklists.REQUIREMENTS:
            self.assertIn(requirement["ref"], refs[requirement["framework"]], requirement["id"])

    def test_explicit_refresh_fetches_and_persists_new_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            processed = Path(tmp)
            file = processed / "gdpr.json"
            file.write_text(json.dumps([{"text": "old"}]), encoding="utf-8")
            updated = [{"text": "updated"}]
            fetch = Mock(return_value=updated)
            with patch.object(config, "REG_PROCESSED", processed), patch.dict(fetchers.FETCHERS, GDPR=fetch):
                self.assertEqual(fetchers.fetch_all(refresh=True, frameworks=["GDPR"]), {"GDPR": updated})
            fetch.assert_called_once_with(refresh=True)
            self.assertEqual(json.loads(file.read_text(encoding="utf-8")), updated)

    def test_missing_snapshot_uses_existing_fetcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            processed = Path(tmp)
            provisions = [{"text": "from source"}]
            fetch = Mock(return_value=provisions)
            with patch.object(config, "REG_PROCESSED", processed), patch.dict(fetchers.FETCHERS, GDPR=fetch):
                self.assertEqual(fetchers.fetch_all(frameworks=["GDPR"]), {"GDPR": provisions})
            fetch.assert_called_once_with(refresh=False)
