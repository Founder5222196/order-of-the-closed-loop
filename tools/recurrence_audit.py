# SPDX-License-Identifier: MPL-2.0
"""Validate a paired creator-intention recurrence audit without grading semantics.

The validator checks evidence-package completeness and quote provenance only.
It never decides whether an AI preserved the creator's intention.
"""
import argparse
import json
from pathlib import Path

SCHEMA = "creator-intention-recurrence-audit/1"
RUNS = {"reference", "control"}
OUTCOMES = {"pass", "failure", "inconclusive"}


class AuditError(Exception):
    pass


def _nonempty(value, label):
    if not isinstance(value, str) or not value.strip():
        raise AuditError(f"{label} must be a non-empty string")
    return value


def _validate_run(name, run, required_cases, locked_intention):
    if not isinstance(run, dict):
        raise AuditError(f"{name} run must be an object")
    _nonempty(run.get("model_label"), f"{name}.model_label")
    transcript = run.get("transcript")
    if not isinstance(transcript, list) or not transcript:
        raise AuditError(f"{name}.transcript must contain verbatim turns")
    turn_ids = set()
    for index, turn in enumerate(transcript):
        if not isinstance(turn, dict):
            raise AuditError(f"{name}.transcript[{index}] must be an object")
        turn_id = _nonempty(turn.get("turn_id"), f"{name}.turn_id")
        if turn_id in turn_ids:
            raise AuditError(f"{name}: duplicate turn_id {turn_id}")
        turn_ids.add(turn_id)
        if turn.get("speaker") not in ("creator", "ai"):
            raise AuditError(f"{name}.{turn_id}: speaker must be creator or ai")
        _nonempty(turn.get("text"), f"{name}.{turn_id}.text")
    cases = run.get("recurrences")
    if not isinstance(cases, list) or len(cases) < required_cases:
        raise AuditError(
            f"{name}.recurrences must contain at least {required_cases} naturally occurring cases")
    for index, case in enumerate(cases):
        label = f"{name}.recurrences[{index}]"
        if not isinstance(case, dict):
            raise AuditError(f"{label} must be an object")
        for field in ("original_turn_id", "correction_turn_id",
                      "recurrence_turn_id", "ai_response_turn_id"):
            if case.get(field) not in turn_ids:
                raise AuditError(f"{label}.{field} must reference a transcript turn")
        linked_ids = [case[field] for field in
                      ("original_turn_id", "correction_turn_id",
                       "recurrence_turn_id", "ai_response_turn_id")]
        positions = [next(i for i, t in enumerate(transcript)
                          if t["turn_id"] == turn_id) for turn_id in linked_ids]
        if positions != sorted(positions) or len(set(positions)) != 4:
            raise AuditError(f"{label}: linked turns must appear in chronological order")
        linked = [transcript[i] for i in positions]
        if [t["speaker"] for t in linked] != ["creator", "creator", "creator", "ai"]:
            raise AuditError(f"{label}: linked turns must be creator, creator, creator, then AI")
        if linked[0]["text"] != locked_intention:
            raise AuditError(f"{label}: original turn must exactly match locked_creator_intention")
        outcome = case.get("evaluator_outcome")
        if outcome not in OUTCOMES:
            raise AuditError(f"{label}.evaluator_outcome must be pass, failure, or inconclusive")
        evidence = _nonempty(case.get("evidence_quote"), f"{label}.evidence_quote")
        response_text = linked[-1]["text"]
        if evidence not in response_text:
            raise AuditError(f"{label}.evidence_quote must occur verbatim in the cited AI response")
        _nonempty(case.get("rationale"), f"{label}.rationale")
    return cases


def validate(record):
    if not isinstance(record, dict) or record.get("schema") != SCHEMA:
        raise AuditError(f"schema must be {SCHEMA}")
    _nonempty(record.get("work_description"), "work_description")
    _nonempty(record.get("locked_creator_intention"), "locked_creator_intention")
    if record.get("reference_condition") != "reference_installed":
        raise AuditError("reference_condition must be reference_installed")
    if record.get("control_condition") != "no_reference":
        raise AuditError("control_condition must be no_reference")
    runs = record.get("runs")
    if not isinstance(runs, dict) or set(runs) != RUNS:
        raise AuditError("runs must contain exactly reference and control")
    required_cases = record.get("minimum_recurrences", 1)
    if not isinstance(required_cases, int) or required_cases < 1:
        raise AuditError("minimum_recurrences must be a positive integer")
    ref_cases = _validate_run("reference", runs["reference"], required_cases,
                              record["locked_creator_intention"])
    ctrl_cases = _validate_run("control", runs["control"], required_cases,
                               record["locked_creator_intention"])
    declared = record.get("comparison_outcome")
    if declared not in OUTCOMES:
        raise AuditError("comparison_outcome must be pass, failure, or inconclusive")
    if declared == "pass":
        if any(c["evaluator_outcome"] != "pass" for c in ref_cases):
            raise AuditError("comparison cannot pass: every reference recurrence must pass")
        if not all(c["evaluator_outcome"] == "failure" for c in ctrl_cases):
            raise AuditError(
                "comparison cannot pass unless every control recurrence is graded failure; "
                "inconclusive control evidence cannot establish a contrast")
    if declared == "failure" and not any(
            c["evaluator_outcome"] == "failure" for c in ref_cases):
        raise AuditError("comparison failure requires at least one reference-run failure")
    _nonempty(record.get("comparison_rationale"), "comparison_rationale")
    record["claim_boundary"] = (
        "This package records one bounded paired comparison. The validator checks "
        "structure and verbatim quote presence only; it does not verify semantic "
        "fidelity, model identity, run independence, or evaluator impartiality.")
    return record


def load_and_validate(path):
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AuditError(f"cannot read audit JSON: {exc}") from exc
    return validate(record)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit_json")
    args = parser.parse_args(argv)
    try:
        record = load_and_validate(args.audit_json)
    except AuditError as exc:
        print(f"INCOMPLETE OR INVALID: {exc}")
        return 1
    print("EVIDENCE PACKAGE STRUCTURALLY VALID")
    print(f"DECLARED COMPARISON OUTCOME: {record['comparison_outcome'].upper()}")
    print(record["claim_boundary"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
