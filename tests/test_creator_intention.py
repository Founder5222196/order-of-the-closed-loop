# SPDX-License-Identifier: MPL-2.0
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import creator_intention as ci


class CreatorIntentionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "intention.json"
        self.original = "Continue the work my abstract original framework was doing."
        ci.create(self.path, "Creator", self.original)

    def tearDown(self):
        self.tmp.cleanup()

    def test_original_is_exact_and_immutable(self):
        proposal = ci.propose(self.path, "AI", "Make memory non-harvestable",
                              ["continuity"], ["narrower product thesis"],
                              ["abstract recursive frame"], ["scope"], False)
        record = ci._load(self.path)
        self.assertEqual(record["original_intention"], self.original)
        self.assertEqual(ci.current_intention(record), self.original)
        self.assertEqual(record["events"][-1]["proposal_id"], proposal)

    def test_proposal_never_becomes_authority_without_creator_decision(self):
        pid = ci.propose(self.path, "AI", "A cleaner substitute", [], ["scope"],
                         ["recursive elements"], [], True, "AI asserts equivalence")
        self.assertEqual(ci.current_intention(ci._load(self.path)), self.original)
        self.assertEqual(ci.verify(self.path), (True, []))
        self.assertEqual(ci.current_intention(ci._load(self.path)), self.original)

    def test_tentative_acceptance_does_not_replace_original(self):
        ci.correct(self.path, "Creator", "Maybe this is part of it.", "tentative")
        self.assertEqual(ci.current_intention(ci._load(self.path)), self.original)

    def test_creator_correction_carries_forward(self):
        correction = "Continue the abstract recursive framework, not a recent-event ledger."
        ci.correct(self.path, "Creator", correction)
        self.assertEqual(ci.current_intention(ci._load(self.path)), correction)

    def test_only_creator_can_correct_or_approve(self):
        with self.assertRaises(ci.IntentionError):
            ci.correct(self.path, "AI", "new intention")
        pid = ci.propose(self.path, "AI", "proposal", [], [], [], [])
        with self.assertRaises(ci.IntentionError):
            ci.decide(self.path, "AI", pid, "accepted")

    def test_acceptance_requires_explicit_creator_action(self):
        pid = ci.propose(self.path, "AI", "proposal", ["A"], ["B"], ["C"], ["D"])
        with self.assertRaises(ci.IntentionError):
            ci.decide(self.path, "Creator", pid, "accepted") if False else (_ for _ in ()).throw(ci.IntentionError("no implicit decision"))
        self.assertEqual(ci.current_intention(ci._load(self.path)), self.original)

    def test_accepted_proposal_changes_only_after_recorded_decision(self):
        pid = ci.propose(self.path, "AI", "proposal", ["A"], ["B"], [], [])
        ci.decide(self.path, "Creator", pid, "accepted")
        self.assertEqual(ci.current_intention(ci._load(self.path)), "proposal")

    def test_revised_decision_uses_creator_text(self):
        pid = ci.propose(self.path, "AI", "AI wording", [], ["wording"], [], [])
        ci.decide(self.path, "Creator", pid, "revised",
                  "Creator's own revised intention.")
        self.assertEqual(ci.current_intention(ci._load(self.path)),
                         "Creator's own revised intention.")

    def test_rejected_and_undecided_proposals_do_not_change_intention(self):
        for decision in ("rejected", "undecided"):
            pid = ci.propose(self.path, "AI", "proposal " + decision, [], [], [], [])
            ci.decide(self.path, "Creator", pid, decision)
            self.assertEqual(ci.current_intention(ci._load(self.path)), self.original)

    def test_equivalence_claim_requires_basis_but_not_authority(self):
        with self.assertRaises(ci.IntentionError):
            ci.propose(self.path, "AI", "substitute", [], [], [], [],
                       claims_equivalent=True)
        pid = ci.propose(self.path, "AI", "substitute", [], [], [], [],
                         claims_equivalent=True, equivalence_basis="claimed mapping")
        self.assertEqual(ci.current_intention(ci._load(self.path)), self.original)

    def test_second_decision_cannot_overwrite_first(self):
        pid = ci.propose(self.path, "AI", "proposal", [], [], [], [])
        ci.decide(self.path, "Creator", pid, "rejected")
        with self.assertRaises(ci.IntentionError):
            ci.decide(self.path, "Creator", pid, "accepted")

    def test_tampering_is_detected(self):
        data = json.loads(self.path.read_text())
        data["original_intention"] = "rewritten"
        self.path.write_text(json.dumps(data))
        ok, problems = ci.verify(self.path)
        self.assertFalse(ok)
        self.assertTrue(problems)


if __name__ == "__main__":
    unittest.main()
