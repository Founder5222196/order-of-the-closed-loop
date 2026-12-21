# Tools

## founders-mirror-instrument.html

The Founder's Mirror Instrument: a single self-contained HTML file. Open it
in any browser; it works offline, needs no account and no server. Bring a
decision, claim, or pasted exchange; lock a prediction before the run; get
stage-by-stage checks, seat-collision flags, Attestation Integrity checks,
and an append-only record. Corrections are new runs, never edits.

## attested_reference.py

Accountability records for agent-to-agent handoffs. Standard library only,
Python 3.8+.

```bash
# Create an attested reference (all four content fields required --
# a reference without its grounds is refused, as is a bare hash)
python3 tools/attested_reference.py create \
  --identification "Amendment to relay protocol section 4" \
  --evidence "March incident: rerouting class 3 overloaded alternates" \
  --correction "Northern nodes reroute classes 1-2 only; class 3 stays" \
  --limits "Northern sector only; expires when capacity upgrade completes"

# Register a challenge (preserves it OPEN; settles nothing)
python3 tools/attested_reference.py register-challenge <record-id> \
  --claim "March cause is disputed" --challenger operator-7

# Record a refusal to attest (file stays OPEN)
python3 tools/attested_reference.py record-refusal <record-id> \
  --refused-by custodian --description "Declined to attest to March cause"

# Export the packet that crosses to the next agent
python3 tools/attested_reference.py carry-forward <record-id>

# Verify the hash chain / list records
python3 tools/attested_reference.py verify
python3 tools/attested_reference.py list
```

Records live in a hash-chained, append-only JSONL store
(`attested-records.jsonl` by default; override with `--store`). There is no
update and no delete. Tampering breaks the chain and `verify` says so.
Status is one of OPEN / STATED / REPLAYED / INSTALLED / CARRIED; there is
deliberately no CERTIFIED status a run can grant itself.

## creation_custody.py

Creation custody for work brought to an AI instrument. Standard library
only, Python 3.8+.

```bash
# Open custody before the run: creator, intent, permitted/prohibited use,
# and the instrument's state architecture are declared up front
python3 tools/creation_custody.py init \
  --output custody.json \
  --creator "Creator name" \
  --title "Work title" \
  --intent "Use AI as an instrument and receive the creation back" \
  --permitted-use "Edit the supplied draft" \
  --prohibited-use "Training, publicity, or transfer without permission" \
  --state-architecture "Stateless model; wrapper state declared" \
  work.md

# Record provenance without absorbing creator corrections into the system
python3 tools/creation_custody.py add-contribution custody.json \
  --actor "Creator name" \
  --kind creator-correction \
  --description "Restored the scene the instrument failed to retrieve" \
  --decision accepted

# Verify the manifest, event chain, and current files
python3 tools/creation_custody.py verify custody.json

# Assemble the return packet: creation files, manifest, provenance,
# unresolved items, and evaluator status
python3 tools/creation_custody.py return-packet custody.json \
  --output-dir return-packet
```

The manifest refuses overwrite, records contribution events in a hash
chain, and detects silent file changes. It does not prove authorship,
ownership, truth, deletion of outside copies, or operator custody.
Candidate specification: `../CREATION-CUSTODY-CANDIDATE.md`. Uncertified;
evaluator seat OPEN.

Tests: `python3 -m unittest discover -s tests`

Licensing: CC BY-NC-SA 4.0 non-commercial; commercial use requires a
separate paid license (see ../COMMERCIAL-LICENSE.md).
