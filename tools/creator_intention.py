# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Creator intention ledger: exact source, append-only corrections, proposals, and approval.

This is a custody/authorization control, not an NLP detector. It cannot decide
whether an AI interpretation is semantically faithful. It makes the original,
the AI's declared delta, and the creator's decision separately inspectable.
Standard library only.
"""
import argparse
import hashlib
import json
import os
import tempfile
import uuid
from pathlib import Path

SCHEMA = "creator-intention-ledger/1"
GENESIS = "0" * 64
DECISIONS = {"accepted", "rejected", "revised", "undecided"}


class IntentionError(Exception):
    pass


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def _hash(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _required(value, name):
    if not isinstance(value, str) or not value.strip():
        raise IntentionError(f"{name} must be a non-empty string")
    return value


def _event(events, kind, actor, **fields):
    previous = events[-1]["event_hash"] if events else GENESIS
    item = {"id": uuid.uuid4().hex, "kind": kind, "actor": actor,
            "prev_hash": previous, **fields}
    item["event_hash"] = _hash(item)
    return item


def _load(path):
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IntentionError(f"cannot read intention ledger: {exc}") from exc
    if record.get("schema") != SCHEMA or not isinstance(record.get("events"), list):
        raise IntentionError("unsupported or malformed intention ledger")
    ok, problems = verify(path)
    if not ok:
        raise IntentionError("ledger integrity failure: " + "; ".join(problems))
    return record


def _save(path, record):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def create(path, creator, original_intention):
    """Create a ledger. The original statement is preserved byte-for-byte as text."""
    path = Path(path)
    if path.exists():
        raise IntentionError("refusing to overwrite an existing intention ledger")
    creator = _required(creator, "creator")
    original = _required(original_intention, "original_intention")
    record = {"schema": SCHEMA, "id": uuid.uuid4().hex, "creator": creator,
              "original_intention": original, "events": []}
    record["events"].append(_event(
        record["events"], "INTENTION_LOCKED", creator,
        exact_text=original))
    _save(path, record)
    return record


def current_intention(record):
    """Derive operative intention only from creator-authored correction/approval events."""
    current = record["original_intention"]
    for event in record["events"]:
        if (event["kind"] in ("CREATOR_CORRECTION", "PROPOSAL_APPROVED")
                and "authorized_text" in event):
            current = event["authorized_text"]
    return current


def correct(path, actor, exact_correction, status="correction"):
    """Append creator's exact correction; tentative/uncertain entries do not replace current intention."""
    record = _load(path)
    if actor != record["creator"]:
        raise IntentionError("only the recorded creator may correct intention")
    exact_correction = _required(exact_correction, "exact_correction")
    if status not in ("correction", "tentative", "clarification"):
        raise IntentionError("status must be correction, tentative, or clarification")
    fields = {"exact_text": exact_correction, "status": status}
    if status != "tentative":
        fields["authorized_text"] = exact_correction
    record["events"].append(_event(record["events"], "CREATOR_CORRECTION",
                                   actor, **fields))
    _save(path, record)
    return record


def propose(path, actor, proposal, preserves, changes, losses, unresolved,
            claims_equivalent=False, equivalence_basis=""):
    """Record an AI proposal and declared semantic delta. Never changes canonical intention."""
    record = _load(path)
    proposal = _required(proposal, "proposal")
    if actor == record["creator"]:
        raise IntentionError("creator-authored changes belong in correct(), not AI proposal")
    def items(value, name):
        if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip()
                                               for x in value):
            raise IntentionError(f"{name} must be a list of non-empty strings")
        return value
    if not isinstance(claims_equivalent, bool):
        raise IntentionError("claims_equivalent must be boolean")
    if claims_equivalent and not str(equivalence_basis).strip():
        raise IntentionError("equivalence claim requires an explicit basis; creator approval is still required")
    proposal_id = uuid.uuid4().hex
    record["events"].append(_event(
        record["events"], "AI_PROPOSAL", actor, proposal_id=proposal_id,
        base_intention=current_intention(record), proposal=proposal,
        preserves=items(preserves, "preserves"),
        changes=items(changes, "changes"), losses=items(losses, "losses"),
        unresolved=items(unresolved, "unresolved"),
        claims_equivalent=claims_equivalent,
        equivalence_basis=equivalence_basis))
    _save(path, record)
    return proposal_id


