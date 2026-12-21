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

## custody_broker.py

Minimal local custody broker: the model may generate, but generation does
not become canonical state, continuity, disclosure, or completion without a
gate. Standard library only, Python 3.8+.

```bash
# Register canonical files locally; local-only is the default
python3 tools/custody_broker.py init project \
  --creator "Creator name" --title "Work title" \
  --files work.md=work.md

# Authorize a run, then stage model output outside canonical state
python3 tools/custody_broker.py authorize project \
  --actor "Creator name" --purpose "Edit the draft"
python3 tools/custody_broker.py stage project \
  --actor "AI instrument" --description "Proposed closing paragraph" \
  proposal.md=work.md

# Retrieval returns a receipt: FOUND, MISS, or CONFLICT
python3 tools/custody_broker.py retrieve project \
  --actor "AI instrument" work.md

# Issue one-time approval bound to exact proposal files/base, then commit.
# Boolean approval assertions authorize nothing; silence grants no write.
python3 tools/custody_broker.py approve project <proposal-id> \
  --actor "Creator name"
python3 tools/custody_broker.py commit project <proposal-id> \
  --actor "Creator name" --approval-token <token>

# Verify project integrity and assemble a separately checkable packet
python3 tools/custody_broker.py verify project
python3 tools/custody_broker.py return-packet project \
  --actor "Creator name" --output-dir return-packet
python3 tools/custody_verifier.py return-packet
```

Canonical files live in `project/canonical/`; proposals live in
`project/staging/<proposal-id>/`; events are hash-chained in
`project/ledger.jsonl`. Creator corrections append a new staged proposal
without erasing the original. Local-only disclosure fails closed.
Interrupted commits recover as completed, aborted, or conflicting.

Boundary: the broker detects unauthorized canonical changes and refuses to
commit over them. Preventing same-user direct writes requires an OS
sandbox, separate user, container, or equivalent boundary. Vendor copies
cannot be recovered by local record-keeping.

## cold_run_demo.py

Reproducible Creation Custody cold run for a stranger: canonical
registration, retrieval receipt, Model A proposal, creator correction,
unapproved-commit refusal, local-only disclosure refusal, Model B staging,
approved commit, verified return packet, and direct same-user write
detection boundary.

```bash
python3 tools/cold_run_demo.py \
  --output-dir /tmp/creation-custody-cold-run
python3 tools/custody_verifier.py \
  /tmp/creation-custody-cold-run/return-packet
```

Package specification, claim boundaries, adversarial tests, and report
template: `../COLD-RUN.md`.

Tests: `python3 -m unittest discover -s tests`

Licensing: framework/documentation CC BY-NC-SA 4.0 non-commercial;
Creation Custody code carrying an MPL-2.0 header is open under MPL-2.0,
including commercial use (see ../LICENSES/MPL-2.0.txt). Commercial use of
the framework/documentation requires a separate paid license (see
../COMMERCIAL-LICENSE.md).
