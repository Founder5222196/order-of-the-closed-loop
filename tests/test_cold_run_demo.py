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
import cold_run_demo as demo
import custody_broker as cb
import custody_verifier as cv


class ColdRunDemoTests(unittest.TestCase):
    def test_demo_reproduces_claims_and_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "cold-run"
            report = demo.run_demo(output)
            outcomes = {r["test"]: r["outcome"] for r in report["results"]}
            self.assertEqual(outcomes["unapproved commit refusal"], "reproduced")
            self.assertEqual(outcomes["local-only disclosure refusal"], "reproduced")
            self.assertEqual(outcomes["correction preservation"], "reproduced")
            self.assertEqual(outcomes["separate verifier packet check"],
                             "reproduced")
            self.assertEqual(outcomes["direct same-user write boundary"],
                             "reproduced")
            self.assertTrue((output / "REPORT.md").is_file())
            saved = json.loads(
                (output / "cold-run-report.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["evaluator_status"], "OPEN")
            ok, problems = cv.verify_return_packet(output / "return-packet")
            self.assertTrue(ok, problems)

    def test_demo_refuses_nonempty_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "cold-run"
            output.mkdir()
            (output / "existing.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(cb.BrokerError):
                demo.run_demo(output)


if __name__ == "__main__":
    unittest.main()
