#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
#
"""Creation custody manifests and return packets.

The Order of the Closed Loop. A stateless model wrapped in stored state can
perform continuity well enough to elicit a creator's work, corrections, and
judgment. This tool keeps the other side of that exchange explicit: who the
creator is, what use was permitted, what use was prohibited, which files
constitute the creation, who contributed what, and what must travel back to
the creator for the work to continue elsewhere.

The manifest is append-only at the event level and hash-chained. File hashes
detect silent alteration; they do not prove authorship, ownership, truth, or
legal rights. Nothing here certifies custody. Evaluator seat OPEN.

Standard library only.
"""

import argparse
import hashlib
import json
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "creation-custody/1"
GENESIS = "0" * 64
CONTRIBUTION_KINDS = (
    "creator-material",
    "creator-correction",
    "ai-proposal",
    "ai-execution",
    "external-source",
    "unknown",
)
DECISIONS = ("accepted", "rejected", "revised", "undecided")


class CustodyError(Exception):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat()


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def _hash(obj):
    return hashlib.sha256(_canonical(obj).encode("utf-8")).hexdigest()


def _file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require(value, name):
    if not value or not str(value).strip():
        raise CustodyError(f"{name} is required and must not be empty")
    return str(value).strip()


def _inventory(paths, base):
    base = Path(base).resolve()
    seen = set()
    inventory = []
    for raw in paths:
        path = Path(raw)
        if not path.is_absolute():
            path = base / path
        path = path.resolve()
        if not path.is_file():
            raise CustodyError(f"creation file does not exist: {raw}")
        try:
            relative = path.relative_to(base).as_posix()
        except ValueError as exc:
            raise CustodyError(
                f"creation file must live under the custody base: {raw}") from exc
        if relative in seen:
            raise CustodyError(f"duplicate creation file: {relative}")
        seen.add(relative)
        inventory.append({
            "path": relative,
            "sha256": _file_hash(path),
            "bytes": path.stat().st_size,
        })
    if not inventory:
        raise CustodyError("at least one creation file is required")
    return sorted(inventory, key=lambda item: item["path"])


def _seal(manifest):
    manifest = dict(manifest)
    manifest.pop("manifest_hash", None)
    manifest["manifest_hash"] = _hash(manifest)
    return manifest


