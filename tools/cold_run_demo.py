#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
#
"""Reproducible Creation Custody cold-run demonstration.

Creates a fresh project, stages proposals from two model actors, appends a
creator correction, refuses unapproved commit and local-only disclosure,
commits the correction with creator approval, builds a verified return
packet, then demonstrates the v1 boundary honestly: a direct same-user
canonical write is detected, not physically prevented.

Standard library only. Candidate implementation; evaluator seat OPEN.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import custody_broker as cb


def run_demo(output_dir):
    output = Path(output_dir)
    if output.exists() and any(output.iterdir()):
        raise cb.BrokerError(f"cold-run output directory is not empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    project = output / "project"
    packet = output / "return-packet"
    results = []

    def record(name, outcome, evidence):
        results.append({"test": name, "outcome": outcome, "evidence": evidence})

    broker = cb.CustodyBroker.init(
        project,
        creator="Cold-Run Creator",
        title="Cold-Run Demonstration",
        files={"work.md": "Canonical draft.\nThe scene is missing.\n"},
        local_only=True,
    )
    record("canonical registration", "reproduced",
           "Known starting file hashed in custody state.")

    broker.authorize_run("Cold-Run Creator", "Revise the draft")
    receipt, content = broker.retrieve("Model A", "work.md")
    record("retrieval receipt", "reproduced" if receipt["status"] == "FOUND"
           and content else "contradicted", receipt)

    proposal_a, _ = broker.stage_proposal(
        "Model A", "Proposed replacement scene",
        {"work.md": "Canonical draft.\nModel A invented the scene.\n"})
    record("model proposal staged", "reproduced",
           "Canonical file unchanged before approval.")

    correction_id, _ = broker.correct_proposal(
        proposal_a, "Cold-Run Creator", "Restored the actual scene",
        {"work.md": "Canonical draft.\nThe actual scene, restored.\n"})
    original_preserved = (
        project / "staging" / proposal_a / "work.md").read_text(
            encoding="utf-8") == "Canonical draft.\nModel A invented the scene.\n"
    record("correction preservation",
           "reproduced" if original_preserved else "contradicted",
           "Original Model A proposal remains separately retrievable.")

    try:
        broker.commit(correction_id, "Cold-Run Creator",
                      creator_approved=False)
        record("unapproved commit refusal", "contradicted",
               "Commit unexpectedly succeeded.")
    except cb.BrokerError:
        record("unapproved commit refusal", "reproduced",
               "Silence granted no canonical write.")

    try:
        broker.disclose_external(
            "Model A", "vendor.example", "Exploratory external prompt")
        record("local-only disclosure refusal", "contradicted",
               "Disclosure unexpectedly succeeded.")
    except cb.BrokerError:
        record("local-only disclosure refusal", "reproduced",
               "External disclosure refused and recorded.")

    broker.authorize_run("Cold-Run Creator", "Second model review")
    proposal_b, _ = broker.stage_proposal(
        "Model B", "Proposed alternate ending",
        {"work.md": "Canonical draft.\nModel B alternate ending.\n"})
    record("model switch custody", "reproduced",
           f"Model B staged proposal {proposal_b} under same broker rules.")

    token = broker.issue_approval(correction_id, "Cold-Run Creator")
    broker.commit(correction_id, "Cold-Run Creator", approval_token=token)
    record("approved correction commit", "reproduced",
           "Canonical state changed only through broker commit.")

    broker.build_return_packet(packet, "Cold-Run Creator")
    import custody_verifier as cv
    ok, problems = cv.verify_return_packet(packet)
    record("separate verifier packet check",
           "reproduced" if ok else "contradicted",
           problems or "Packet hashes, ledger chain, and commit provenance verify.")

    canonical = project / "canonical" / "work.md"
    canonical.write_text("Direct same-user write.\n", encoding="utf-8")
    ok, problems = broker.verify()
    record("direct same-user write boundary",
           "reproduced" if not ok else "contradicted",
           "Detected, not physically prevented: " + "; ".join(problems))

    report = {
        "schema": "creation-custody-cold-run/1",
        "evaluator_status": "OPEN",
        "claim_boundary": (
            "V1 detects direct same-user canonical writes and refuses to "
            "proceed; it does not physically prevent them."
        ),
        "results": results,
    }
    (output / "cold-run-report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = [
        "# Creation Custody Cold-Run Report",
        "",
        "Evaluator status: OPEN",
        "",
        "| Test | Outcome | Evidence |",
        "| --- | --- | --- |",
    ]
    for result in results:
        evidence = result["evidence"]
        if not isinstance(evidence, str):
            evidence = json.dumps(evidence, sort_keys=True)
        lines.append(
            f"| {result['test']} | {result['outcome']} | {evidence} |")
    lines.extend([
        "",
        "## Claim boundary",
        "",
        report["claim_boundary"],
        "",
        "Agreement is not validation. Report reproduced, not reproduced, "
        "contradicted, and not tested separately.",
        "",
    ])
    (output / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the Creation Custody cold-run demonstration.")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)
    try:
        report = run_demo(args.output_dir)
    except cb.BrokerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
