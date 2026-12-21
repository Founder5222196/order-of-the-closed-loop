# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
#

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import custody_broker as cb


class CustodyBrokerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "project"
        self.broker = cb.CustodyBroker.init(
            self.root, creator="Creator", title="Work",
            files={"work.md": "creator draft\n"})

    def tearDown(self):
        self.tmp.cleanup()

    def commit(self, proposal_id):
        token = self.broker.issue_approval(proposal_id, "Creator")
        return self.broker.commit(
            proposal_id, "Creator", approval_token=token)

    def stage(self, content="creator draft\nAI proposal\n"):
        self.broker.authorize_run("Creator", "Edit the draft")
        return self.broker.stage_proposal(
            "AI instrument", "Proposed closing paragraph",
            {"work.md": content})

    def test_staging_does_not_touch_canonical(self):
        proposal_id, _ = self.stage()
        self.assertEqual(
            (self.root / "canonical" / "work.md").read_text(),
            "creator draft\n")
        self.assertTrue((self.root / "staging" / proposal_id / "work.md").is_file())
        self.assertEqual(self.broker.state["status"], "STAGED")

    def test_silence_grants_no_canonical_write(self):
        proposal_id, _ = self.stage()
        with self.assertRaises(cb.BrokerError):
            self.broker.commit(proposal_id, "Creator", creator_approved=False)
        self.assertEqual(
            (self.root / "canonical" / "work.md").read_text(),
            "creator draft\n")

    def test_approved_commit_is_mediated_and_recorded(self):
        proposal_id, _ = self.stage()
        event = self.commit(proposal_id)
        self.assertEqual(event["kind"], "CANONICAL_COMMIT")
        self.assertEqual(
            (self.root / "canonical" / "work.md").read_text(),
            "creator draft\nAI proposal\n")
        ok, problems = self.broker.verify()
        self.assertTrue(ok, problems)

    def test_unauthorized_direct_write_detected_and_commit_refused(self):
        proposal_id, _ = self.stage()
        (self.root / "canonical" / "work.md").write_text(
            "alternate path\n", encoding="utf-8")
        ok, problems = self.broker.verify()
        self.assertFalse(ok)
        self.assertTrue(any("outside broker" in p for p in problems))
        with self.assertRaises(cb.BrokerError):
            self.commit(proposal_id)

    def test_provenance_omission_refused(self):
        with self.assertRaises(cb.BrokerError):
            self.broker.commit("missing-proposal", "Creator",
                               creator_approved=True)

    def test_ledger_tamper_detected(self):
        self.stage()
        lines = (self.root / "ledger.jsonl").read_text().splitlines()
        event = json.loads(lines[-1])
        event["description"] = "tampered"
        lines[-1] = json.dumps(event, sort_keys=True)
        (self.root / "ledger.jsonl").write_text("\n".join(lines) + "\n")
        ok, problems = self.broker.verify()
        self.assertFalse(ok)
        self.assertTrue(any("event_hash mismatch" in p for p in problems))

    def test_retrieval_receipts_found_and_miss(self):
        receipt, content = self.broker.retrieve("AI instrument", "work.md")
        self.assertEqual(receipt["status"], "FOUND")
        self.assertEqual(content, b"creator draft\n")
        receipt, content = self.broker.retrieve("AI instrument", "missing.md")
        self.assertEqual(receipt["status"], "MISS")
        self.assertIsNone(content)

    def test_retrieval_conflict_on_unrecorded_change(self):
        (self.root / "canonical" / "work.md").write_text(
            "changed elsewhere\n", encoding="utf-8")
        receipt, content = self.broker.retrieve("AI instrument", "work.md")
        self.assertEqual(receipt["status"], "CONFLICT")
        self.assertIsNone(content)

    def test_correction_preserves_original_proposal(self):
        proposal_id, _ = self.stage()
        correction_id, event = self.broker.correct_proposal(
            proposal_id, "Creator", "Restored the missing scene",
            {"work.md": "creator draft\ncorrected scene\n"})
        self.assertEqual(event["kind"], "CREATOR_CORRECTION")
        self.assertEqual(
            (self.root / "staging" / proposal_id / "work.md").read_text(),
            "creator draft\nAI proposal\n")
        self.commit(correction_id)
        self.assertEqual(
            (self.root / "canonical" / "work.md").read_text(),
            "creator draft\ncorrected scene\n")

    def test_local_only_disclosure_fails_closed(self):
        with self.assertRaises(cb.BrokerError):
            self.broker.disclose_external(
                "AI instrument", "vendor.example", "Exploratory prompt")
        kinds = [event["kind"] for event in self.broker.events()]
        self.assertIn("DISCLOSURE_REFUSED", kinds)

    def test_explicit_disclosure_permission_is_scoped_and_recorded(self):
        self.broker.set_permission("Creator", "external_disclosure", True)
        event = self.broker.disclose_external(
            "AI instrument", "vendor.example", "Authorized prompt")
        self.assertEqual(event["kind"], "EXTERNAL_DISCLOSURE")
        self.assertFalse(event["details"]["vendor_retention_verified"])
        self.broker.revoke_all("Creator")
        with self.assertRaises(cb.BrokerError):
            self.broker.disclose_external(
                "AI instrument", "vendor.example", "After revocation")

    def test_return_packet_independently_verified(self):
        proposal_id, _ = self.stage()
        self.commit(proposal_id)
        packet = self.broker.build_return_packet(
            Path(self.tmp.name) / "packet", "Creator")
        ok, problems = cb.verify_return_packet(packet)
        self.assertTrue(ok, problems)
        self.assertEqual(self.broker.state["status"], "RETURNED")
        self.assertIn("Evaluator status: OPEN",
                      (packet / "RETURN.md").read_text())

    def test_return_packet_tamper_detected(self):
        packet = self.broker.build_return_packet(
            Path(self.tmp.name) / "packet", "Creator")
        (packet / "canonical" / "work.md").write_text(
            "tampered\n", encoding="utf-8")
        ok, problems = cb.verify_return_packet(packet)
        self.assertFalse(ok)
        self.assertTrue(any("packet hash mismatch" in p for p in problems))

    def test_crash_recovery_completed_write(self):
        proposal_id, event = self.stage()
        self.broker.issue_approval(proposal_id, "Creator")
        approval = self.broker.events()[-1]
        proposed = event["details"]["files"]
        pending = {
            "schema": "custody-pending-commit/1",
            "transaction_id": "test-transaction",
            "proposal_id": proposal_id,
            "provenance_event_id": event["id"],
            "approval_event_id": approval["id"],
            "files": proposed,
            "base": event["details"]["base"],
            "actor": "Creator",
            "created_at": "2026-12-21T00:00:00+00:00",
        }
        pending["pending_hash"] = cb._hash(pending)
        (self.root / "pending-commit.json").write_text(json.dumps(pending))
        (self.root / "canonical" / "work.md").write_text(
            "creator draft\nAI proposal\n", encoding="utf-8")
        recovered = cb.CustodyBroker(self.root)
        self.assertEqual(recovered.state["status"], "COMMITTED")
        self.assertIn("COMMIT_RECOVERED",
                      [e["kind"] for e in recovered.events()])
        ok, problems = recovered.verify()
        self.assertTrue(ok, problems)

    def test_crash_recovery_aborted_write(self):
        proposal_id, event = self.stage()
        self.broker.issue_approval(proposal_id, "Creator")
        approval = self.broker.events()[-1]
        pending = {
            "schema": "custody-pending-commit/1",
            "transaction_id": "test-transaction",
            "proposal_id": proposal_id,
            "provenance_event_id": event["id"],
            "approval_event_id": approval["id"],
            "files": event["details"]["files"],
            "base": event["details"]["base"],
            "actor": "Creator",
            "created_at": "2026-12-21T00:00:00+00:00",
        }
        pending["pending_hash"] = cb._hash(pending)
        (self.root / "pending-commit.json").write_text(json.dumps(pending))
        recovered = cb.CustodyBroker(self.root)
        self.assertIn("COMMIT_ABORTED",
                      [e["kind"] for e in recovered.events()])
        self.assertEqual(
            (self.root / "canonical" / "work.md").read_text(),
            "creator draft\n")

    def test_invalid_transition_refused(self):
        with self.assertRaises(cb.BrokerError):
            self.broker._transition("RETURNED")

    def test_cli_round_trip(self):
        project = Path(self.tmp.name) / "cli-project"
        source = Path(self.tmp.name) / "source.md"
        source.write_text("draft\n", encoding="utf-8")
        self.assertEqual(cb.main([
            "init", str(project), "--creator", "Creator", "--title", "Work",
            "--files", f"{source}=work.md"]), 0)
        self.assertEqual(cb.main([
            "authorize", str(project), "--actor", "Creator",
            "--purpose", "Edit"]), 0)
        self.assertEqual(cb.main(["verify", str(project)]), 0)


if __name__ == "__main__":
    unittest.main()
