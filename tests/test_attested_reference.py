import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import attested_reference as ar


class AttestedReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ar.RecordStore(Path(self.tmp.name) / "records.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, **kw):
        args = dict(
            identification="Amendment to relay protocol section 4",
            evidence="March incident: rerouting class 3 overloaded alternates",
            correction="Northern nodes reroute classes 1-2 only; class 3 stays",
            limits="Northern sector only; expires when capacity upgrade completes",
        )
        args.update(kw)
        return ar.create_reference(self.store, **args)

    def test_create_and_verify_chain(self):
        rec = self.make()
        self.assertEqual(rec["status"], "OPEN")
        ok, problems = self.store.verify()
        self.assertTrue(ok, problems)

    def test_missing_grounds_refused(self):
        with self.assertRaises(ar.StoreError):
            self.make(evidence="  ")

    def test_hash_only_dependency_refused(self):
        with self.assertRaises(ar.StoreError):
            self.make(evidence="a" * 64)

    def test_bad_status_refused(self):
        with self.assertRaises(ar.StoreError):
            self.make(status="CERTIFIED")

    def test_challenge_preserves_open_state(self):
        rec = self.make()
        ch = ar.register_challenge(self.store, rec["id"],
                                   "March cause is disputed", challenger="op-7")
        self.assertEqual(ch["status"], "OPEN")
        packet = ar.carry_forward(self.store, rec["id"])
        self.assertEqual(len(packet["attached"]), 1)
        self.assertEqual(packet["attached"][0]["kind"], "challenge")
        self.assertEqual(packet["status"], "OPEN")

    def test_refusal_recorded_not_closed(self):
        rec = self.make()
        rf = ar.record_refusal(self.store, rec["id"], "custodian",
                               "Declined to attest to March cause")
        self.assertEqual(rf["status"], "OPEN")
        packet = ar.carry_forward(self.store, rec["id"])
        self.assertEqual(packet["attached"][0]["kind"], "refusal")

    def test_challenge_unknown_target_refused(self):
        with self.assertRaises(ar.StoreError):
            ar.register_challenge(self.store, "nope", "claim")

    def test_tamper_detected(self):
        self.make()
        self.make(identification="Second reference")
        path = Path(self.tmp.name) / "records.jsonl"
        lines = path.read_text().splitlines()
        rec = json.loads(lines[0])
        rec["correction"] = "tampered"
        lines[0] = json.dumps(rec, sort_keys=True)
        path.write_text("\n".join(lines) + "\n")
        ok, problems = self.store.verify()
        self.assertFalse(ok)
        self.assertTrue(problems)

    def test_carry_forward_packet_self_contained(self):
        rec = self.make(author="agent-a")
        packet = ar.carry_forward(self.store, rec["id"])
        for field in ar.REQUIRED_FIELDS:
            self.assertIn(field, packet)
        self.assertIn("packet_hash", packet)

    def test_cli_round_trip(self):
        store_path = str(Path(self.tmp.name) / "cli.jsonl")
        rc = ar.main(["--store", store_path, "create",
                      "--identification", "i", "--evidence", "e",
                      "--correction", "c", "--limits", "l"])
        self.assertEqual(rc, 0)
        rc = ar.main(["--store", store_path, "verify"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
