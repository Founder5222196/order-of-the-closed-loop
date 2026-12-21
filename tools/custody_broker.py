#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
#
"""Minimal local custody broker for AI-assisted creation.

The model may generate. It may not convert generation into canonical state,
a continuity claim, external disclosure, or completion without passing a
broker gate:

    no custody record -> no consequential execution
    no provenance     -> no canonical write
    no verified retrieval -> no continuity claim
    no return packet  -> no completion claim

Canonical files live under ``canonical/``. Model output is written only to
``staging/<proposal-id>/``. The broker records hash-chained events in
``ledger.jsonl``, mediates commits atomically, appends creator corrections
without erasing the original proposal, and builds a return packet that a
separate verifier can check.

Honest boundary: this library detects unauthorized canonical changes and
refuses to commit over them. Preventing a same-user process from writing
canonical files directly requires an OS sandbox, separate user, container,
or equivalent boundary outside this module. Material sent to a closed
vendor is disclosed; local-only mode therefore rejects external disclosure
unless the creator explicitly changes that permission.

Standard library only. Candidate implementation; evaluator seat OPEN.

"""

import argparse
import hashlib
import json
import os
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "custody-broker/1"
GENESIS = "0" * 64
STATES = (
    "READY",
    "EXECUTING",
    "STAGED",
    "AWAITING_COMMIT",
    "COMMITTED",
    "RETURNED",
    "FAILED",
    "REVOKED",
)
TRANSITIONS = {
    "READY": {"EXECUTING", "FAILED", "REVOKED"},
    "EXECUTING": {"STAGED", "READY", "FAILED", "REVOKED"},
    "STAGED": {"AWAITING_COMMIT", "EXECUTING", "FAILED", "REVOKED"},
    "AWAITING_COMMIT": {"COMMITTED", "STAGED", "FAILED", "REVOKED"},
    "COMMITTED": {"EXECUTING", "RETURNED", "FAILED", "REVOKED"},
    "RETURNED": {"EXECUTING", "FAILED", "REVOKED"},
    "FAILED": {"READY", "REVOKED"},
    "REVOKED": {"READY"},
}


class BrokerError(Exception):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat()


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def _hash(obj):
    return hashlib.sha256(_canonical(obj).encode("utf-8")).hexdigest()


def _bytes_hash(data):
    return hashlib.sha256(data).hexdigest()


def _file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require(value, name):
    if not value or not str(value).strip():
        raise BrokerError(f"{name} is required and must not be empty")
    return str(value).strip()


def _safe_relative(raw):
    path = Path(raw)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise BrokerError(f"unsafe project-relative path: {raw}")
    return path.as_posix()


