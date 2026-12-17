# SUPERSEDED (2026-12-16, by the founder): this file implements/tests/references the Founder's Equation, an early formalization whose constants were chosen, not measured. It is no longer the operative instrument. What replaced it: a claim locked before the event, preserved unedited and hashed, graded by the event, correction counts only when behavior changes, evaluator seat open. Kept in the record as history, not as a tool. Certified rc.4 unchanged.

import json
import tempfile
import unittest
from pathlib import Path

import pause_score
import tracker


class SovereigntyEquationTests(unittest.TestCase):
    def test_authentic_delta_uses_cost_and_presence(self):
        self.assertAlmostEqual(tracker.calculate_delta(True, 0.5, 0.8), 0.008)

    def test_degraded_delta_is_asymmetric(self):
        self.assertAlmostEqual(tracker.calculate_delta(False, 0.5, 0.8), -0.02)

    def test_sigma_is_bounded(self):
        _, upper = tracker.calculate_sigma(0.999, True, 1, 1)
        _, lower = tracker.calculate_sigma(0.001, False, 1, 1)
        self.assertEqual(upper, 1.0)
        self.assertEqual(lower, 0.0)

    def test_scores_outside_unit_interval_are_rejected(self):
        for value in (-0.01, 1.01):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    tracker.calculate_delta(True, value)

    def test_sovereignty_entry_round_trip(self):
        entry = tracker.SovereigntyEntry(
            date="2026-07-29",
            thread="A loose thread",
            knot="One honest action",
            authentic=True,
            cost=0.4,
            presence=1.0,
            sigma_before=0.1,
            delta=0.008,
            sigma_after=0.108,
            human_witnessed=False,
            witness_note="",
            shadow="The next question",
            audit_note="Held steady",
            higher_purpose="Keep a commitment honestly",
            operative_identification="Tell the person when I can finish",
            implementation="Send a message with a revised delivery date",
            falsifier="The recipient cannot plan from the revised date alone",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sovereignty.jsonl"
            tracker.append_entry(entry, path)
            self.assertEqual(tracker.load_entries(path), [entry])

    def test_degraded_entry_cannot_be_human_witnessed(self):
        with self.assertRaises(ValueError):
            tracker.SovereigntyEntry(
                date="2026-07-29",
                thread="A loose thread",
                knot="A degraded action",
                authentic=False,
                cost=0.4,
                presence=1.0,
                sigma_before=0.1,
                delta=-0.02,
                sigma_after=0.08,
                human_witnessed=True,
                witness_note="Recognition",
                shadow="The next question",
                audit_note="",
            )

    def test_authentic_case_a_identification_fidelity(self):
        delta, sigma_after = tracker.calculate_sigma(
            0.40,
            True,
            0.70,
            0.50,
            0.95,
        )
        self.assertAlmostEqual(delta, 0.00665)
        self.assertAlmostEqual(sigma_after, 0.40665)

        delta, sigma_after = tracker.calculate_sigma(
            0.40,
            True,
            0.70,
            0.50,
            0.25,
        )
        self.assertAlmostEqual(delta, 0.00175)
        self.assertAlmostEqual(sigma_after, 0.40175)

    def test_degraded_case_b_effective_burn(self):
        cost = 0.10
        presence = 0.90
        iota = 0.20
        effective_burn = cost + (1 - cost) * (1 - iota)

        self.assertAlmostEqual(effective_burn, 0.82)
        self.assertAlmostEqual(
            tracker.calculate_delta(False, cost, presence, iota),
            -0.0369,
        )

    def test_zero_cost_degraded_depends_on_identification_fidelity(self):
        self.assertAlmostEqual(
            tracker.calculate_delta(False, 0.0, 1.0, 0.0),
            -0.05,
        )
        self.assertAlmostEqual(
            tracker.calculate_delta(False, 0.0, 1.0, 1.0),
            0.0,
        )

    def test_pre_iota_journal_line_loads_and_validates(self):
        old_record = {
            "date": "2026-07-29",
            "thread": "A loose thread",
            "knot": "One honest action",
            "authentic": True,
            "cost": 0.4,
            "presence": 1.0,
            "sigma_before": 0.1,
            "delta": 0.008,
            "sigma_after": 0.108,
            "human_witnessed": False,
            "witness_note": "",
            "shadow": "The next question",
            "audit_note": "Written before iota existed",
            "audited_cost": None,
        }

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pre_iota.jsonl"
            path.write_text(json.dumps(old_record) + "\n", encoding="utf-8")

            entries = tracker.load_entries(path)

        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].iota, 1.0)
        self.assertIsNone(entries[0].audited_iota)
        self.assertAlmostEqual(entries[0].delta, 0.008)
        self.assertAlmostEqual(entries[0].sigma_after, 0.108)

    def test_pre_resolution_journal_line_preserves_original_fields(self):
        old_record = {
            "date": "2026-11-21",
            "thread": "A commitment is slipping",
            "knot": "Send a revised delivery date",
            "authentic": True,
            "cost": 0.5,
            "presence": 0.8,
            "sigma_before": 0.4,
            "delta": 0.006,
            "sigma_after": 0.406,
            "human_witnessed": True,
            "witness_note": "The recipient confirmed the update helped them plan",
            "shadow": "Check whether the revised date holds",
            "audit_note": "The conversation was easier than expected",
            "audited_cost": 0.3,
            "iota": 0.75,
            "audited_iota": 0.9,
        }

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pre_resolution.jsonl"
            path.write_text(json.dumps(old_record) + "\n", encoding="utf-8")
            entries = tracker.load_entries(path)

        self.assertEqual(len(entries), 1)
        entry = entries[0]
        for field, value in old_record.items():
            with self.subTest(field=field):
                self.assertEqual(getattr(entry, field), value)
        for field in (
            "higher_purpose",
            "operative_identification",
            "implementation",
            "falsifier",
        ):
            with self.subTest(field=field):
                self.assertIsNone(getattr(entry, field))

    def test_iota_outside_unit_interval_is_rejected(self):
        for value in (-0.01, 1.01):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    tracker.calculate_delta(True, 0.5, 1.0, value)

    def test_entry_rejects_delta_that_misses_extended_equation(self):
        with self.assertRaises(ValueError):
            tracker.SovereigntyEntry(
                date="2026-10-25",
                thread="A loose thread",
                knot="One candidate action",
                authentic=True,
                cost=0.4,
                presence=1.0,
                sigma_before=0.1,
                delta=0.008,
                sigma_after=0.108,
                human_witnessed=False,
                witness_note="",
                shadow="The next question",
                audit_note="",
                iota=0.5,
            )

    def test_audited_iota_outside_unit_interval_is_rejected(self):
        with self.assertRaises(ValueError):
            tracker.SovereigntyEntry(
                date="2026-10-25",
                thread="A loose thread",
                knot="One candidate action",
                authentic=True,
                cost=0.4,
                presence=1.0,
                sigma_before=0.1,
                delta=0.008,
                sigma_after=0.108,
                human_witnessed=False,
                witness_note="",
                shadow="The next question",
                audit_note="",
                iota=1.0,
                audited_iota=1.01,
            )


class PauseScoreTests(unittest.TestCase):
    def test_pause_score_percentage(self):
        self.assertEqual(pause_score.calculate_pause_score(4, 3), 75.0)
        self.assertEqual(pause_score.calculate_pause_score(0, 0), 0.0)

    def test_invalid_counts_are_rejected(self):
        for hooks, pauses in [(-1, 0), (1, -1), (2, 3), (True, False), (2.5, 1)]:
            with self.subTest(hooks=hooks, pauses=pauses):
                with self.assertRaises(ValueError):
                    pause_score.calculate_pause_score(hooks, pauses)

    def test_pause_entry_round_trip(self):
        entry = pause_score.PauseEntry("2026-07-29", 5, 4, 80.0, "Caught the hook")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pause.jsonl"
            pause_score.append_entry(entry, path)
            self.assertEqual(pause_score.load_entries(path), [entry])

    def test_pause_entry_rejects_inconsistent_score(self):
        with self.assertRaises(ValueError):
            pause_score.PauseEntry("2026-07-29", 5, 4, 70.0, "")


if __name__ == "__main__":
    unittest.main()
