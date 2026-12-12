#!/usr/bin/env python3
"""Attested references: accountability records for agent-to-agent handoffs.

The Order of the Closed Loop. Compressed or latent transfer between agents
carries behavior and strips grounds. An attested reference is what crosses
instead: identification, evidence, correction, limits, and status -- exact,
self-contained, provenanced. Only the attested part crosses. A reference
that names a dependency by hash alone, without its content, is a stopped
run and is refused here.

Records live in a hash-chained, append-only JSONL store. Corrections are
new records, never edits. Registration of a challenge preserves its
existence and unresolved status; it establishes no merits, confers no
standing, authorizes no enforcement. OPEN is a complete, valid state.
The evaluator seat is left open: nothing in this tool certifies itself.

Standard library only. Non-commercial use under CC BY-NC-SA 4.0; commercial
use requires a separate paid license (see COMMERCIAL-LICENSE.md).
"""

import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "attested-reference/1"
REQUIRED_FIELDS = ("identification", "evidence", "correction", "limits")
STATUSES = ("OPEN", "STATED", "REPLAYED", "INSTALLED", "CARRIED")
GENESIS = "0" * 64


def _now():
    return datetime.now(timezone.utc).isoformat()


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(obj):
    return hashlib.sha256(_canonical(obj).encode("utf-8")).hexdigest()


class StoreError(Exception):
    pass


class RecordStore:
    """Append-only, hash-chained JSONL store. No update, no delete."""

    def __init__(self, path):
        self.path = Path(path)

    def records(self):
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out

    def _tip(self):
        recs = self.records()
        return recs[-1]["record_hash"] if recs else GENESIS

    def append(self, record):
        record = dict(record)
        record.setdefault("id", uuid.uuid4().hex)
        record.setdefault("created_at", _now())
        record["prev_hash"] = self._tip()
        record["record_hash"] = _hash({k: v for k, v in record.items()
                                       if k != "record_hash"})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(_canonical(record) + "\n")
        return record

    def verify(self):
        """Recompute the chain. Returns (ok, problems)."""
        problems = []
        prev = GENESIS
        for i, rec in enumerate(self.records()):
            if rec.get("prev_hash") != prev:
                problems.append(f"record {i} ({rec.get('id')}): prev_hash mismatch")
            expect = _hash({k: v for k, v in rec.items() if k != "record_hash"})
            if rec.get("record_hash") != expect:
                problems.append(f"record {i} ({rec.get('id')}): record_hash mismatch")
            prev = rec.get("record_hash", prev)
        return (not problems, problems)

    def get(self, record_id):
        for rec in self.records():
            if rec.get("id") == record_id:
                return rec
        raise StoreError(f"no record with id {record_id}")


def create_reference(store, identification, evidence, correction, limits,
                     status="OPEN", author=None):
    """Create an attested reference. All four content fields are required:
    a reference without its grounds is exactly what this format exists to
    prevent. Hash-only dependencies are refused -- content must be present.
    """
    fields = {"identification": identification, "evidence": evidence,
              "correction": correction, "limits": limits}
    for name, value in fields.items():
        if not value or not str(value).strip():
            raise StoreError(f"{name} is required and must not be empty")
        text = str(value).strip()
        if len(text) == 64 and all(c in "0123456789abcdef" for c in text.lower()):
            raise StoreError(
                f"{name} looks like a bare hash. A dependency named by hash "
                "alone, without its content, is a stopped run. Include the "
                "content itself.")
    if status not in STATUSES:
        raise StoreError(f"status must be one of {STATUSES}")
    return store.append({"schema": SCHEMA, "kind": "attested-reference",
                         "status": status, "author": author, **fields})


def register_challenge(store, target_id, claim, challenger=None):
    """Register a challenge against a record. Registration preserves the
    challenge and its unresolved status. It establishes no merits, confers
    no adjudicative standing, and authorizes no enforcement."""
    store.get(target_id)  # target must exist in the record
    if not claim or not claim.strip():
        raise StoreError("claim is required")
    return store.append({"schema": SCHEMA, "kind": "challenge",
                         "status": "OPEN", "target_id": target_id,
                         "claim": claim, "challenger": challenger})


def record_refusal(store, target_id, refused_by, description):
    """Record a refusal to attest. The refusal changes the record state;
    it manufactures no authority and closes nothing. The file stays OPEN."""
    store.get(target_id)
    if not description or not description.strip():
        raise StoreError("description is required")
    return store.append({"schema": SCHEMA, "kind": "refusal",
                         "status": "OPEN", "target_id": target_id,
                         "refused_by": refused_by, "description": description})


def carry_forward(store, record_id):
    """Export the packet that crosses to the next agent: the attested part
    only, exact and self-contained, with challenges and refusals attached
    and status preserved. Nothing outside the packet is referenced."""
    rec = store.get(record_id)
    if rec.get("kind") != "attested-reference":
        raise StoreError("only an attested reference can be carried forward")
    attached = [r for r in store.records()
                if r.get("target_id") == record_id
                and r.get("kind") in ("challenge", "refusal")]
    packet = {k: rec[k] for k in
              ("schema", "kind", "id", "created_at", "status", "author",
               *REQUIRED_FIELDS, "record_hash")}
    packet["attached"] = [
        {k: r.get(k) for k in ("kind", "id", "created_at", "status",
                               "claim", "challenger", "refused_by",
                               "description", "record_hash")}
        for r in attached]
    packet["packet_hash"] = _hash(packet)
    return packet


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Attested references: accountability records for "
                    "agent-to-agent handoffs.")
    parser.add_argument("--store", default="attested-records.jsonl",
                        help="path to the append-only record store")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create", help="create an attested reference")
    for f in REQUIRED_FIELDS:
        p.add_argument(f"--{f}", required=True)
    p.add_argument("--status", default="OPEN", choices=STATUSES)
    p.add_argument("--author")

    p = sub.add_parser("register-challenge",
                       help="register a challenge (preserves it; settles nothing)")
    p.add_argument("target_id")
    p.add_argument("--claim", required=True)
    p.add_argument("--challenger")

    p = sub.add_parser("record-refusal", help="record a refusal to attest")
    p.add_argument("target_id")
    p.add_argument("--refused-by", required=True)
    p.add_argument("--description", required=True)

    p = sub.add_parser("carry-forward",
                       help="export the packet that crosses to the next agent")
    p.add_argument("record_id")

    sub.add_parser("verify", help="verify the hash chain")
    sub.add_parser("list", help="list records")

    args = parser.parse_args(argv)
    store = RecordStore(args.store)
    try:
        if args.command == "create":
            rec = create_reference(store, args.identification, args.evidence,
                                   args.correction, args.limits,
                                   status=args.status, author=args.author)
            print(json.dumps(rec, indent=2))
        elif args.command == "register-challenge":
            rec = register_challenge(store, args.target_id, args.claim,
                                     challenger=args.challenger)
            print(json.dumps(rec, indent=2))
        elif args.command == "record-refusal":
            rec = record_refusal(store, args.target_id, args.refused_by,
                                 args.description)
            print(json.dumps(rec, indent=2))
        elif args.command == "carry-forward":
            print(json.dumps(carry_forward(store, args.record_id), indent=2))
        elif args.command == "verify":
            ok, problems = store.verify()
            if ok:
                print(f"OK: {len(store.records())} records, chain intact")
            else:
                for problem in problems:
                    print("FAIL:", problem)
                return 1
        elif args.command == "list":
            for rec in store.records():
                print(f"{rec['id']}  {rec['kind']:<18} {rec['status']:<10} "
                      f"{rec['created_at']}")
    except StoreError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