def _write_manifest(path, manifest):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_seal(manifest), indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def load_manifest(path):
    path = Path(path)
    if not path.is_file():
        raise CustodyError(f"manifest does not exist: {path}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CustodyError(f"manifest is not valid JSON: {path}") from exc
    if manifest.get("schema") != SCHEMA:
        raise CustodyError(f"unsupported manifest schema: {manifest.get('schema')}")
    stored = manifest.get("manifest_hash")
    expect = _hash({k: v for k, v in manifest.items() if k != "manifest_hash"})
    if stored != expect:
        raise CustodyError("manifest_hash mismatch; refusing to trust the record")
    return manifest


def create_manifest(output, creator, title, intent, permitted_use,
                    prohibited_use, state_architecture, files, base="."):
    """Create a custody manifest. Refuses to overwrite an existing record."""
    output = Path(output)
    if output.exists():
        raise CustodyError(f"manifest already exists, refusing to overwrite: {output}")
    manifest = {
        "schema": SCHEMA,
        "id": uuid.uuid4().hex,
        "created_at": _now(),
        "creator": _require(creator, "creator"),
        "title": _require(title, "title"),
        "intent": _require(intent, "intent"),
        "permitted_use": _require(permitted_use, "permitted_use"),
        "prohibited_use": _require(prohibited_use, "prohibited_use"),
        "state_architecture": _require(state_architecture, "state_architecture"),
        "evaluator_status": "OPEN",
        "files": _inventory(files, base),
        "events": [],
    }
    manifest["events"].append(_event(manifest, {
        "kind": "custody-opened",
        "actor": manifest["creator"],
        "description": "Creation entered AI custody under the declared use.",
        "decision": "undecided",
        "affected_files": [item["path"] for item in manifest["files"]],
    }))
    return _write_manifest(output, manifest)


def _event(manifest, fields):
    events = manifest.get("events", [])
    prev = events[-1]["event_hash"] if events else GENESIS
    event = {
        "id": uuid.uuid4().hex,
        "created_at": _now(),
        "prev_hash": prev,
        **fields,
    }
    event["event_hash"] = _hash(event)
    return event


def add_contribution(manifest_path, actor, kind, description, decision,
                     affected_files=None, base="."):
    """Append contribution provenance and refresh the file inventory.

    Refreshing inventory records the current creation. It does not erase the
    prior event chain, and it does not convert an AI proposal into creator
    material. The decision field preserves that distinction.
    """
    if kind not in CONTRIBUTION_KINDS:
        raise CustodyError(f"kind must be one of {CONTRIBUTION_KINDS}")
    if decision not in DECISIONS:
        raise CustodyError(f"decision must be one of {DECISIONS}")
    manifest = load_manifest(manifest_path)
    affected = list(affected_files or [])
    if affected:
        manifest["files"] = _inventory(affected, base)
        affected_paths = [item["path"] for item in manifest["files"]]
    else:
        affected_paths = [item["path"] for item in manifest["files"]]
    manifest["events"].append(_event(manifest, {
        "kind": kind,
        "actor": _require(actor, "actor"),
        "description": _require(description, "description"),
        "decision": decision,
        "affected_files": affected_paths,
    }))
    return _write_manifest(manifest_path, manifest)


def verify_manifest(manifest_path, base="."):
    """Return (ok, problems) for manifest, event chain, and current files."""
    problems = []
    try:
        manifest = load_manifest(manifest_path)
    except CustodyError as exc:
        return False, [str(exc)]

    prev = GENESIS
    for index, event in enumerate(manifest.get("events", [])):
        if event.get("prev_hash") != prev:
            problems.append(f"event {index}: prev_hash mismatch")
        expect = _hash({k: v for k, v in event.items() if k != "event_hash"})
        if event.get("event_hash") != expect:
            problems.append(f"event {index}: event_hash mismatch")
        prev = event.get("event_hash", prev)

    base = Path(base).resolve()
    for item in manifest.get("files", []):
        path = (base / item["path"]).resolve()
        try:
            path.relative_to(base)
        except ValueError:
            problems.append(f"{item['path']}: escapes custody base")
            continue
        if not path.is_file():
            problems.append(f"{item['path']}: missing")
            continue
        if path.stat().st_size != item["bytes"]:
            problems.append(f"{item['path']}: byte count changed")
        if _file_hash(path) != item["sha256"]:
            problems.append(f"{item['path']}: sha256 changed")
    return not problems, problems


def build_return_packet(manifest_path, output_dir, base="."):
    """Assemble the creator's return packet. Refuses a non-empty destination."""
    ok, problems = verify_manifest(manifest_path, base=base)
    if not ok:
        raise CustodyError("custody verification failed: " + "; ".join(problems))
    manifest = load_manifest(manifest_path)
    output_dir = Path(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()):
        raise CustodyError(f"return packet destination is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    base = Path(base).resolve()
    for item in manifest["files"]:
        destination = output_dir / "creation" / item["path"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(base / item["path"], destination)

    shutil.copy2(manifest_path, output_dir / "creation-custody-manifest.json")
    unresolved = [
        event for event in manifest["events"]
        if event.get("decision") == "undecided"
    ]
    lines = [
        f"# Return Packet — {manifest['title']}",
        "",
        f"- Creator: {manifest['creator']}",
        f"- Intent: {manifest['intent']}",
        f"- Permitted use: {manifest['permitted_use']}",
        f"- Prohibited use: {manifest['prohibited_use']}",
        f"- State architecture: {manifest['state_architecture']}",
        f"- Evaluator status: {manifest['evaluator_status']}",
        f"- Manifest hash: `{manifest['manifest_hash']}`",
        "",
        "## Creation files",
        "",
    ]
    lines.extend(
        f"- `creation/{item['path']}` — {item['bytes']} bytes — "
        f"`{item['sha256']}`"
        for item in manifest["files"]
    )
    lines.extend(["", "## Contribution provenance", ""])
    for event in manifest["events"]:
        lines.append(
            f"- {event['created_at']} — {event['actor']} — {event['kind']} — "
            f"{event['decision']}: {event['description']}"
        )
    lines.extend(["", "## Unresolved", ""])
    if unresolved:
        lines.extend(f"- {event['description']}" for event in unresolved)
    else:
        lines.append("- No undecided contribution events are recorded.")
    lines.extend([
        "",
        "This packet returns the creation and its provenance. It does not "
        "certify authorship, ownership, truth, deletion of outside copies, "
        "or custody by any AI operator.",
        "",
    ])
    (output_dir / "RETURN.md").write_text("\n".join(lines), encoding="utf-8")
    return output_dir


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Creation custody manifests and return packets.")
    parser.add_argument("--base", default=".",
                        help="directory creation file paths are relative to")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="open a custody manifest")
    p.add_argument("--output", required=True)
    p.add_argument("--creator", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--intent", required=True)
    p.add_argument("--permitted-use", required=True)
    p.add_argument("--prohibited-use", required=True)
    p.add_argument("--state-architecture", required=True)
    p.add_argument("files", nargs="+")

    p = sub.add_parser("add-contribution", help="append provenance")
    p.add_argument("manifest")
    p.add_argument("--actor", required=True)
    p.add_argument("--kind", required=True, choices=CONTRIBUTION_KINDS)
    p.add_argument("--description", required=True)
    p.add_argument("--decision", required=True, choices=DECISIONS)
    p.add_argument("--files", nargs="*", default=None,
                   help="current creation files; refreshes inventory")

    p = sub.add_parser("verify", help="verify manifest, chain, and files")
    p.add_argument("manifest")

    p = sub.add_parser("return-packet", help="assemble the creator return packet")
    p.add_argument("manifest")
    p.add_argument("--output-dir", required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            manifest = create_manifest(
                args.output, args.creator, args.title, args.intent,
                args.permitted_use, args.prohibited_use,
                args.state_architecture, args.files, base=args.base)
            print(json.dumps(manifest, indent=2))
        elif args.command == "add-contribution":
            manifest = add_contribution(
                args.manifest, args.actor, args.kind, args.description,
                args.decision, affected_files=args.files, base=args.base)
            print(json.dumps(manifest["events"][-1], indent=2))
        elif args.command == "verify":
            ok, problems = verify_manifest(args.manifest, base=args.base)
            if ok:
                print("OK: custody manifest, event chain, and files intact")
            else:
                for problem in problems:
                    print("FAIL:", problem)
                return 1
        elif args.command == "return-packet":
            packet = build_return_packet(
                args.manifest, args.output_dir, base=args.base)
            print(packet)
    except CustodyError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
