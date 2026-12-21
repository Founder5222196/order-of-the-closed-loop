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
import creation_custody as cc


class CreationCustodyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "work.md").write_text("creator draft\n", encoding="utf-8")
        self.manifest = self.base / "custody.json"

    def tearDown(self):
        self.tmp.cleanup()

    def make(self):
        return cc.create_manifest(
            self.manifest,
            creator="Creator",
            title="Work",
            intent="Use AI as an instrument and receive the creation back",
            permitted_use="Edit the supplied draft",
            prohibited_use="Training, publicity, or transfer without permission",
            state_architecture="Stateless model; wrapper state declared",
            files=["work.md"],
            base=self.base,
        )

    def test_create_and_verify(self):
        manifest = self.make()
        self.assertEqual(manifest["evaluator_status"], "OPEN")
        ok, problems = cc.verify_manifest(self.manifest, base=self.base)
        self.assertTrue(ok, problems)

    def test_refuses_overwrite_and_empty_declaration(self):
        self.make()
        with self.assertRaises(cc.CustodyError):
            self.make()
        with self.assertRaises(cc.CustodyError):
            cc.create_manifest(
                self.base / "other.json", "Creator", "Work", "Intent",
                " ", "No training", "Stateless", ["work.md"], base=self.base)

    def test_contribution_provenance_and_inventory_refresh(self):
        self.make()
        (self.base / "work.md").write_text("creator draft\nAI proposal\n",
                                           encoding="utf-8")
        manifest = cc.add_contribution(
            self.manifest,
            actor="AI instrument",
            kind="ai-proposal",
            description="Proposed a closing paragraph",
            decision="undecided",
            affected_files=["work.md"],
            base=self.base,
        )
        self.assertEqual(manifest["events"][-1]["kind"], "ai-proposal")
        self.assertEqual(manifest["events"][-1]["decision"], "undecided")
        ok, problems = cc.verify_manifest(self.manifest, base=self.base)
        self.assertTrue(ok, problems)

    def test_creator_correction_is_not_absorbed(self):
        self.make()
        manifest = cc.add_contribution(
            self.manifest,
            actor="Creator",
            kind="creator-correction",
            description="Corrected the instrument's continuity claim",
            decision="accepted",
            base=self.base,
        )
        self.assertEqual(manifest["events"][-1]["actor"], "Creator")
        self.assertEqual(manifest["events"][-1]["kind"], "creator-correction")

    def test_silent_file_change_detected(self):
        self.make()
        (self.base / "work.md").write_text("tampered\n", encoding="utf-8")
        ok, problems = cc.verify_manifest(self.manifest, base=self.base)
        self.assertFalse(ok)
        self.assertTrue(any("sha256 changed" in p for p in problems))

    def test_manifest_tamper_refused(self):
        self.make()
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        manifest["creator"] = "Someone else"
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        ok, problems = cc.verify_manifest(self.manifest, base=self.base)
        self.assertFalse(ok)
        self.assertTrue(any("manifest_hash mismatch" in p for p in problems))

    def test_return_packet_contains_creation_and_provenance(self):
        self.make()
        cc.add_contribution(
            self.manifest,
            actor="Creator",
            kind="creator-correction",
            description="Restored the missing scene",
            decision="accepted",
            base=self.base,
        )
        packet = cc.build_return_packet(
            self.manifest, self.base / "packet", base=self.base)
        self.assertEqual(
            (packet / "creation" / "work.md").read_text(encoding="utf-8"),
            "creator draft\n",
        )
        returned = (packet / "RETURN.md").read_text(encoding="utf-8")
        self.assertIn("Restored the missing scene", returned)
        self.assertIn("Evaluator status: OPEN", returned)
        self.assertTrue((packet / "creation-custody-manifest.json").is_file())

    def test_return_packet_refuses_nonempty_destination(self):
        self.make()
        packet = self.base / "packet"
        packet.mkdir()
        (packet / "existing.txt").write_text("x", encoding="utf-8")
        with self.assertRaises(cc.CustodyError):
            cc.build_return_packet(self.manifest, packet, base=self.base)

    def test_cli_round_trip(self):
        rc = cc.main([
            "--base", str(self.base), "init",
            "--output", str(self.manifest),
            "--creator", "Creator",
            "--title", "Work",
            "--intent", "Receive the creation back",
            "--permitted-use", "Edit",
            "--prohibited-use", "Training",
            "--state-architecture", "Stateless model, declared wrapper",
            "work.md",
        ])
        self.assertEqual(rc, 0)
        rc = cc.main(["--base", str(self.base), "verify", str(self.manifest)])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
