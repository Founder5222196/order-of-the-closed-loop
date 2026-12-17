"""Prediction lock: the operative instrument declared 2026-12-16.

A claim is locked before the event, preserved unedited and hashed,
graded by the event, and a correction counts only when appended with
an observable change. The evaluator seat remains open: this module
records and verifies; it does not certify truth. A hash proves record
integrity, not correctness of the claim.

Independent validation pending. Certified rc.4 unchanged.
"""
import hashlib
import json
from pathlib import Path


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def lock_prediction(path, claim, falsification, deadline):
    """Write a locked prediction. Refuses to overwrite an existing lock."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"lock already exists, refusing to overwrite: {path}")
    record = {
        "claim": claim,
        "falsification": falsification,
        "deadline": deadline,
        "corrections": [],
    }
    body = json.dumps(record, sort_keys=True).encode()
    record["sha256"] = _digest(body)
    path.write_text(json.dumps(record, indent=2, sort_keys=True))
    return record["sha256"]


def verify_lock(path):
    """Return True iff the locked claim/falsification/deadline are unaltered."""
    record = json.loads(Path(path).read_text())
    stored = record.pop("sha256", None)
    corrections = record.pop("corrections", [])
    body = json.dumps({**record, "corrections": []}, sort_keys=True).encode()
    # Corrections are append-only and excluded from the original digest;
    # each correction carries its own digest chained to the original.
    if _digest(body) != stored:
        return False
    prev = stored
    for correction in corrections:
        expected = _digest((prev + correction["observable_change"]).encode())
        if correction.get("chain") != expected:
            return False
        prev = expected
    return True


def append_correction(path, observable_change):
    """Append a correction. Requires a stated observable change.

    A correction without an observable change is acknowledgment, not
    revision, and is refused.
    """
    if not observable_change or not observable_change.strip():
        raise ValueError("correction requires an observable change")
    path = Path(path)
    record = json.loads(path.read_text())
    if not verify_lock(path):
        raise ValueError("lock failed verification; refusing to append")
    prev = record["sha256"]
    for correction in record["corrections"]:
        prev = correction["chain"]
    chain = _digest((prev + observable_change).encode())
    record["corrections"].append(
        {"observable_change": observable_change, "chain": chain}
    )
    path.write_text(json.dumps(record, indent=2, sort_keys=True))
    return chain