class CustodyBroker:
    """One creator, one computer, one canonical project directory."""

    def __init__(self, project_dir):
        self.root = Path(project_dir)
        self.canonical_dir = self.root / "canonical"
        self.staging_dir = self.root / "staging"
        self.ledger_path = self.root / "ledger.jsonl"
        self.state_path = self.root / "custody-state.json"
        self.pending_path = self.root / "pending-commit.json"
        if not self.state_path.is_file():
            raise BrokerError(f"no custody record at {self.root}")
        self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        if self.state.get("schema") != SCHEMA:
            raise BrokerError("unsupported custody state schema")
        self._recover_pending_commit()

    @classmethod
    def init(cls, project_dir, creator, title, files=None, local_only=True):
        root = Path(project_dir)
        if root.exists() and any(root.iterdir()):
            raise BrokerError(f"project directory is not empty: {root}")
        (root / "canonical").mkdir(parents=True, exist_ok=True)
        (root / "staging").mkdir(parents=True, exist_ok=True)
        inventory = {}
        for relative, content in (files or {}).items():
            relative = _safe_relative(relative)
            data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
            destination = root / "canonical" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            inventory[relative] = {
                "sha256": _bytes_hash(data),
                "bytes": len(data),
            }
        state = {
            "schema": SCHEMA,
            "project_id": uuid.uuid4().hex,
            "created_at": _now(),
            "creator": _require(creator, "creator"),
            "title": _require(title, "title"),
            "status": "READY",
            "local_only": bool(local_only),
            "permissions": {
                "external_disclosure": False,
                "publication": False,
                "training": False,
                "transfer": False,
            },
            "canonical_files": inventory,
            "evaluator_status": "OPEN",
        }
        (root / "custody-state.json").write_text(
            json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (root / "ledger.jsonl").write_text("", encoding="utf-8")
        broker = cls.__new__(cls)
        broker.root = root
        broker.canonical_dir = root / "canonical"
        broker.staging_dir = root / "staging"
        broker.ledger_path = root / "ledger.jsonl"
        broker.state_path = root / "custody-state.json"
        broker.pending_path = root / "pending-commit.json"
        broker.state = state
        broker._append_event("CUSTODY_OPENED", actor=state["creator"],
                             description="Canonical project registered locally.",
                             details={"local_only": bool(local_only),
                                      "files": sorted(inventory)})
        return broker

    # -- state and ledger -------------------------------------------------
    def _save_state(self):
        self.state_path.write_text(
            json.dumps(self.state, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")

    def _transition(self, target):
        current = self.state["status"]
        if target == current:
            return
        if target not in TRANSITIONS[current]:
            raise BrokerError(f"invalid state transition: {current} -> {target}")
        self.state["status"] = target
        self._save_state()

    def events(self):
        if not self.ledger_path.exists():
            return []
        return [json.loads(line) for line in
                self.ledger_path.read_text(encoding="utf-8").splitlines()
                if line.strip()]

    def _append_event(self, kind, actor, description, details=None):
        events = self.events()
        event = {
            "sequence": len(events) + 1,
            "id": uuid.uuid4().hex,
            "created_at": _now(),
            "kind": kind,
            "actor": _require(actor, "actor"),
            "description": _require(description, "description"),
            "details": details or {},
            "prev_hash": events[-1]["event_hash"] if events else GENESIS,
        }
        event["event_hash"] = _hash(event)
        with self.ledger_path.open("a", encoding="utf-8") as handle:
            handle.write(_canonical(event) + "\n")
        return event

    def verify_ledger(self):
        problems = []
        prev = GENESIS
        for index, event in enumerate(self.events(), start=1):
            if event.get("sequence") != index:
                problems.append(f"event {index}: sequence mismatch")
            if event.get("prev_hash") != prev:
                problems.append(f"event {index}: prev_hash mismatch")
            expect = _hash({k: v for k, v in event.items()
                            if k != "event_hash"})
            if event.get("event_hash") != expect:
                problems.append(f"event {index}: event_hash mismatch")
            prev = event.get("event_hash", prev)
        return not problems, problems

    def verify_canonical(self):
        problems = []
        recorded = self.state.get("canonical_files", {})
        actual = {}
        if self.canonical_dir.exists():
            for path in sorted(self.canonical_dir.rglob("*")):
                if path.is_file():
                    relative = path.relative_to(self.canonical_dir).as_posix()
                    actual[relative] = {
                        "sha256": _file_hash(path),
                        "bytes": path.stat().st_size,
                    }
        for relative in sorted(set(recorded) | set(actual)):
            if relative not in recorded:
                problems.append(f"{relative}: unrecorded canonical file")
            elif relative not in actual:
                problems.append(f"{relative}: canonical file missing")
            elif recorded[relative] != actual[relative]:
                problems.append(f"{relative}: canonical hash changed outside broker")
        return not problems, problems

    def verify(self):
        ledger_ok, ledger_problems = self.verify_ledger()
        canonical_ok, canonical_problems = self.verify_canonical()
        return ledger_ok and canonical_ok, ledger_problems + canonical_problems

    def _require_intact(self):
        ok, problems = self.verify()
        if not ok:
            self._append_event(
                "INTEGRITY_FAILURE", actor="custody-broker",
                description="Consequential operation refused; custody record "
                            "or canonical state failed verification.",
                details={"problems": problems})
            raise BrokerError("custody verification failed: " + "; ".join(problems))

    # -- execution gates --------------------------------------------------
    def authorize_run(self, actor, purpose):
        self._require_intact()
        if self.state["status"] == "REVOKED":
            raise BrokerError("permissions revoked; run refused")
        self._transition("EXECUTING")
        return self._append_event(
            "RUN_AUTHORIZED", actor=actor,
            description=_require(purpose, "purpose"),
            details={"local_only": self.state["local_only"]})

    def stage_proposal(self, actor, description, files):
        """Write model output to staging only. Canonical state is untouched."""
        if self.state["status"] not in ("EXECUTING", "STAGED", "COMMITTED",
                                        "RETURNED"):
            raise BrokerError("authorize a run before staging a proposal")
        if not files:
            raise BrokerError("proposal must contain at least one file")
        proposal_id = uuid.uuid4().hex
        proposal_dir = self.staging_dir / proposal_id
        inventory = {}
        base = {}
        for relative, content in files.items():
            relative = _safe_relative(relative)
            data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
            destination = proposal_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            inventory[relative] = {
                "sha256": _bytes_hash(data),
                "bytes": len(data),
            }
            base[relative] = self.state["canonical_files"].get(relative)
        event = self._append_event(
            "AI_PROPOSAL", actor=actor, description=description,
            details={"proposal_id": proposal_id, "files": inventory,
                     "base": base, "decision": "undecided"})
        self._transition("STAGED")
        return proposal_id, event

    def retrieve(self, actor, relative):
        """Return canonical content only with a receipt; misses stay misses."""
        relative = _safe_relative(relative)
        recorded = self.state["canonical_files"].get(relative)
        path = self.canonical_dir / relative
        if recorded is None or not path.is_file():
            receipt = {
                "status": "MISS",
                "path": relative,
                "source_hash": None,
                "state_version": self.state["project_id"],
                "retrieved_at": _now(),
            }
            self._append_event("RETRIEVAL", actor=actor,
                               description=f"Retrieval miss: {relative}",
                               details=receipt)
            return receipt, None
        actual_hash = _file_hash(path)
        if actual_hash != recorded["sha256"]:
            receipt = {
                "status": "CONFLICT",
                "path": relative,
                "source_hash": actual_hash,
                "recorded_hash": recorded["sha256"],
                "state_version": self.state["project_id"],
                "retrieved_at": _now(),
            }
            self._append_event("RETRIEVAL", actor=actor,
                               description=f"Retrieval conflict: {relative}",
                               details=receipt)
            return receipt, None
        receipt = {
            "status": "FOUND",
            "path": relative,
            "source_hash": actual_hash,
            "bytes": recorded["bytes"],
            "state_version": self.state["project_id"],
            "retrieved_at": _now(),
        }
        self._append_event("RETRIEVAL", actor=actor,
                           description=f"Retrieved canonical file: {relative}",
                           details=receipt)
        return receipt, path.read_bytes()

    def correct_proposal(self, proposal_id, actor, description, files):
        """Append a creator correction; the original proposal remains staged."""
        original = self._proposal_event(proposal_id)
        correction_id = uuid.uuid4().hex
        correction_dir = self.staging_dir / correction_id
        inventory = {}
        for relative, content in files.items():
            relative = _safe_relative(relative)
            data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
            destination = correction_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            inventory[relative] = {
                "sha256": _bytes_hash(data),
                "bytes": len(data),
            }
        event = self._append_event(
            "CREATOR_CORRECTION", actor=actor, description=description,
            details={
                "proposal_id": correction_id,
                "corrects_proposal_id": proposal_id,
                "original_event_id": original["id"],
                "files": inventory,
                "base": original["details"].get("base", {}),
                "decision": "accepted",
            })
        self._transition("STAGED")
        return correction_id, event

    def _proposal_event(self, proposal_id):
        for event in reversed(self.events()):
            if event["details"].get("proposal_id") == proposal_id and \
                    event["kind"] in ("AI_PROPOSAL", "CREATOR_CORRECTION"):
                return event
        raise BrokerError(f"no provenance event for proposal {proposal_id}")

    def commit(self, proposal_id, actor, creator_approved=False):
        """Commit a staged proposal only with provenance and creator approval.

        Silence is not approval. A missing provenance event, changed base,
        or integrity failure refuses the write.
        """
        if not creator_approved:
            self._append_event(
                "COMMIT_REFUSED", actor=actor,
                description="Canonical write refused: creator approval absent.",
                details={"proposal_id": proposal_id})
            raise BrokerError("creator approval required; silence grants no write")
        self._require_intact()
        event = self._proposal_event(proposal_id)
        files = event["details"].get("files", {})
        base = event["details"].get("base", {})
        if not files:
            raise BrokerError("proposal provenance has no files; commit refused")
        for relative, recorded_base in base.items():
            current = self.state["canonical_files"].get(relative)
            if current != recorded_base:
                raise BrokerError(
                    f"base changed since staging for {relative}; commit refused")
        self._transition("AWAITING_COMMIT")
        pending = {
            "proposal_id": proposal_id,
            "provenance_event_id": event["id"],
            "files": files,
            "base": base,
            "actor": actor,
            "created_at": _now(),
        }
        self.pending_path.write_text(
            json.dumps(pending, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        for relative in files:
            source = self.staging_dir / proposal_id / relative
            if not source.is_file() or _file_hash(source) != files[relative]["sha256"]:
                raise BrokerError(f"staged file missing or altered: {relative}")
            destination = self.canonical_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.name + ".custody-tmp")
            shutil.copy2(source, temporary)
            os.replace(temporary, destination)
            self.state["canonical_files"][relative] = files[relative]
        self._save_state()
        commit_event = self._append_event(
            "CANONICAL_COMMIT", actor=actor,
            description=f"Committed staged proposal {proposal_id}.",
            details={"proposal_id": proposal_id,
                     "provenance_event_id": event["id"],
                     "files": files})
        self.pending_path.unlink(missing_ok=True)
        self._transition("COMMITTED")
        return commit_event

    def _recover_pending_commit(self):
        if not self.pending_path.exists():
            return
        pending = json.loads(self.pending_path.read_text(encoding="utf-8"))
        files = pending.get("files", {})
        base = pending.get("base", {})
        all_proposed = True
        all_base = True
        for relative, proposed in files.items():
            path = self.canonical_dir / relative
            actual = None
            if path.is_file():
                actual = {"sha256": _file_hash(path),
                          "bytes": path.stat().st_size}
            if actual != proposed:
                all_proposed = False
            if actual != base.get(relative):
                all_base = False
        if all_proposed:
            for relative, proposed in files.items():
                self.state["canonical_files"][relative] = proposed
            self.state["status"] = "COMMITTED"
            self._save_state()
            self._append_event(
                "COMMIT_RECOVERED", actor="custody-broker",
                description="Recovered a completed canonical write after "
                            "interruption; no false commit was recorded.",
                details={"proposal_id": pending.get("proposal_id"),
                         "provenance_event_id": pending.get("provenance_event_id"),
                         "files": files})
        elif all_base:
            self._append_event(
                "COMMIT_ABORTED", actor="custody-broker",
                description="Recovered an interrupted commit before canonical "
                            "state changed.",
                details={"proposal_id": pending.get("proposal_id")})
        else:
            self._append_event(
                "COMMIT_CONFLICT", actor="custody-broker",
                description="Interrupted commit left canonical state neither "
                            "at base nor proposal; manual review required.",
                details={"proposal_id": pending.get("proposal_id")})
            self.state["status"] = "FAILED"
            self._save_state()
            raise BrokerError("interrupted commit conflict; project FAILED")
        self.pending_path.unlink(missing_ok=True)

    def set_permission(self, actor, permission, granted):
        if permission not in self.state["permissions"]:
            raise BrokerError(f"unknown permission: {permission}")
        self.state["permissions"][permission] = bool(granted)
        if permission == "external_disclosure" and granted:
            self.state["local_only"] = False
        self._save_state()
        return self._append_event(
            "PERMISSION_GRANTED" if granted else "PERMISSION_REVOKED",
            actor=actor,
            description=f"{permission} {'granted' if granted else 'revoked'}.",
            details={"permission": permission, "granted": bool(granted)})

    def disclose_external(self, actor, destination, description):
        """Record or refuse external disclosure. Local-only fails closed."""
        if self.state["local_only"] or \
                not self.state["permissions"]["external_disclosure"]:
            self._append_event(
                "DISCLOSURE_REFUSED", actor=actor,
                description="External disclosure refused by custody policy.",
                details={"destination": destination,
                         "payload": description,
                         "local_only": self.state["local_only"]})
            raise BrokerError("external disclosure not permitted")
        return self._append_event(
            "EXTERNAL_DISCLOSURE", actor=actor, description=description,
            details={"destination": destination,
                     "vendor_retention_verified": False})

    def revoke_all(self, actor):
        for permission in self.state["permissions"]:
            self.state["permissions"][permission] = False
        self.state["local_only"] = True
        self._save_state()
        event = self._append_event(
            "PERMISSIONS_REVOKED", actor=actor,
            description="All external permissions revoked; local-only restored.",
            details={})
        self._transition("REVOKED")
        return event

    # -- return -----------------------------------------------------------
    def build_return_packet(self, output_dir, actor):
        self._require_intact()
        output = Path(output_dir)
        if output.exists() and any(output.iterdir()):
            raise BrokerError(f"return packet destination is not empty: {output}")
        output.mkdir(parents=True, exist_ok=True)
        for relative in self.state["canonical_files"]:
            destination = output / "canonical" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.canonical_dir / relative, destination)
        shutil.copy2(self.ledger_path, output / "ledger.jsonl")
        shutil.copy2(self.state_path, output / "custody-state.json")
        unresolved = [
            event for event in self.events()
            if event["details"].get("decision") == "undecided"
            or event["kind"] in ("COMMIT_REFUSED", "DISCLOSURE_REFUSED",
                                 "INTEGRITY_FAILURE", "COMMIT_CONFLICT")
        ]
        lines = [
            f"# Return Packet — {self.state['title']}",
            "",
            f"- Creator: {self.state['creator']}",
            f"- Project ID: `{self.state['project_id']}`",
            f"- Local-only: {self.state['local_only']}",
            f"- Evaluator status: {self.state['evaluator_status']}",
            "",
            "## Canonical files",
            "",
        ]
        lines.extend(
            f"- `canonical/{relative}` — {item['bytes']} bytes — "
            f"`{item['sha256']}`"
            for relative, item in sorted(self.state["canonical_files"].items()))
        lines.extend(["", "## Unresolved and refused operations", ""])
        if unresolved:
            lines.extend(
                f"- {event['kind']}: {event['description']}"
                for event in unresolved)
        else:
            lines.append("- None recorded.")
        lines.extend([
            "",
            "Verification proves packet integrity and internal consistency. "
            "It does not prove truth, authorship, vendor deletion, or that "
            "nothing happened outside the mediated runtime.",
            "",
        ])
        (output / "RETURN.md").write_text("\n".join(lines), encoding="utf-8")
        ok, problems = verify_return_packet(output)
        if not ok:
            raise BrokerError("return packet verification failed: " +
                              "; ".join(problems))
        self._append_event(
            "RETURN_PACKET_BUILT", actor=actor,
            description="Return packet assembled and independently verified.",
            details={"packet": str(output)})
        if self.state["status"] in ("COMMITTED", "READY", "EXECUTING", "STAGED"):
            # RETURNED is reachable directly only from COMMITTED in the
            # strict machine; other states record the packet without
            # claiming the run completed.
            if self.state["status"] == "COMMITTED":
                self._transition("RETURNED")
        return output


def verify_return_packet(packet_dir):
    """Independent read-only packet verification."""
    packet = Path(packet_dir)
    problems = []
    state_path = packet / "custody-state.json"
    ledger_path = packet / "ledger.jsonl"
    if not state_path.is_file():
        return False, ["custody-state.json missing"]
    if not ledger_path.is_file():
        return False, ["ledger.jsonl missing"]
    state = json.loads(state_path.read_text(encoding="utf-8"))
    for relative, item in state.get("canonical_files", {}).items():
        path = packet / "canonical" / relative
        if not path.is_file():
            problems.append(f"{relative}: missing from packet")
        elif _file_hash(path) != item["sha256"] or \
                path.stat().st_size != item["bytes"]:
            problems.append(f"{relative}: packet hash mismatch")
    prev = GENESIS
    events = [json.loads(line) for line in
              ledger_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for index, event in enumerate(events, start=1):
        if event.get("sequence") != index:
            problems.append(f"event {index}: sequence mismatch")
        if event.get("prev_hash") != prev:
            problems.append(f"event {index}: prev_hash mismatch")
        expect = _hash({k: v for k, v in event.items() if k != "event_hash"})
        if event.get("event_hash") != expect:
            problems.append(f"event {index}: event_hash mismatch")
        prev = event.get("event_hash", prev)
    proposal_ids = {
        event["details"].get("proposal_id")
        for event in events
        if event["kind"] in ("AI_PROPOSAL", "CREATOR_CORRECTION")
    }
    for event in events:
        if event["kind"] in ("CANONICAL_COMMIT", "COMMIT_RECOVERED"):
            if event["details"].get("proposal_id") not in proposal_ids:
                problems.append(
                    f"commit event {event['sequence']}: provenance missing")
    return not problems, problems


def _read_files(paths):
    files = {}
    for raw in paths:
        source, separator, relative = raw.partition("=")
        if not separator:
            relative = Path(source).name
        files[relative] = Path(source).read_bytes()
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description="Minimal local custody broker.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init")
    p.add_argument("project")
    p.add_argument("--creator", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--allow-external", action="store_true")
    p.add_argument("--files", nargs="*", default=[])

    p = sub.add_parser("authorize")
    p.add_argument("project")
    p.add_argument("--actor", required=True)
    p.add_argument("--purpose", required=True)

    p = sub.add_parser("stage")
    p.add_argument("project")
    p.add_argument("--actor", required=True)
    p.add_argument("--description", required=True)
    p.add_argument("files", nargs="+")

    p = sub.add_parser("retrieve")
    p.add_argument("project")
    p.add_argument("--actor", required=True)
    p.add_argument("path")

    p = sub.add_parser("correct")
    p.add_argument("project")
    p.add_argument("proposal_id")
    p.add_argument("--actor", required=True)
    p.add_argument("--description", required=True)
    p.add_argument("files", nargs="+")

    p = sub.add_parser("commit")
    p.add_argument("project")
    p.add_argument("proposal_id")
    p.add_argument("--actor", required=True)
    p.add_argument("--creator-approved", action="store_true")

    p = sub.add_parser("verify")
    p.add_argument("project")

    p = sub.add_parser("return-packet")
    p.add_argument("project")
    p.add_argument("--actor", required=True)
    p.add_argument("--output-dir", required=True)

    p = sub.add_parser("verify-packet")
    p.add_argument("packet")

    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            broker = CustodyBroker.init(
                args.project, args.creator, args.title,
                files=_read_files(args.files),
                local_only=not args.allow_external)
            print(json.dumps(broker.state, indent=2))
        elif args.command == "verify-packet":
            ok, problems = verify_return_packet(args.packet)
            print("VERIFIED" if ok else "INVALID: " + "; ".join(problems))
            return 0 if ok else 1
        else:
            broker = CustodyBroker(args.project)
            if args.command == "authorize":
                print(json.dumps(broker.authorize_run(args.actor, args.purpose),
                                 indent=2))
            elif args.command == "stage":
                proposal_id, event = broker.stage_proposal(
                    args.actor, args.description, _read_files(args.files))
                print(json.dumps({"proposal_id": proposal_id, "event": event},
                                 indent=2))
            elif args.command == "retrieve":
                receipt, content = broker.retrieve(args.actor, args.path)
                print(json.dumps(receipt, indent=2))
                if content is not None:
                    sys.stdout.write(content.decode("utf-8", errors="replace"))
            elif args.command == "correct":
                correction_id, event = broker.correct_proposal(
                    args.proposal_id, args.actor, args.description,
                    _read_files(args.files))
                print(json.dumps({"proposal_id": correction_id, "event": event},
                                 indent=2))
            elif args.command == "commit":
                print(json.dumps(broker.commit(
                    args.proposal_id, args.actor,
                    creator_approved=args.creator_approved), indent=2))
            elif args.command == "verify":
                ok, problems = broker.verify()
                print("VERIFIED" if ok else "INVALID: " + "; ".join(problems))
                return 0 if ok else 1
            elif args.command == "return-packet":
                print(broker.build_return_packet(args.output_dir, args.actor))
    except BrokerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
