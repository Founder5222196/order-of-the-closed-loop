"""Tests for the prediction-lock instrument (declared replacement, 2026-12-16).

Demonstrates: an original prediction cannot be silently overwritten or
altered, and a correction requires an observable change, appended and
chained, never back-written. Independent validation pending.
"""
import json
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from prediction_lock import append_correction, lock_prediction, verify_lock


class PredictionLockTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "lock.json"
        lock_prediction(self.path, "claim", "falsified if X", "2027-01-01")

    def tearDown(self):
        self.dir.cleanup()

    def test_lock_verifies(self):
        self.assertTrue(verify_lock(self.path))

    def test_overwrite_refused(self):
        with self.assertRaises(FileExistsError):
            lock_prediction(self.path, "other", "other", "2027-01-01")

    def test_silent_alteration_detected(self):
        record = json.loads(self.path.read_text())
        record["claim"] = "edited after the fact"
        self.path.write_text(json.dumps(record, indent=2, sort_keys=True))
        self.assertFalse(verify_lock(self.path))

    def test_correction_requires_observable_change(self):
        with self.assertRaises(ValueError):
            append_correction(self.path, "  ")

    def test_correction_appends_and_chains(self):
        append_correction(self.path, "behavior changed: Y observed")
        self.assertTrue(verify_lock(self.path))
        record = json.loads(self.path.read_text())
        self.assertEqual(record["claim"], "claim")  # original untouched
        self.assertEqual(len(record["corrections"]), 1)

    def test_correction_tampering_detected(self):
        append_correction(self.path, "behavior changed: Y observed")
        record = json.loads(self.path.read_text())
        record["corrections"][0]["observable_change"] = "rewritten"
        self.path.write_text(json.dumps(record, indent=2, sort_keys=True))
        self.assertFalse(verify_lock(self.path))


if __name__ == "__main__":
    unittest.main()