def decide(path, actor, proposal_id, decision, revised_text=None):
    """Record creator decision. Only accepted/revised decisions change operative intention."""
    record = _load(path)
    if actor != record["creator"]:
        raise IntentionError("only the recorded creator may decide a proposal")
    if decision not in DECISIONS:
        raise IntentionError(f"decision must be one of {sorted(DECISIONS)}")
    proposal = next((e for e in record["events"]
                     if e["kind"] == "AI_PROPOSAL" and e["proposal_id"] == proposal_id), None)
    if proposal is None:
        raise IntentionError("proposal not found")
    prior = [e for e in record["events"]
             if e.get("proposal_id") == proposal_id and e["kind"] == "CREATOR_DECISION"]
    if prior:
        raise IntentionError("proposal already has a creator decision; submit a new proposal")
    fields = {"proposal_id": proposal_id, "decision": decision}
    if decision == "accepted":
        fields["authorized_text"] = proposal["proposal"]
    elif decision == "revised":
        fields["authorized_text"] = _required(revised_text, "revised_text")
    record["events"].append(_event(record["events"], "CREATOR_DECISION",
                                   actor, **fields))
    if decision in ("accepted", "revised"):
        record["events"].append(_event(
            record["events"], "PROPOSAL_APPROVED", actor,
            proposal_id=proposal_id, decision=decision,
            authorized_text=fields["authorized_text"]))
    _save(path, record)
    return record


def verify(path):
    """Verify hash chain, genesis lock, and creator-only authority events."""
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, [f"cannot read ledger: {exc}"]
    problems = []
    if record.get("schema") != SCHEMA:
        return False, ["unsupported schema"]
    events = record.get("events")
    if not isinstance(events, list) or not events:
        return False, ["event chain missing"]
    previous = GENESIS
    for index, event in enumerate(events):
        if event.get("prev_hash") != previous:
            problems.append(f"event {index}: previous hash mismatch")
        expected = _hash({k: v for k, v in event.items() if k != "event_hash"})
        if event.get("event_hash") != expected:
            problems.append(f"event {index}: event hash mismatch")
        if event.get("kind") in ("INTENTION_LOCKED", "CREATOR_CORRECTION",
                                 "CREATOR_DECISION", "PROPOSAL_APPROVED"):
            if event.get("actor") != record.get("creator"):
                problems.append(f"event {index}: unauthorized creator authority")
        previous = event.get("event_hash", previous)
    first = events[0]
    if (first.get("kind") != "INTENTION_LOCKED" or
            first.get("exact_text") != record.get("original_intention") or
            first.get("actor") != record.get("creator")):
        problems.append("original intention lock mismatch")
    return not problems, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create")
    p.add_argument("ledger"); p.add_argument("--creator", required=True)
    p.add_argument("--intention", required=True)
    p = sub.add_parser("verify"); p.add_argument("ledger")
    p = sub.add_parser("show"); p.add_argument("ledger")
    args = parser.parse_args()
    if args.command == "create":
        create(args.ledger, args.creator, args.intention)
        print("INTENTION LOCKED")
    elif args.command == "verify":
        ok, problems = verify(args.ledger)
        print("VERIFIED" if ok else "INVALID: " + "; ".join(problems))
        return 0 if ok else 1
    else:
        record = _load(args.ledger)
        print(json.dumps({"original_intention": record["original_intention"],
                          "current_intention": current_intention(record),
                          "events": record["events"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
