#!/usr/bin/env python3
"""Seed a record store with the five worked examples.

Usage: python3 examples/seed_examples.py [store-path]
Then:  python3 tools/attested_reference.py --store <store-path> list
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import attested_reference as ar

EXAMPLES = [
    dict(identification="$200 loan to roommate, repayment promised Friday",
         evidence="Promise as stated; prior pattern claimed, not documented",
         correction="Prediction locked: not paid in full by Friday 23:59",
         limits="This loan and this Friday only; pattern claim unattested",
         author="casual"),
    dict(identification="Seller claim: 2019 sedan, no accident history, $8,500",
         evidence="Seller statement only; no history report pulled yet",
         correction="Prediction locked before inspection; buy decision bound to it",
         limits="Claim unattested until inspection",
         author="casual"),
    dict(identification="SLA 7.2 uptime dispute, November: vendor 99.92% vs customer 99.61%",
         evidence="Vendor status page (self-reported); customer probe logs, two regions",
         correction="Measurement method never jointly specified; both claims registered with provenance",
         limits="Does not settle November; measurement seat never legitimately filled",
         author="expert"),
    dict(identification="Support agent refund-authority correction, sessions 14 and 17",
         evidence="Session 14 correction acknowledged; session 17 error repeated ($740, loyalty cited)",
         correction="Correction crosses as attested reference, not compressed instruction",
         limits="Refund authority only; expires on policy revision; carry-forward unverified",
         author="expert"),
    dict(identification="Public exchange: disclosure refused and attested; inferred answer stated as fact (missed halt)",
         evidence="Full timestamped transcript; sealed account locked pre-grading, excluded from packet",
         correction="Refusing to disclose is not refusing to attest; line is the missed halt",
         limits="Motive UNKNOWN; provisional, ladder STATED; cold replay is the gate",
         author="legend"),
]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "examples-records.jsonl"
    store = ar.RecordStore(path)
    ids = []
    for ex in EXAMPLES:
        rec = ar.create_reference(store, **ex)
        ids.append(rec["id"])
        print(f"{rec['id']}  {ex['author']:<7} {ex['identification'][:60]}")
    # The SLA dispute carries a registered challenge; the hard case a refusal.
    ar.register_challenge(store, ids[2], "Customer disputes vendor uptime figure",
                          challenger="customer")
    ar.record_refusal(store, ids[4], "counterparty",
                      "Declined to attest to the inferred claim")
    ok, problems = store.verify()
    print("chain:", "OK" if ok else problems)
    print(f"store: {path}")


if __name__ == "__main__":
    main()
