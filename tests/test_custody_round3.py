# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
#

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import creation_custody as cc
import custody_broker as cb
import custody_verifier as cv


class CustodyRound3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "project"
        self.broker = cb.CustodyBroker.init(
            self.root, creator="Creator", title="Work",
            files={"work.md": "base\n"})

    def tearDown(self):
        self.tmp.cleanup()

    def stage(self):
        self.broker.authorize_run("Creator", "Edit")
        return self.broker.stage_proposal("AI", "Proposal",
                                          {"work.md": "proposed\n"})

    def test_staging_parent_symlink_cannot_escape_project(self):
        self.broker.authorize_run("Creator", "Edit")
        outside = self.base / "outside"
        outside.mkdir()
        shutil.rmtree(self.root / "staging")
        (self.root / "staging").symlink_to(outside)
        with self.assertRaises(cb.BrokerError):
            self.broker.stage_proposal("AI", "Proposal",
                                       {"work.md": "proposed\n"})
        self.assertEqual(list(outside.iterdir()), [])

    def test_zero_length_ledger_cannot_be_reanchored(self):
        proposal_id, _ = self.stage()
        (self.root / "ledger.jsonl").write_text("")
        broker = cb.CustodyBroker(self.root)
        checkpoint = broker.state["ledger_head"]
        with self.assertRaises(cb.BrokerError):
            broker.commit(proposal_id, "Creator", approval_token="bad")
        self.assertEqual((self.root / "ledger.jsonl").read_text(), "")
        self.assertEqual(
            json.loads((self.root / "custody-state.json").read_text())["ledger_head"],
            checkpoint)

    def test_recovery_rejects_expired_approval(self):
        proposal_id, event = self.stage()
        self.broker.issue_approval(proposal_id, "Creator")
        approval = self.broker.events()[-1]
        # Forge expiry in ledger would break hash; instead pending created
        # after approval but approval event itself is valid. Simulate by
        # rewriting approval expiry through a fresh broker is not possible,
        # so assert recovery predicate via expired timestamp in pending
        # approval lookup by monkeypatching _now in broker module.
        pending = {
            "schema": "custody-pending-commit/1", "transaction_id": "tx",
            "proposal_id": proposal_id, "provenance_event_id": event["id"],
            "approval_event_id": approval["id"],
            "files": event["details"]["files"],
            "base": event["details"]["base"], "actor": "Creator",
            "created_at": "2026-12-21T00:00:00+00:00",
        }
        pending["pending_hash"] = cb._hash(pending)
        (self.root / "pending-commit.json").write_text(json.dumps(pending))
        (self.root / "canonical" / "work.md").write_text("proposed\n")
        original = cb._now
        cb._now = lambda: "2999-01-01T00:00:00+00:00"
        try:
            with self.assertRaises(cb.BrokerError):
                cb.CustodyBroker(self.root)
        finally:
            cb._now = original

    def test_verifier_returns_invalid_for_malformed_receipt(self):
        packet = self.broker.build_return_packet(self.base / "packet", "Creator")
        (packet / "finalization-receipt.json").write_text("[]")
        ok, problems = cv.verify_return_packet(packet)
        self.assertFalse(ok)
        self.assertTrue(problems)

    def test_return_packet_binds_attached_creation_manifest(self):
        source = self.base / "source.md"
        source.write_text("base\n")
        manifest_path = self.base / "creation.json"
        cc.create_manifest(
            manifest_path, creator="Creator", title="Work",
            intent="Finish", permitted_use="Task only",
            prohibited_use="Training", state_architecture="Local broker",
            files=["source.md"], base=self.base)
        self.broker.attach_creation_manifest(manifest_path, "Creator")
        packet = self.broker.build_return_packet(self.base / "packet", "Creator")
        self.assertTrue((packet / "creation-manifest.json").is_file())
        ok, problems = cv.verify_return_packet(packet)
        self.assertTrue(ok, problems)


    def test_attached_manifest_removal_blocks_packet(self):
        source = self.base / "source.md"
        source.write_text("base\n")
        manifest_path = self.base / "creation.json"
        cc.create_manifest(
            manifest_path, creator="Creator", title="Work",
            intent="Finish", permitted_use="Task only",
            prohibited_use="Training", state_architecture="Local broker",
            files=["source.md"], base=self.base)
        self.broker.attach_creation_manifest(manifest_path, "Creator")
        (self.root / "creation-manifest.json").unlink()
        with self.assertRaises(cb.BrokerError):
            self.broker.build_return_packet(self.base / "packet", "Creator")

    def test_initialization_rejects_symlinked_project_root(self):
        target = self.base / "target"
        target.mkdir()
        link = self.base / "link"
        link.symlink_to(target)
        with self.assertRaises(cb.BrokerError):
            cb.CustodyBroker.init(link, creator="Creator", title="Work")


if __name__ == "__main__":
    unittest.main()
