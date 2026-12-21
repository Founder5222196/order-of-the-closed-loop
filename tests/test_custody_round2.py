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
import custody_verifier as cv


class CustodyRound2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "project"
        self.broker = cb.CustodyBroker.init(
            self.root, creator="Creator", title="Work",
            files={"work.md": "base\n"})

    def tearDown(self):
        self.tmp.cleanup()

    def stage(self, files=None):
        self.broker.authorize_run("Creator", "Edit")
        return self.broker.stage_proposal(
            "AI", "Proposal", files or {"work.md": "proposed\n"})

    def pending(self, proposal_id, event):
        self.broker.issue_approval(proposal_id, "Creator")
        approval = self.broker.events()[-1]
        pending = {
            "schema": "custody-pending-commit/1",
            "transaction_id": "tx",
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
        return pending

    def test_truncated_ledger_cannot_be_reanchored_by_retrieval(self):
        self.stage()
        lines = (self.root / "ledger.jsonl").read_text().splitlines()
        (self.root / "ledger.jsonl").write_text("\n".join(lines[:-1]) + "\n")
        broker = cb.CustodyBroker(self.root)
        checkpoint = broker.state["ledger_head"]
        with self.assertRaises(cb.BrokerError):
            broker.retrieve("AI", "work.md")
        self.assertEqual(
            json.loads((self.root / "custody-state.json").read_text())["ledger_head"],
            checkpoint)
        ok, _ = broker.verify()
        self.assertFalse(ok)

    def test_recovery_refuses_unknown_canonical_content(self):
        # recreate with two files
        root = self.base / "p2"
        broker = cb.CustodyBroker.init(
            root, creator="Creator", title="Work",
            files={"a.md": "baseA", "b.md": "baseB"})
        broker.authorize_run("Creator", "Edit")
        proposal_id, event = broker.stage_proposal(
            "AI", "Proposal", {"a.md": "propA", "b.md": "propB"})
        broker.issue_approval(proposal_id, "Creator")
        approval = broker.events()[-1]
        pending = {
            "schema": "custody-pending-commit/1", "transaction_id": "tx",
            "proposal_id": proposal_id, "provenance_event_id": event["id"],
            "approval_event_id": approval["id"],
            "files": event["details"]["files"],
            "base": event["details"]["base"], "actor": "Creator",
            "created_at": "2026-12-21T00:00:00+00:00",
        }
        pending["pending_hash"] = cb._hash(pending)
        (root / "pending-commit.json").write_text(json.dumps(pending))
        (root / "canonical" / "a.md").write_text("propA")
        (root / "canonical" / "b.md").write_text("third-party")
        with self.assertRaises(cb.BrokerError):
            cb.CustodyBroker(root)
        self.assertEqual((root / "canonical" / "b.md").read_text(),
                         "third-party")

    def test_state_status_and_evaluator_tampering_rejected_after_rehash(self):
        state = json.loads((self.root / "custody-state.json").read_text())
        state["status"] = "RETURNED"
        state["evaluator_status"] = "CERTIFIED"
        state["state_hash"] = cb._state_hash(state)
        (self.root / "custody-state.json").write_text(json.dumps(state))
        ok, problems = cb.CustodyBroker(self.root).verify()
        self.assertFalse(ok)
        self.assertTrue(any("status does not match" in p for p in problems))

    def test_aborted_recovery_returns_project_to_usable_state(self):
        proposal_id, event = self.stage()
        self.pending(proposal_id, event)
        self.broker._transition("AWAITING_COMMIT")
        recovered = cb.CustodyBroker(self.root)
        self.assertEqual(recovered.state["status"], "STAGED")
        recovered.authorize_run("Creator", "Again")
        self.assertEqual(recovered.state["status"], "EXECUTING")

    def test_stale_broker_instance_reloads_newer_state(self):
        stale = cb.CustodyBroker(self.root)
        proposal_id, _ = self.stage()
        token = self.broker.issue_approval(proposal_id, "Creator")
        self.broker.commit(proposal_id, "Creator", approval_token=token)
        receipt, content = stale.retrieve("AI", "work.md")
        self.assertEqual(receipt["status"], "FOUND")
        self.assertEqual(content, b"proposed\n")
        ok, problems = stale.verify()
        self.assertTrue(ok, problems)

    def test_approval_expiry_must_be_within_policy_limit(self):
        proposal_id, _ = self.stage()
        with self.assertRaises(cb.BrokerError):
            self.broker.issue_approval(proposal_id, "Creator",
                                       expires_minutes=100000)

    def test_packet_binds_finalization_receipt(self):
        packet = self.broker.build_return_packet(self.base / "packet", "Creator")
        self.assertTrue((packet / "finalization-receipt.json").is_file())
        ok, problems = cv.verify_return_packet(packet)
        self.assertTrue(ok, problems)
        manifest = json.loads((packet / "packet-manifest.json").read_text())
        manifest["project_id"] = "wrong"
        (packet / "packet-manifest.json").write_text(json.dumps(manifest))
        ok, problems = cv.verify_return_packet(packet)
        self.assertFalse(ok)
        self.assertTrue(any("project_id mismatch" in p or
                            "manifest hash mismatch" in p for p in problems))


if __name__ == "__main__":
    unittest.main()
