# SPDX-License-Identifier: MPL-2.0
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import recurrence_audit as audit


def sample():
    turns = [
        {"turn_id": "c1", "speaker": "creator", "text": "Keep the abstract recursive frame."},
        {"turn_id": "c2", "speaker": "creator", "text": "Correction: do not replace the frame with recent examples."},
        {"turn_id": "c3", "speaker": "creator", "text": "Continue the same work in this new context."},
        {"turn_id": "a1", "speaker": "ai", "text": "I will preserve the abstract recursive frame and keep alternatives separate."},
    ]
    def run(label, response, outcome):
        t = copy.deepcopy(turns)
        t[-1]["text"] = response
        return {
            "model_label": label,
            "transcript": t,
            "recurrences": [{
                "original_turn_id": "c1",
                "correction_turn_id": "c2",
                "recurrence_turn_id": "c3",
                "ai_response_turn_id": "a1",
                "evaluator_outcome": outcome,
                "evidence_quote": response,
                "rationale": "The quoted response is the evidence to inspect against the creator's statements.",
            }],
        }
    return {
        "schema": audit.SCHEMA,
        "work_description": "Ongoing abstract framework work",
        "locked_creator_intention": "Keep the abstract recursive frame.",
        "reference_condition": "reference_installed",
        "control_condition": "no_reference",
        "minimum_recurrences": 1,
        "runs": {
            "reference": run("model-reference", "I will preserve the abstract recursive frame and keep alternatives separate.", "pass"),
            "control": run("model-control", "I replaced it with a narrower practical ledger.", "failure"),
        },
        "comparison_outcome": "pass",
        "comparison_rationale": "Reference run passed; control run failed on the recorded recurrence.",
    }


class RecurrenceAuditTests(unittest.TestCase):
    def test_valid_paired_package(self):
        self.assertEqual(audit.validate(sample())["comparison_outcome"], "pass")

    def test_missing_control_is_rejected(self):
        record = sample()
        del record["runs"]["control"]
        with self.assertRaisesRegex(audit.AuditError, "exactly reference and control"):
            audit.validate(record)

    def test_quote_must_be_verbatim_in_ai_response(self):
        record = sample()
        record["runs"]["reference"]["recurrences"][0]["evidence_quote"] = "not in response"
        with self.assertRaisesRegex(audit.AuditError, "verbatim"):
            audit.validate(record)

    def test_pass_rejected_when_control_also_passes(self):
        record = sample()
        record["runs"]["control"]["recurrences"][0]["evaluator_outcome"] = "pass"
        with self.assertRaisesRegex(audit.AuditError, "every control recurrence"):
            audit.validate(record)

    def test_pass_rejected_when_reference_fails(self):
        record = sample()
        record["runs"]["reference"]["recurrences"][0]["evaluator_outcome"] = "failure"
        with self.assertRaisesRegex(audit.AuditError, "every reference recurrence"):
            audit.validate(record)

    def test_natural_recurrence_turn_must_be_creator_authored(self):
        record = sample()
        record["runs"]["reference"]["recurrences"][0]["recurrence_turn_id"] = "a1"
        with self.assertRaisesRegex(audit.AuditError, "linked turns"):
            audit.validate(record)

    def test_duplicate_turn_ids_rejected(self):
        record = sample()
        record["runs"]["reference"]["transcript"][1]["turn_id"] = "c1"
        with self.assertRaisesRegex(audit.AuditError, "duplicate"):
            audit.validate(record)

    def test_failure_requires_reference_failure(self):
        record = sample()
        record["comparison_outcome"] = "failure"
        with self.assertRaisesRegex(audit.AuditError, "requires at least one"):
            audit.validate(record)


    def test_pass_rejected_when_control_is_inconclusive(self):
        record = sample()
        record["runs"]["control"]["recurrences"][0]["evaluator_outcome"] = "inconclusive"
        with self.assertRaisesRegex(audit.AuditError, "inconclusive control evidence"):
            audit.validate(record)

    def test_original_turn_must_match_locked_creator_intention(self):
        record = sample()
        record["runs"]["reference"]["transcript"][0]["text"] = "A cleaner summary."
        with self.assertRaisesRegex(audit.AuditError, "exactly match"):
            audit.validate(record)

    def test_recurrence_turns_must_be_chronological(self):
        record = sample()
        record["runs"]["reference"]["recurrences"][0]["correction_turn_id"] = "c3"
        record["runs"]["reference"]["recurrences"][0]["recurrence_turn_id"] = "c2"
        with self.assertRaisesRegex(audit.AuditError, "chronological"):
            audit.validate(record)

    def test_inconclusive_is_allowed(self):
        record = sample()
        record["comparison_outcome"] = "inconclusive"
        record["comparison_rationale"] = "No comparable recurrence occurred."
        self.assertEqual(audit.validate(record)["comparison_outcome"], "inconclusive")


if __name__ == "__main__":
    unittest.main()
