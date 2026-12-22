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
``ledger.jsonl``, mediates recoverable commits, appends creator corrections
without erasing the original proposal, and builds a return packet that a
separately implemented verifier can check.

Honest boundary: this library detects unauthorized canonical changes and
refuses to commit over them. Preventing a same-user process from writing
canonical files directly requires an OS sandbox, separate user, container,
or equivalent boundary outside this module. Material sent to a closed
vendor is disclosed; local-only mode therefore rejects external disclosure
unless the creator explicitly changes that permission.

Standard library only. Candidate implementation; evaluator seat OPEN.

"""

import argparse
import contextlib
import hashlib
import hmac
import json
import os
import shutil
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import creator_intention as intention_ledger
except ImportError:  # package-style import
    from tools import creator_intention as intention_ledger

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
    "STAGED": {"AWAITING_COMMIT", "EXECUTING", "FAILED", "REVOKED", "COMMITTED"},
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


def _state_hash(state):
    return _hash({k: v for k, v in state.items() if k != "state_hash"})


def _assert_no_symlinks(root, relative=None):
    root = Path(root)
    if root.is_symlink():
        raise BrokerError(f"symlink refused in custody path: {root}")
    current = root
    parts = Path(relative).parts if relative else ()
    for part in parts:
        current = current / part
        if current.is_symlink():
            raise BrokerError(f"symlink refused in custody path: {current}")
    if relative is None and root.exists():
        for path in root.rglob("*"):
            if path.is_symlink():
                raise BrokerError(f"symlink refused in custody path: {path}")


def _confined_path(root, relative):
    relative = _safe_relative(relative)
    _assert_no_symlinks(root, relative)
    root_resolved = Path(root).resolve()
    destination = (root_resolved / relative).resolve()
    if destination != root_resolved and root_resolved not in destination.parents:
        raise BrokerError(f"path escapes custody root: {relative}")
    return Path(root) / relative


def _write_exclusive(path, data):
    path = Path(path)
    if path.is_symlink() or path.exists():
        raise BrokerError(f"temporary path already exists or symlink: {path}")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise BrokerError("short write made no progress")
            view = view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)


def _locked(method):
    def wrapper(self, *args, **kwargs):
        with self._project_lock():
            self._reload_state()
            return method(self, *args, **kwargs)
    wrapper.__name__ = method.__name__
    return wrapper


class CustodyBroker:
    """One creator, one computer, one canonical project directory."""

    def __init__(self, project_dir):
        self.root = Path(project_dir)
        self.canonical_dir = self.root / "canonical"
        self.staging_dir = self.root / "staging"
        self.ledger_path = self.root / "ledger.jsonl"
        self.state_path = self.root / "custody-state.json"
        self.pending_path = self.root / "pending-commit.json"
        self.intention_path = self.root / "creator-intention.json"
        self.lock_path = self.root / ".custody.lock"
        if not self.state_path.is_file():
            raise BrokerError(f"no custody record at {self.root}")
        with self._project_lock():
            self._reload_state()
            self._reconcile_crash_state()
            self._recover_pending_commit()

    @classmethod
    def init(cls, project_dir, creator, title, files=None, local_only=True,
             intention=None):
        root = Path(project_dir)
        if root.is_symlink():
            raise BrokerError("symlinked project root refused")
        root.mkdir(parents=True, exist_ok=True)
        shell = cls.__new__(cls)
        shell.root = root
        shell.lock_path = root / ".custody.lock"
        with shell._project_lock():
            return cls._init_locked(root, creator, title, files, local_only,
                                    intention)

    @classmethod
    def _init_locked(cls, root, creator, title, files=None, local_only=True,
                     intention=None):
        if root.is_symlink():
            raise BrokerError("symlinked project root refused")
        existing = {entry.name for entry in root.iterdir()}
        if existing - {".custody.lock"}:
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
            "ledger_sequence": 0,
            "ledger_head": GENESIS,
        }
        state["state_hash"] = _state_hash(state)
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
        broker.intention_path = root / "creator-intention.json"
        broker.lock_path = root / ".custody.lock"
        broker._initializing = True
        broker.state = state
        if intention is not None:
            intention_ledger.create(broker.intention_path, state["creator"], intention)
        broker._append_event("CUSTODY_OPENED", actor=state["creator"],
                             description="Canonical project registered locally.",
                             details={
                                 "project_id": state["project_id"],
                                 "creator": state["creator"],
                                 "title": state["title"],
                                 "local_only": bool(local_only),
                                 "permissions": dict(state["permissions"]),
                                 "canonical_files": inventory,
                                 "status": state["status"],
                                 "evaluator_status": state["evaluator_status"],
                                 "created_at": state["created_at"],
                             })
        return broker

    # -- state and ledger -------------------------------------------------
    def _save_state(self):
        self.state["state_hash"] = _state_hash(self.state)
        data = (json.dumps(self.state, indent=2, sort_keys=True) + "\n").encode()
        temporary = self.state_path.with_name(
            f".custody-state-{uuid.uuid4().hex}.tmp")
        _write_exclusive(temporary, data)
        os.replace(temporary, self.state_path)
        try:
            dir_fd = os.open(self.root, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass

    @contextlib.contextmanager
    def _project_lock(self):
        self.root.mkdir(parents=True, exist_ok=True)
        if self.root.is_symlink() or self.lock_path.is_symlink():
            raise BrokerError("symlink refused in custody lock path")
        try:
            import fcntl
            fd = os.open(self.root, os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
        except ImportError:
            import msvcrt
            handle = self.lock_path.open("a+b")
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                handle.close()

    def _reload_state(self):
        self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        if self.state.get("schema") != SCHEMA:
            raise BrokerError("unsupported custody state schema")

    def _reconcile_crash_state(self):
        """Adopt ledger truth after crash between ledger append/state save."""
        try:
            events = self._events()
        except Exception:
            return
        if not events:
            return
        prev = GENESIS
        for index, event in enumerate(events, start=1):
            if not isinstance(event, dict) or event.get("sequence") != index or \
                    event.get("prev_hash") != prev or \
                    event.get("event_hash") != _hash(
                        {k: v for k, v in event.items() if k != "event_hash"}):
                return
            prev = event["event_hash"]
        changed = False
        seq = self.state.get("ledger_sequence", 0)
        if isinstance(seq, int) and 0 < seq < len(events) and \
                self.state.get("ledger_head") == events[seq - 1].get("event_hash"):
            self.state["ledger_sequence"] = len(events)
            self.state["ledger_head"] = events[-1]["event_hash"]
            changed = True
        derived = self._derived_state()
        if derived and self.state.get("ledger_head") == events[-1]["event_hash"]:
            # Ledger is authority for status after a transition crash; a
            # state-only status edit gains nothing by being adopted back.
            if self.state.get("status") != derived.get("status") and \
                    not str(derived.get("status", "")).startswith("INVALID:"):
                self.state["status"] = derived["status"]
                changed = True
            for field in ("permissions", "local_only"):
                if self.state.get(field) != derived.get(field):
                    self.state[field] = derived[field]
                    changed = True
        if changed:
            self._save_state()

    def _transition(self, target):
        current = self.state["status"]
        if target == current:
            return
        if target not in TRANSITIONS[current]:
            raise BrokerError(f"invalid state transition: {current} -> {target}")
        self.state["status"] = target
        self._save_state()
        self._append_event(
            "STATUS_TRANSITION", actor="custody-broker",
            description=f"Status transition {current} -> {target}.",
            details={"from": current, "to": target})

    def _events(self):
        if not self.ledger_path.exists():
            return []
        return [json.loads(line) for line in
                self.ledger_path.read_text(encoding="utf-8").splitlines()
                if line.strip()]

    @_locked
    def events(self):
        return self._events()

    def _append_event(self, kind, actor, description, details=None):
        events = self._events()
        if not events and not getattr(self, "_initializing", False):
            raise BrokerError(
                "empty ledger refused; ordinary append cannot re-anchor history")
        if events:
            if self.state.get("ledger_sequence") != len(events) or \
                    self.state.get("ledger_head") != events[-1].get("event_hash"):
                raise BrokerError(
                    "ledger checkpoint mismatch; append refused and original "
                    "checkpoint preserved")
            prev = GENESIS
            for index, existing in enumerate(events, start=1):
                if existing.get("sequence") != index or \
                        existing.get("prev_hash") != prev or \
                        existing.get("event_hash") != _hash(
                            {k: v for k, v in existing.items()
                             if k != "event_hash"}):
                    raise BrokerError(
                        "ledger chain invalid; append refused and original "
                        "checkpoint preserved")
                prev = existing["event_hash"]
        if self.state.get("state_hash") != _state_hash(self.state):
            raise BrokerError("custody state hash mismatch; append refused")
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
            handle.flush()
            os.fsync(handle.fileno())
        self.state["ledger_sequence"] = event["sequence"]
        self.state["ledger_head"] = event["event_hash"]
        self._save_state()
        return event

    def verify_ledger(self):
        problems = []
        prev = GENESIS
        events = self._events()
        if not events:
            problems.append("ledger is empty")
        for index, event in enumerate(events, start=1):
            if event.get("sequence") != index:
                problems.append(f"event {index}: sequence mismatch")
            if event.get("prev_hash") != prev:
                problems.append(f"event {index}: prev_hash mismatch")
            expect = _hash({k: v for k, v in event.items()
                            if k != "event_hash"})
            if event.get("event_hash") != expect:
                problems.append(f"event {index}: event_hash mismatch")
            prev = event.get("event_hash", prev)
        if events:
            if self.state.get("ledger_sequence") != len(events):
                problems.append("ledger checkpoint sequence mismatch")
            if self.state.get("ledger_head") != events[-1].get("event_hash"):
                problems.append("ledger checkpoint head mismatch")
        if self.state.get("state_hash") != _state_hash(self.state):
            problems.append("custody state hash mismatch")
        return not problems, problems

    def _derived_state(self):
        derived = None
        for event in self._events():
            details = event.get("details", {})
            if event["kind"] == "CUSTODY_OPENED":
                derived = {
                    "project_id": details.get("project_id"),
                    "creator": details.get("creator"),
                    "title": details.get("title"),
                    "local_only": details.get("local_only"),
                    "permissions": dict(details.get("permissions", {})),
                    "canonical_files": dict(details.get("canonical_files", {})),
                    "status": details.get("status", "READY"),
                    "evaluator_status": details.get("evaluator_status", "OPEN"),
                    "created_at": details.get("created_at"),
                    "creation_manifest_sha256": None,
                }
            elif derived is None:
                continue
            elif event["kind"] in ("PERMISSION_GRANTED", "PERMISSION_REVOKED"):
                permission = details.get("permission")
                granted = bool(details.get("granted"))
                if permission in derived["permissions"]:
                    derived["permissions"][permission] = granted
                if permission == "external_disclosure" and granted:
                    derived["local_only"] = False
            elif event["kind"] == "PERMISSIONS_REVOKED":
                derived["permissions"] = {
                    key: False for key in derived["permissions"]}
                derived["local_only"] = True
            elif event["kind"] == "CREATION_MANIFEST_ATTACHED":
                derived["creation_manifest_sha256"] = details.get(
                    "manifest_sha256")
            elif event["kind"] == "STATUS_TRANSITION":
                frm, to = details.get("from"), details.get("to")
                if frm != derived["status"] or to not in TRANSITIONS.get(frm, set()):
                    derived["status"] = f"INVALID:{frm}->{to}"
                else:
                    derived["status"] = to
            elif event["kind"] in ("CANONICAL_COMMIT", "COMMIT_RECOVERED"):
                for relative, item in details.get("files", {}).items():
                    derived["canonical_files"][relative] = item
        return derived

    def verify_state(self):
        problems = []
        derived = self._derived_state()
        if derived is None:
            return False, ["custody opening event missing"]
        for field in ("project_id", "creator", "title", "local_only",
                      "permissions", "canonical_files", "status",
                      "evaluator_status", "created_at"):
            if self.state.get(field) != derived.get(field):
                problems.append(f"custody state {field} does not match ledger")
        return not problems, problems

    def verify_canonical(self):
        problems = []
        recorded = self.state.get("canonical_files", {})
        actual = {}
        try:
            _assert_no_symlinks(self.canonical_dir)
        except BrokerError as exc:
            problems.append(str(exc))
        if self.canonical_dir.exists():
            for path in sorted(self.canonical_dir.rglob("*")):
                if path.is_symlink():
                    continue
                if path.is_file():
                    relative = path.relative_to(self.canonical_dir).as_posix()
                    data = path.read_bytes()
                    actual[relative] = {
                        "sha256": _bytes_hash(data),
                        "bytes": len(data),
                    }
        for relative in sorted(set(recorded) | set(actual)):
            if relative not in recorded:
                problems.append(f"{relative}: unrecorded canonical file")
            elif relative not in actual:
                problems.append(f"{relative}: canonical file missing")
            elif recorded[relative] != actual[relative]:
                problems.append(f"{relative}: canonical hash changed outside broker")
        return not problems, problems

    def _verify(self):
        ledger_ok, ledger_problems = self.verify_ledger()
        state_ok, state_problems = self.verify_state()
        canonical_ok, canonical_problems = self.verify_canonical()
        return (ledger_ok and state_ok and canonical_ok,
                ledger_problems + state_problems + canonical_problems)

    @_locked
    def verify(self):
        return self._verify()

    def _require_ledger_intact(self):
        ledger_ok, ledger_problems = self.verify_ledger()
        state_ok, state_problems = self.verify_state()
        if not (ledger_ok and state_ok):
            raise BrokerError(
                "custody verification failed: " +
                "; ".join(ledger_problems + state_problems))

    def _require_intact(self):
        ok, problems = self._verify()
        if not ok:
            raise BrokerError("custody verification failed: " + "; ".join(problems))

    # -- execution gates --------------------------------------------------
    @_locked
    def authorize_run(self, actor, purpose):
        self._require_intact()
        if self.state["status"] == "REVOKED":
            raise BrokerError("permissions revoked; run refused")
        self._transition("EXECUTING")
        return self._append_event(
            "RUN_AUTHORIZED", actor=actor,
            description=_require(purpose, "purpose"),
            details={"local_only": self.state["local_only"]})

    @_locked
    def stage_proposal(self, actor, description, files, intention=None):
        """Write model output to staging only. Canonical state is untouched."""
        self._require_intact()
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
            destination = _confined_path(self.root, f"staging/{proposal_id}/{relative}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            inventory[relative] = {
                "sha256": _bytes_hash(data),
                "bytes": len(data),
            }
            base[relative] = self.state["canonical_files"].get(relative)
        intention_proposal_id = None
        if self.intention_path.exists():
            if not isinstance(intention, dict):
                raise BrokerError("creator-intention metadata required for this project")
            try:
                intention_proposal_id = intention_ledger.propose(
                    self.intention_path, actor,
                    intention.get("proposal", description),
                    intention.get("preserves"), intention.get("changes"),
                    intention.get("losses"), intention.get("unresolved"),
                    intention.get("claims_equivalent", False),
                    intention.get("equivalence_basis", ""))
            except intention_ledger.IntentionError as exc:
                raise BrokerError(f"intention proposal refused: {exc}") from exc
        event = self._append_event(
            "AI_PROPOSAL", actor=actor, description=description,
            details={"proposal_id": proposal_id, "files": inventory,
                     "base": base, "decision": "undecided",
                     "intention_proposal_id": intention_proposal_id})
        self._transition("STAGED")
        return proposal_id, event

    @_locked
    def retrieve(self, actor, relative):
        """Return canonical content only with a receipt; misses stay misses."""
        self._require_ledger_intact()
        relative = _safe_relative(relative)
        recorded = self.state["canonical_files"].get(relative)
        try:
            path = _confined_path(self.root, f"canonical/{relative}")
        except BrokerError:
            path = self.canonical_dir / relative
            recorded = None
        if recorded is None or path.is_symlink() or not path.is_file():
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
        data = path.read_bytes()
        actual_hash = _bytes_hash(data)
        if actual_hash != recorded["sha256"] or len(data) != recorded["bytes"]:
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
        return receipt, data

    @_locked
    def correct_proposal(self, proposal_id, actor, description, files):
        """Append a creator correction; the original proposal remains staged."""
        self._require_intact()
        if actor != self.state["creator"]:
            raise BrokerError("creator correction actor does not match custody creator")
        original = self._proposal_event(proposal_id)
        correction_id = uuid.uuid4().hex
        correction_dir = self.staging_dir / correction_id
        inventory = {}
        for relative, content in files.items():
            relative = _safe_relative(relative)
            data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
            destination = _confined_path(self.root, f"staging/{correction_id}/{relative}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            inventory[relative] = {
                "sha256": _bytes_hash(data),
                "bytes": len(data),
            }
        intention_correction_event_id = None
        if self.intention_path.exists():
            try:
                corrected = intention_ledger.correct(
                    self.intention_path, actor, description, status="correction")
                intention_correction_event_id = corrected["events"][-1]["id"]
            except intention_ledger.IntentionError as exc:
                raise BrokerError(f"creator intention correction refused: {exc}") from exc
        event = self._append_event(
            "CREATOR_CORRECTION", actor=actor, description=description,
            details={
                "proposal_id": correction_id,
                "intention_correction_event_id": intention_correction_event_id,
                "corrects_proposal_id": proposal_id,
                "original_event_id": original["id"],
                "files": inventory,
                "base": original["details"].get("base", {}),
                "decision": "undecided",
            })
        self._transition("STAGED")
        return correction_id, event

    def _proposal_event(self, proposal_id):
        for event in reversed(self._events()):
            if event["details"].get("proposal_id") == proposal_id and \
                    event["kind"] in ("AI_PROPOSAL", "CREATOR_CORRECTION"):
                return event
        raise BrokerError(f"no provenance event for proposal {proposal_id}")

    @_locked
    def decide_intention(self, proposal_id, actor, decision, revised_text=None):
        """Record the creator's explicit intention decision for a staged proposal."""
        self._require_intact()
        event = self._proposal_event(proposal_id)
        intention_id = event["details"].get("intention_proposal_id")
        if not self.intention_path.exists() or not intention_id:
            raise BrokerError("proposal has no bound creator-intention record")
        try:
            intention_ledger.decide(self.intention_path, actor, intention_id,
                                    decision, revised_text)
        except intention_ledger.IntentionError as exc:
            raise BrokerError(f"intention decision refused: {exc}") from exc
        self._append_event("INTENTION_DECISION", actor=actor,
                           description=f"Creator intention decision: {decision}.",
                           details={"proposal_id": proposal_id,
                                    "intention_proposal_id": intention_id,
                                    "decision": decision})
        return decision

    def _require_intention_approved(self, proposal_id, event):
        if not self.intention_path.exists():
            return
        correction_event_id = event["details"].get("intention_correction_event_id")
        if correction_event_id:
            ledger = intention_ledger._load(self.intention_path)
            correction = next((e for e in ledger["events"]
                               if e.get("id") == correction_event_id and
                               e.get("kind") == "CREATOR_CORRECTION" and
                               e.get("actor") == self.state["creator"] and
                               "authorized_text" in e), None)
            if correction is None:
                raise BrokerError("creator intention correction missing or unauthorized")
            return
        intention_id = event["details"].get("intention_proposal_id")
        if not intention_id:
            raise BrokerError("canonical commit refused: no intention proposal bound")
        ok, problems = intention_ledger.verify(self.intention_path)
        if not ok:
            raise BrokerError("creator-intention ledger invalid: " + "; ".join(problems))
        decisions = [e for e in intention_ledger._load(self.intention_path)["events"]
                     if e.get("proposal_id") == intention_id and
                     e.get("kind") == "CREATOR_DECISION"]
        if not decisions or decisions[-1].get("decision") not in ("accepted", "revised"):
            raise BrokerError("canonical commit refused: explicit creator acceptance/revision of intention required")

    @_locked
    def issue_approval(self, proposal_id, actor, expires_minutes=15):
        """Issue a one-time approval token bound to exact proposal content.

        This prevents a caller-supplied Boolean, stale approval, or replay
        from authorizing a different commit. It does not authenticate a
        hostile same-user operator; that requires an OS/key boundary.
        """
        self._require_intact()
        if not isinstance(expires_minutes, int) or \
                not 1 <= expires_minutes <= 60:
            raise BrokerError("approval expiry must be 1-60 minutes")
        if actor != self.state["creator"]:
            raise BrokerError("approval actor does not match custody creator")
        event = self._proposal_event(proposal_id)
        self._require_intention_approved(proposal_id, event)
        files = event["details"].get("files", {})
        base = event["details"].get("base", {})
        if not files:
            raise BrokerError("proposal provenance has no files; approval refused")
        for relative, recorded_base in base.items():
            if self.state["canonical_files"].get(relative) != recorded_base:
                raise BrokerError(
                    f"base changed since staging for {relative}; approval refused")
            _confined_path(self.root, f"canonical/{relative}")
            staged = _confined_path(self.root, f"staging/{proposal_id}/{relative}")
            if staged.is_symlink() or not staged.is_file() or \
                    _bytes_hash(staged.read_bytes()) != files[relative]["sha256"]:
                raise BrokerError(f"staged file missing or altered: {relative}")
        token = uuid.uuid4().hex + uuid.uuid4().hex
        expires_at = (datetime.now(timezone.utc) +
                      timedelta(minutes=expires_minutes)).isoformat()
        self._append_event(
            "APPROVAL_ISSUED", actor=actor,
            description=f"One-time approval issued for proposal {proposal_id}.",
            details={
                "proposal_id": proposal_id,
                "provenance_event_id": event["id"],
                "files": files,
                "base": base,
                "token_hash": _bytes_hash(token.encode("utf-8")),
                "expires_at": expires_at,
            })
        return token

    def _approval_event(self, proposal_id, approval_token):
        if not approval_token:
            return None
        token_hash = _bytes_hash(str(approval_token).encode("utf-8"))
        used = {
            event["details"].get("approval_event_id")
            for event in self._events()
            if event["kind"] in ("CANONICAL_COMMIT", "COMMIT_RECOVERED")
        }
        for event in reversed(self._events()):
            details = event["details"]
            if event["kind"] != "APPROVAL_ISSUED":
                continue
            if details.get("proposal_id") != proposal_id:
                continue
            if not hmac.compare_digest(details.get("token_hash", ""), token_hash):
                continue
            if event["id"] in used:
                raise BrokerError("approval token already used")
            if datetime.fromisoformat(details["expires_at"]) < datetime.now(timezone.utc):
                raise BrokerError("approval token expired")
            return event
        return None

    @_locked
    def commit(self, proposal_id, actor, creator_approved=False,
               approval_token=None):
        """Commit only with provenance and a one-time approval token.

        ``creator_approved`` is retained only to refuse old Boolean-only
        calls explicitly; it no longer authorizes anything.
        """
        approval = self._approval_event(proposal_id, approval_token)
        if approval is None or actor != self.state["creator"]:
            self._append_event(
                "COMMIT_REFUSED", actor=actor,
                description="Canonical write refused: valid one-time creator "
                            "approval token absent.",
                details={"proposal_id": proposal_id,
                         "boolean_assertion_supplied": bool(creator_approved)})
            raise BrokerError(
                "valid one-time approval token required; Boolean assertion "
                "grants no write")
        self._require_intact()
        event = self._proposal_event(proposal_id)
        self._require_intention_approved(proposal_id, event)
        files = event["details"].get("files", {})
        base = event["details"].get("base", {})
        if approval["details"].get("provenance_event_id") != event["id"] or \
                approval["details"].get("files") != files or \
                approval["details"].get("base") != base:
            raise BrokerError("approval does not match exact proposal; commit refused")
        if not files:
            raise BrokerError("proposal provenance has no files; commit refused")
        staged_data = {}
        for relative, recorded_base in base.items():
            current = self.state["canonical_files"].get(relative)
            if current != recorded_base:
                raise BrokerError(
                    f"base changed since staging for {relative}; commit refused")
            _confined_path(self.root, f"canonical/{relative}")
            staged = _confined_path(self.root, f"staging/{proposal_id}/{relative}")
            if staged.is_symlink() or not staged.is_file():
                raise BrokerError(f"staged file missing or symlink: {relative}")
            data = staged.read_bytes()
            if _bytes_hash(data) != files[relative]["sha256"] or \
                    len(data) != files[relative]["bytes"]:
                raise BrokerError(f"staged file altered: {relative}")
            staged_data[relative] = data
        transaction_id = uuid.uuid4().hex
        pending = {
            "schema": "custody-pending-commit/1",
            "transaction_id": transaction_id,
            "proposal_id": proposal_id,
            "provenance_event_id": event["id"],
            "approval_event_id": approval["id"],
            "files": files,
            "base": base,
            "actor": actor,
            "created_at": _now(),
        }
        pending["pending_hash"] = _hash(pending)
        self.pending_path.write_text(
            json.dumps(pending, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        with self.pending_path.open("rb") as handle:
            os.fsync(handle.fileno())
        self._transition("AWAITING_COMMIT")
        for relative, data in staged_data.items():
            destination = _confined_path(self.root, f"canonical/{relative}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            _assert_no_symlinks(self.root, f"canonical/{relative}")
            temporary = destination.with_name(
                destination.name + f".custody-{transaction_id}.tmp")
            _write_exclusive(temporary, data)
            os.replace(temporary, destination)
            self.state["canonical_files"][relative] = files[relative]
        self._save_state()
        commit_event = self._append_event(
            "CANONICAL_COMMIT", actor=actor,
            description=f"Committed staged proposal {proposal_id}.",
            details={"proposal_id": proposal_id,
                     "provenance_event_id": event["id"],
                     "approval_event_id": approval["id"],
                     "transaction_id": transaction_id,
                     "files": files,
                     "base": base})
        self.pending_path.unlink(missing_ok=True)
        self._transition("COMMITTED")
        return commit_event

    def _recover_pending_commit(self):
        if not self.pending_path.exists():
            return
        try:
            pending = json.loads(self.pending_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise BrokerError(f"invalid pending commit record: {exc}") from exc
        files = pending.get("files")
        base = pending.get("base")
        proposal_id = pending.get("proposal_id")
        valid_hash = pending.get("pending_hash") == _hash(
            {k: v for k, v in pending.items() if k != "pending_hash"})
        try:
            event = self._proposal_event(proposal_id)
        except BrokerError:
            event = None
        approval = None
        for candidate in self._events():
            if candidate["id"] == pending.get("approval_event_id") and \
                    candidate["kind"] == "APPROVAL_ISSUED":
                approval = candidate
        invalid = (
            pending.get("schema") != "custody-pending-commit/1" or
            not valid_hash or not isinstance(files, dict) or not files or
            not isinstance(base, dict) or event is None or approval is None or
            pending.get("provenance_event_id") != event["id"] or
            files != event["details"].get("files") or
            base != event["details"].get("base") or
            approval["details"].get("proposal_id") != proposal_id or
            approval["details"].get("files") != files or
            approval["details"].get("base") != base or
            approval["details"].get("provenance_event_id") != event["id"] or
            approval.get("actor") != self.state.get("creator") or
            approval["details"].get("expires_at", "") <= _now() or
            pending.get("actor") != self.state.get("creator")
        )
        if invalid:
            previous = self.state.get("status")
            self.state["status"] = "FAILED"
            self._save_state()
            self._append_event(
                "COMMIT_CONFLICT", actor="custody-broker",
                description="Invalid pending commit refused; no provenance "
                            "was manufactured.",
                details={"proposal_id": proposal_id})
            self._append_event(
                "STATUS_TRANSITION", actor="custody-broker",
                description=f"Status transition {previous} -> FAILED.",
                details={"from": previous, "to": "FAILED"})
            raise BrokerError("invalid pending commit; project FAILED")
        finalized = [
            event for event in self._events()
            if event["kind"] in ("CANONICAL_COMMIT", "COMMIT_RECOVERED") and
            (event["details"].get("transaction_id") ==
             pending.get("transaction_id") or
             event["details"].get("approval_event_id") == approval["id"])
        ]
        if finalized:
            final = finalized[0]
            mismatch = (
                final["details"].get("proposal_id") != proposal_id or
                final["details"].get("files") != files or
                final["details"].get("base") != base)
            if not mismatch:
                for relative, item in files.items():
                    try:
                        path = _confined_path(self.root, f"canonical/{relative}")
                        data = path.read_bytes()
                        mismatch = mismatch or _bytes_hash(data) != item["sha256"]
                    except Exception:
                        mismatch = True
            if mismatch:
                raise BrokerError(
                    "recovery reconciliation conflict; pending record preserved")
            previous = self.state.get("status")
            self.state["status"] = "COMMITTED"
            self._save_state()
            if previous != "COMMITTED":
                self._append_event(
                    "STATUS_TRANSITION", actor="custody-broker",
                    description=f"Status transition {previous} -> COMMITTED.",
                    details={"from": previous, "to": "COMMITTED"})
            self.pending_path.unlink(missing_ok=True)
            return
        actuals = {}
        for relative in files:
            try:
                path = _confined_path(self.root, f"canonical/{relative}")
            except BrokerError:
                path = None
            if path is None or path.is_symlink() or not path.is_file():
                actuals[relative] = None
            else:
                data = path.read_bytes()
                actuals[relative] = {"sha256": _bytes_hash(data),
                                     "bytes": len(data)}
        all_proposed = all(actuals[r] == files[r] for r in files)
        all_base = all(actuals[r] == base.get(r) for r in files)
        unknown = [r for r in files
                   if actuals[r] != files[r] and actuals[r] != base.get(r)]
        if unknown:
            previous = self.state.get("status")
            self.state["status"] = "FAILED"
            self._save_state()
            self._append_event(
                "COMMIT_CONFLICT", actor="custody-broker",
                description="Recovery refused unknown canonical content; "
                            "third-party bytes preserved.",
                details={"proposal_id": proposal_id, "unknown_files": unknown})
            self._append_event(
                "STATUS_TRANSITION", actor="custody-broker",
                description=f"Status transition {previous} -> FAILED.",
                details={"from": previous, "to": "FAILED"})
            raise BrokerError(
                "recovery conflict: unknown canonical content preserved")
        if all_base and not all_proposed:
            previous = self.state.get("status")
            self.state["status"] = "STAGED"
            self._save_state()
            self._append_event(
                "COMMIT_ABORTED", actor="custody-broker",
                description="Recovered an interrupted commit before canonical "
                            "state changed.",
                details={"proposal_id": proposal_id,
                         "approval_event_id": approval["id"]})
            if previous != "STAGED":
                self._append_event(
                    "STATUS_TRANSITION", actor="custody-broker",
                    description=f"Status transition {previous} -> STAGED.",
                    details={"from": previous, "to": "STAGED"})
            self.pending_path.unlink(missing_ok=True)
            return
        # Partial or complete approved transaction: roll forward from exact
        # staged bytes after revalidating confinement and hashes.
        for relative in files:
            staged = _confined_path(self.root, f"staging/{proposal_id}/{relative}")
            if staged.is_symlink() or not staged.is_file():
                raise BrokerError(f"staged recovery file missing: {relative}")
            data = staged.read_bytes()
            if _bytes_hash(data) != files[relative]["sha256"]:
                raise BrokerError(f"staged recovery file altered: {relative}")
            destination = _confined_path(self.root, f"canonical/{relative}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            _assert_no_symlinks(self.root, f"canonical/{relative}")
            temporary = destination.with_name(
                destination.name + f".custody-recovery-{uuid.uuid4().hex}.tmp")
            _write_exclusive(temporary, data)
            os.replace(temporary, destination)
            self.state["canonical_files"][relative] = files[relative]
        previous = self.state.get("status")
        self.state["status"] = "COMMITTED"
        self._save_state()
        self._append_event(
            "COMMIT_RECOVERED", actor="custody-broker",
            description="Recovered approved canonical transaction by "
                        "roll-forward; provenance and approval revalidated.",
            details={"proposal_id": proposal_id,
                     "provenance_event_id": event["id"],
                     "approval_event_id": approval["id"],
                     "transaction_id": pending.get("transaction_id"),
                     "files": files,
                     "base": base})
        if previous != "COMMITTED":
            self._append_event(
                "STATUS_TRANSITION", actor="custody-broker",
                description=f"Status transition {previous} -> COMMITTED.",
                details={"from": previous, "to": "COMMITTED"})
        self.pending_path.unlink(missing_ok=True)

    @_locked
    def set_permission(self, actor, permission, granted):
        self._require_intact()
        if actor != self.state["creator"]:
            raise BrokerError("permission actor does not match custody creator")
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

    @_locked
    def disclose_external(self, actor, destination, description):
        """Record or refuse external disclosure. Local-only fails closed."""
        self._require_intact()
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

    @_locked
    def revoke_all(self, actor):
        self._require_intact()
        if actor != self.state["creator"]:
            raise BrokerError("revocation actor does not match custody creator")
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

    @_locked
    def attach_creation_manifest(self, manifest_path, actor):
        """Bind declaration/contribution manifest into broker custody."""
        self._require_intact()
        if actor != self.state["creator"]:
            raise BrokerError("manifest actor does not match custody creator")
        source = Path(manifest_path)
        if source.is_symlink() or not source.is_file():
            raise BrokerError("creation manifest missing or symlink")
        data = source.read_bytes()
        try:
            manifest = json.loads(data)
        except Exception as exc:
            raise BrokerError(f"creation manifest invalid JSON: {exc}") from exc
        if not isinstance(manifest, dict) or \
                manifest.get("schema") != "creation-custody/1" or \
                manifest.get("creator") != self.state["creator"] or \
                manifest.get("title") != self.state["title"] or \
                manifest.get("evaluator_status") != "OPEN" or \
                manifest.get("manifest_hash") != _hash(
                    {k: v for k, v in manifest.items()
                     if k != "manifest_hash"}):
            raise BrokerError("creation manifest identity/hash mismatch")
        events = manifest.get("events")
        if not isinstance(events, list) or not events:
            raise BrokerError("creation manifest event chain missing")
        prev = GENESIS
        for event in events:
            if not isinstance(event, dict) or event.get("prev_hash") != prev or \
                    event.get("event_hash") != _hash(
                        {k: v for k, v in event.items()
                         if k != "event_hash"}):
                raise BrokerError("creation manifest event chain invalid")
            prev = event["event_hash"]
        declared = {}
        files = manifest.get("files")
        if not isinstance(files, list):
            raise BrokerError("creation manifest inventory invalid")
        for item in files:
            if not isinstance(item, dict) or \
                    not isinstance(item.get("path"), str) or \
                    not isinstance(item.get("sha256"), str) or \
                    not isinstance(item.get("bytes"), int):
                raise BrokerError("creation manifest inventory invalid")
            relative = item["path"]
            if relative.startswith("canonical/"):
                relative = relative[len("canonical/"):]
            if relative in declared or Path(relative).is_absolute() or \
                    ".." in Path(relative).parts:
                raise BrokerError("creation manifest inventory invalid")
            declared[relative] = {"sha256": item["sha256"],
                                  "bytes": item["bytes"]}
        if declared != self.state["canonical_files"]:
            raise BrokerError(
                "creation manifest inventory does not match canonical files")
        destination = self.root / "creation-manifest.json"
        temporary = self.root / f".creation-manifest-{uuid.uuid4().hex}.tmp"
        _write_exclusive(temporary, data)
        os.replace(temporary, destination)
        return self._append_event(
            "CREATION_MANIFEST_ATTACHED", actor=actor,
            description="Creation declaration/contribution manifest bound to broker custody.",
            details={"manifest_id": manifest.get("id"),
                     "manifest_sha256": _bytes_hash(data),
                     "canonical_files": self.state["canonical_files"]})

    # -- return -----------------------------------------------------------
    @_locked
    def build_return_packet(self, output_dir, actor):
        self._require_intact()
        output = Path(output_dir)
        if output.exists() and any(output.iterdir()):
            raise BrokerError(f"return packet destination is not empty: {output}")
        output.mkdir(parents=True, exist_ok=True)
        for relative in self.state["canonical_files"]:
            source = _confined_path(self.root, f"canonical/{relative}")
            if source.is_symlink():
                raise BrokerError(f"canonical symlink refused: {relative}")
            destination = output / "canonical" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read_bytes())
        declaration = self.root / "creation-manifest.json"
        attached = self._derived_state().get("creation_manifest_sha256")
        if attached:
            if declaration.is_symlink() or not declaration.is_file() or \
                    _bytes_hash(declaration.read_bytes()) != attached:
                raise BrokerError(
                    "attached creation manifest missing or substituted")
            shutil.copy2(declaration, output / "creation-manifest.json")
        elif declaration.is_file() and not declaration.is_symlink():
            raise BrokerError(
                "unattached creation manifest present; attach it first")
        shutil.copy2(self.ledger_path, output / "ledger.jsonl")
        shutil.copy2(self.state_path, output / "custody-state.json")
        unresolved = [
            event for event in self._events()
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
        manifest_files = {}
        for path in sorted(output.rglob("*")):
            if path.is_file():
                relative = path.relative_to(output).as_posix()
                data = path.read_bytes()
                manifest_files[relative] = {
                    "sha256": _bytes_hash(data), "bytes": len(data)}
        manifest = {
            "schema": "creation-custody-packet/1",
            "project_id": self.state["project_id"],
            "ledger_sequence": self.state["ledger_sequence"],
            "ledger_head": self.state["ledger_head"],
            "files": manifest_files,
            "evaluator_status": "OPEN",
        }
        (output / "packet-manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        manifest_hash = _bytes_hash(
            (output / "packet-manifest.json").read_bytes())
        final_event = self._append_event(
            "RETURN_PACKET_BUILT", actor=actor,
            description="Return packet assembled; manifest commitment recorded.",
            details={"packet": str(output),
                     "manifest_sha256": manifest_hash,
                     "snapshot_ledger_sequence": manifest["ledger_sequence"],
                     "snapshot_ledger_head": manifest["ledger_head"]})
        receipt = {
            "schema": "creation-custody-finalization-receipt/1",
            "manifest_sha256": manifest_hash,
            "snapshot_ledger_sequence": manifest["ledger_sequence"],
            "snapshot_ledger_head": manifest["ledger_head"],
            "finalization_event": final_event,
            "evaluator_status": self.state["evaluator_status"],
        }
        (output / "finalization-receipt.json").write_text(
            json.dumps(receipt, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        ok, problems = verify_return_packet(output)
        if not ok:
            raise BrokerError("return packet verification failed: " +
                              "; ".join(problems))
        if self.state["status"] in ("COMMITTED", "READY", "EXECUTING", "STAGED"):
            # RETURNED is reachable directly only from COMMITTED in the
            # strict machine; other states record the packet without
            # claiming the run completed.
            if self.state["status"] == "COMMITTED":
                self._transition("RETURNED")
        return output


def verify_return_packet(packet_dir):
    """Delegate to separately implemented verifier module."""
    try:
        from custody_verifier import verify_return_packet as _verify
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from custody_verifier import verify_return_packet as _verify
    return _verify(packet_dir)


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

    p = sub.add_parser("approve")
    p.add_argument("project")
    p.add_argument("proposal_id")
    p.add_argument("--actor", required=True)

    p = sub.add_parser("commit")
    p.add_argument("project")
    p.add_argument("proposal_id")
    p.add_argument("--actor", required=True)
    p.add_argument("--approval-token", required=True)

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
            elif args.command == "approve":
                print(broker.issue_approval(args.proposal_id, args.actor))
            elif args.command == "commit":
                print(json.dumps(broker.commit(
                    args.proposal_id, args.actor,
                    approval_token=args.approval_token), indent=2))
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
