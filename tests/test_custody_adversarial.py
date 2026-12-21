# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
#

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import custody_broker as cb
import custody_verifier as cv


class CustodyAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "project"
        self.broker = cb.CustodyBroker.init(
            self.root, creator="Creator", title="Work",
            files={"work.md": "base\n"}, local_only=True)

    def tearDown(self):
        self.tmp.cleanup()

    def stage(self, files=None):
        self.broker.authorize_run("Creator", "Edit")
        return self.broker.stage_proposal(
            "AI", "Proposal", files or {"work.md": "proposed\n"})

    def test_commit_rejects_symlink_escape(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "target.txt").write_text("outside original")
        proposal_id, _ = self.stage({"link/target.txt": "escaped"})
        (self.root / "canonical" / "link").symlink_to(
            outside, target_is_directory=True)
        with self.assertRaises(cb.BrokerError):
            self.broker.issue_approval(proposal_id, "Creator")
        self.assertEqual((outside / "target.txt").read_text(),
                         "outside original")

    def test_commit_rejects_forged_creator_approval(self):
        proposal_id, _ = self.stage()
        with self.assertRaises(cb.BrokerError):
            self.broker.commit(proposal_id, "Creator",
                               creator_approved=True)
        with self.assertRaises(cb.BrokerError):
            self.broker.commit(proposal_id, "Creator",
                               approval_token="forged")
        self.assertEqual((self.root / "canonical" / "work.md").read_text(),
                         "base\n")

    def test_approval_token_is_one_time_and_exact(self):
        proposal_id, _ = self.stage()
        token = self.broker.issue_approval(proposal_id, "Creator")
        self.broker.commit(proposal_id, "Creator", approval_token=token)
        proposal2, _ = self.stage({"work.md": "second\n"})
        with self.assertRaises(cb.BrokerError):
            self.broker.commit(proposal2, "Creator", approval_token=token)

    def test_external_disclosure_rejects_unanchored_state_change(self):
        state = json.loads((self.root / "custody-state.json").read_text())
        state["local_only"] = False
        state["permissions"]["external_disclosure"] = True
        state["state_hash"] = cb._state_hash(state)
        (self.root / "custody-state.json").write_text(json.dumps(state))
        broker = cb.CustodyBroker(self.root)
        # Ledger is authority: unanchored grant is reconciled away on open
        # and gains no disclosure permission.
        self.assertTrue(broker.state["local_only"])
        self.assertFalse(broker.state["permissions"]["external_disclosure"])
        with self.assertRaises(cb.BrokerError):
            broker.disclose_external("AI", "vendor.example", "prompt")

    def test_recovery_rejects_empty_pending_commit(self):
        (self.root / "pending-commit.json").write_text(json.dumps({
            "proposal_id": "fake",
            "provenance_event_id": "fake",
            "files": {},
            "actor": "Creator",
        }))
        with self.assertRaises(cb.BrokerError):
            cb.CustodyBroker(self.root)

    def test_recovery_rejects_modified_pending_inventory(self):
        proposal_id, event = self.stage()
        self.broker.issue_approval(proposal_id, "Creator")
        approval = self.broker.events()[-1]
        pending = {
            "schema": "custody-pending-commit/1",
            "transaction_id": "tx",
            "proposal_id": proposal_id,
            "provenance_event_id": event["id"],
            "approval_event_id": approval["id"],
            "files": {"work.md": {"sha256": "0" * 64, "bytes": 1}},
            "base": event["details"]["base"],
            "actor": "Creator",
            "created_at": "2026-12-21T00:00:00+00:00",
        }
        pending["pending_hash"] = cb._hash(pending)
        (self.root / "pending-commit.json").write_text(json.dumps(pending))
        with self.assertRaises(cb.BrokerError):
            cb.CustodyBroker(self.root)

    def test_verifier_rejects_truncated_ledger_against_checkpoint(self):
        self.stage()
        lines = (self.root / "ledger.jsonl").read_text().splitlines()
        (self.root / "ledger.jsonl").write_text(lines[0] + "\n")
        ok, problems = self.broker.verify()
        self.assertFalse(ok)
        self.assertTrue(any("checkpoint" in p for p in problems))

    def test_packet_verifier_rejects_uncommitted_canonical_substitution(self):
        packet = self.broker.build_return_packet(self.base / "packet", "Creator")
        (packet / "canonical" / "work.md").write_text("substituted")
        state = json.loads((packet / "custody-state.json").read_text())
        state["canonical_files"]["work.md"] = {
            "sha256": hashlib.sha256(b"substituted").hexdigest(),
            "bytes": len(b"substituted"),
        }
        state["state_hash"] = cb._state_hash(state)
        (packet / "custody-state.json").write_text(
            json.dumps(state, indent=2, sort_keys=True))
        ok, problems = cv.verify_return_packet(packet)
        self.assertFalse(ok)
        self.assertTrue(any("does not match ledger" in p or
                            "packet hash mismatch" in p for p in problems))

    def test_packet_verifier_rejects_unlisted_extra_files(self):
        packet = self.broker.build_return_packet(self.base / "packet", "Creator")
        (packet / "extra.txt").write_text("extra")
        ok, problems = cv.verify_return_packet(packet)
        self.assertFalse(ok)
        self.assertTrue(any("extra packet file" in p for p in problems))

    def test_retrieval_receipt_hash_matches_returned_bytes(self):
        receipt, content = self.broker.retrieve("AI", "work.md")
        self.assertEqual(receipt["source_hash"],
                         hashlib.sha256(content).hexdigest())
        self.assertEqual(receipt["bytes"], len(content))

    def test_partial_approved_transaction_rolls_forward(self):
        proposal_id, event = self.stage({
            "work.md": "proposed\n",
            "new.md": "new file\n",
        })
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
        (self.root / "canonical" / "work.md").write_text("proposed\n")
        recovered = cb.CustodyBroker(self.root)
        self.assertEqual(recovered.state["status"], "COMMITTED")
        self.assertEqual((self.root / "canonical" / "new.md").read_text(),
                         "new file\n")
        ok, problems = recovered.verify()
        self.assertTrue(ok, problems)


if __name__ == "__main__":
    unittest.main()
