#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
#
"""Separately implemented read-only verifier for Creation Custody packets.

This module deliberately does not import the custody broker. It verifies
packet completeness, state/ledger binding, derived permissions and canonical
inventory, exact proposal/commit/approval relationships, and rejection of
extra or substituted files.

It cannot establish that a hostile operator did not replace the entire
packet and ledger together, that events outside the broker were recorded, or
that a vendor deleted disclosed material. Those require an external
checkpoint, OS boundary, or institutional evidence.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

GENESIS = "0" * 64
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


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def _hash(obj):
    return hashlib.sha256(_canonical(obj).encode("utf-8")).hexdigest()


def _inventory(path):
    data = path.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def verify_return_packet(packet_dir):
    packet = Path(packet_dir)
    problems = []
    if packet.is_symlink():
        return False, ["packet directory is a symlink"]
    required = {"custody-state.json", "ledger.jsonl", "RETURN.md",
                "packet-manifest.json", "finalization-receipt.json"}
    actual_files = set()
    if packet.exists():
        for path in packet.rglob("*"):
            if path.is_symlink():
                problems.append(
                    f"{path.relative_to(packet).as_posix()}: symlink refused")
            elif path.is_file():
                actual_files.add(path.relative_to(packet).as_posix())
    for name in sorted(required - actual_files):
        problems.append(f"{name} missing")
    if problems and required - actual_files:
        return False, problems

    try:
        state = json.loads((packet / "custody-state.json").read_text(
            encoding="utf-8"))
        manifest = json.loads((packet / "packet-manifest.json").read_text(
            encoding="utf-8"))
        receipt = json.loads((packet / "finalization-receipt.json").read_text(
            encoding="utf-8"))
        events = [json.loads(line) for line in
                  (packet / "ledger.jsonl").read_text(
                      encoding="utf-8").splitlines() if line.strip()]
    except Exception as exc:
        return False, problems + [f"invalid packet JSON: {exc}"]
    if not all(isinstance(x, dict) for x in (state, manifest, receipt)):
        return False, problems + ["packet metadata must be JSON objects"]
    if not isinstance(state.get("canonical_files", {}), dict) or \
            not isinstance(manifest.get("files"), dict):
        return False, problems + ["packet inventories must be JSON objects"]
    if not isinstance(receipt.get("finalization_event"), dict) or \
            not isinstance(receipt["finalization_event"].get("details", {}), dict):
        return False, problems + ["finalization event must be an object"]

    expected_files = set(required)
    if "creation-manifest.json" in actual_files:
        expected_files.add("creation-manifest.json")
    for relative in state.get("canonical_files", {}):
        if Path(relative).is_absolute() or ".." in Path(relative).parts:
            problems.append(f"{relative}: unsafe canonical path")
        expected_files.add(f"canonical/{relative}")
    for relative in sorted(actual_files - expected_files):
        problems.append(f"{relative}: unlisted extra packet file")
    for relative in sorted(expected_files - actual_files):
        problems.append(f"{relative}: missing from packet")

    if manifest.get("schema") != "creation-custody-packet/1":
        problems.append("packet manifest schema mismatch")
    if manifest.get("project_id") != state.get("project_id"):
        problems.append("packet manifest project_id mismatch")
    if manifest.get("evaluator_status") != state.get("evaluator_status"):
        problems.append("packet manifest evaluator_status mismatch")
    manifest_files = manifest.get("files", {})
    if set(manifest_files) != actual_files - {
            "packet-manifest.json", "finalization-receipt.json"}:
        problems.append("packet manifest file set mismatch")
    for relative, item in manifest_files.items():
        path = packet / relative
        if path.is_file() and not path.is_symlink() and \
                _inventory(path) != item:
            problems.append(f"{relative}: packet manifest hash mismatch")

    if state.get("state_hash") != _hash(
            {k: v for k, v in state.items() if k != "state_hash"}):
        problems.append("custody state hash mismatch")
    if not events:
        problems.append("ledger is empty")
    prev = GENESIS
    for index, event in enumerate(events, start=1):
        if not isinstance(event, dict) or not isinstance(event.get("details", {}), dict):
            problems.append(f"event {index}: malformed event object")
            continue
        if event.get("sequence") != index:
            problems.append(f"event {index}: sequence mismatch")
        if event.get("prev_hash") != prev:
            problems.append(f"event {index}: prev_hash mismatch")
        if event.get("event_hash") != _hash(
                {k: v for k, v in event.items() if k != "event_hash"}):
            problems.append(f"event {index}: event_hash mismatch")
        prev = event.get("event_hash", prev)
    if events:
        if state.get("ledger_sequence") != len(events):
            problems.append("ledger checkpoint sequence mismatch")
        last_event = events[-1] if isinstance(events[-1], dict) else {}
        if state.get("ledger_head") != last_event.get("event_hash"):
            problems.append("ledger checkpoint head mismatch")
        if manifest.get("ledger_sequence") != len(events):
            problems.append("packet manifest ledger sequence mismatch")
        if manifest.get("ledger_head") != events[-1].get("event_hash"):
            problems.append("packet manifest ledger head mismatch")

    manifest_hash = hashlib.sha256(
        (packet / "packet-manifest.json").read_bytes()).hexdigest()
    final_event = receipt.get("finalization_event", {})
    if receipt.get("schema") != "creation-custody-finalization-receipt/1":
        problems.append("finalization receipt schema mismatch")
    if receipt.get("manifest_sha256") != manifest_hash:
        problems.append("finalization receipt manifest hash mismatch")
    if receipt.get("snapshot_ledger_head") != manifest.get("ledger_head") or \
            receipt.get("snapshot_ledger_sequence") != manifest.get("ledger_sequence"):
        problems.append("finalization receipt snapshot mismatch")
    if receipt.get("evaluator_status") != state.get("evaluator_status"):
        problems.append("finalization receipt evaluator_status mismatch")
    if final_event.get("kind") != "RETURN_PACKET_BUILT" or \
            final_event.get("prev_hash") != manifest.get("ledger_head") or \
            not isinstance(manifest.get("ledger_sequence"), int) or \
            final_event.get("sequence") != manifest.get("ledger_sequence", 0) + 1 or \
            final_event.get("details", {}).get("manifest_sha256") != manifest_hash:
        problems.append("finalization event does not bind packet manifest")
    if final_event.get("event_hash") != _hash(
            {k: v for k, v in final_event.items() if k != "event_hash"}):
        problems.append("finalization event hash mismatch")

    events = [e for e in events if isinstance(e, dict) and
              isinstance(e.get("details", {}), dict)]
    derived = None
    proposals = {}
    consumed_approvals = set()
    approvals = {}
    for event in events:
        details = event.get("details", {})
        if event.get("kind") == "CUSTODY_OPENED":
            derived = {
                "project_id": details.get("project_id"),
                "creator": details.get("creator"),
                "title": details.get("title"),
                "local_only": details.get("local_only"),
                "permissions": dict(details["permissions"])
                if isinstance(details.get("permissions"), dict) else {},
                "canonical_files": dict(details["canonical_files"])
                if isinstance(details.get("canonical_files"), dict) else {},
                "status": details.get("status", "READY"),
                "evaluator_status": details.get("evaluator_status", "OPEN"),
                "created_at": details.get("created_at"),
                "creation_manifest_sha256": None,
            }
        elif derived is None:
            continue
        elif event.get("kind") in ("AI_PROPOSAL", "CREATOR_CORRECTION"):
            proposals[details.get("proposal_id")] = event
        elif event.get("kind") == "APPROVAL_ISSUED":
            approvals[event.get("id")] = event
        elif event.get("kind") in ("PERMISSION_GRANTED", "PERMISSION_REVOKED"):
            permission = details.get("permission")
            granted = bool(details.get("granted"))
            if permission in derived["permissions"]:
                derived["permissions"][permission] = granted
            if permission == "external_disclosure" and granted:
                derived["local_only"] = False
        elif event.get("kind") == "PERMISSIONS_REVOKED":
            derived["permissions"] = {
                key: False for key in derived["permissions"]}
            derived["local_only"] = True
        elif event.get("kind") == "CREATION_MANIFEST_ATTACHED":
            derived["creation_manifest_sha256"] = details.get("manifest_sha256")
        elif event.get("kind") == "STATUS_TRANSITION":
            frm, to = details.get("from"), details.get("to")
            if frm != derived["status"] or to not in TRANSITIONS.get(frm, set()):
                problems.append(
                    f"event {event.get('sequence')}: illegal status transition "
                    f"{frm} -> {to}")
                derived["status"] = f"INVALID:{frm}->{to}"
            else:
                derived["status"] = to
        elif event.get("kind") in ("CANONICAL_COMMIT", "COMMIT_RECOVERED"):
            proposal_id = details.get("proposal_id")
            proposal = proposals.get(proposal_id)
            approval = approvals.get(details.get("approval_event_id"))
            if proposal is None:
                problems.append(
                    f"commit event {event.get('sequence')}: provenance missing")
            else:
                if details.get("provenance_event_id") != proposal.get("id"):
                    problems.append(
                        f"commit event {event.get('sequence')}: "
                        "provenance event mismatch")
                if details.get("files") != proposal["details"].get("files"):
                    problems.append(
                        f"commit event {event.get('sequence')}: "
                        "proposal inventory mismatch")
                if details.get("base") != proposal["details"].get("base"):
                    problems.append(
                        f"commit event {event.get('sequence')}: base mismatch")
            if approval is None:
                problems.append(
                    f"commit event {event.get('sequence')}: approval missing")
            else:
                ad = approval.get("details", {})
                if details.get("approval_event_id") in consumed_approvals:
                    problems.append(
                        f"commit event {event.get('sequence')}: "
                        "approval already consumed")
                consumed_approvals.add(details.get("approval_event_id"))
                if approval.get("actor") != derived["creator"] or \
                        event.get("actor") not in (derived["creator"],
                                                   "custody-broker"):
                    problems.append(
                        f"commit event {event.get('sequence')}: "
                        "approval/commit actor mismatch")
                if event.get("created_at", "") > ad.get("expires_at", ""):
                    problems.append(
                        f"commit event {event.get('sequence')}: "
                        "approval expired")
                if ad.get("proposal_id") != proposal_id or \
                        ad.get("provenance_event_id") != details.get("provenance_event_id") or \
                        ad.get("files") != details.get("files") or \
                        ad.get("base") != details.get("base"):
                    problems.append(
                        f"commit event {event.get('sequence')}: "
                        "approval inventory mismatch")
            for relative, item in (details.get("files", {})
                                   if isinstance(details.get("files", {}), dict)
                                   else {}).items():
                derived["canonical_files"][relative] = item

    if derived is not None and derived.get("creation_manifest_sha256"):
        declaration = packet / "creation-manifest.json"
        if not declaration.is_file() or hashlib.sha256(
                declaration.read_bytes()).hexdigest() != \
                derived["creation_manifest_sha256"]:
            problems.append("creation manifest does not match attachment event")
        else:
            try:
                creation = json.loads(declaration.read_text(encoding="utf-8"))
            except Exception:
                creation = None
            if not isinstance(creation, dict) or \
                    creation.get("schema") != "creation-custody/1" or \
                    creation.get("creator") != derived.get("creator") or \
                    creation.get("title") != derived.get("title") or \
                    creation.get("evaluator_status") != "OPEN" or \
                    creation.get("manifest_hash") != _hash(
                        {k: v for k, v in creation.items()
                         if k != "manifest_hash"}):
                problems.append("creation manifest identity/hash mismatch")
            else:
                prev_creation = GENESIS
                creation_events = creation.get("events")
                if not isinstance(creation_events, list) or not creation_events:
                    problems.append("creation manifest event chain missing")
                else:
                    for creation_event in creation_events:
                        if not isinstance(creation_event, dict) or \
                                creation_event.get("prev_hash") != prev_creation or \
                                creation_event.get("event_hash") != _hash(
                                    {k: v for k, v in creation_event.items()
                                     if k != "event_hash"}):
                            problems.append(
                                "creation manifest event chain invalid")
                            break
                        prev_creation = creation_event["event_hash"]
                declared = {}
                creation_files = creation.get("files")
                if not isinstance(creation_files, list):
                    problems.append("creation manifest inventory invalid")
                else:
                    for item in creation_files:
                        if not isinstance(item, dict) or \
                                not isinstance(item.get("path"), str):
                            problems.append(
                                "creation manifest inventory invalid")
                            declared = None
                            break
                        relative = item["path"]
                        if relative.startswith("canonical/"):
                            relative = relative[len("canonical/"):]
                        declared[relative] = {
                            "sha256": item.get("sha256"),
                            "bytes": item.get("bytes")}
                    if declared is not None and \
                            declared != derived.get("canonical_files"):
                        problems.append(
                            "creation manifest inventory does not match "
                            "canonical files")
    if derived is None:
        problems.append("custody opening event missing")
    else:
        for field in ("project_id", "creator", "title", "local_only",
                      "permissions", "canonical_files", "status",
                      "evaluator_status", "created_at"):
            if state.get(field) != derived.get(field):
                problems.append(
                    f"custody state {field} does not match ledger")
        for relative, item in derived["canonical_files"].items():
            path = packet / "canonical" / relative
            if not path.is_file() or path.is_symlink():
                problems.append(f"{relative}: missing from packet")
            elif _inventory(path) != item:
                problems.append(f"{relative}: packet hash mismatch")
    return not problems, problems


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Verify a Creation Custody return packet.")
    parser.add_argument("packet")
    args = parser.parse_args(argv)
    ok, problems = verify_return_packet(args.packet)
    print("VERIFIED" if ok else "INVALID: " + "; ".join(problems))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
