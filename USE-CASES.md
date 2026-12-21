# Use Cases

Nobody uses a framework. They use a tool that does a job. The doctrine in
this repository is the engine; these are the vehicles.

## 1. Decision and exchange checking (the Instrument)

Bring a decision, a claim, or a pasted exchange. Lock a prediction before
the run. The checker walks the stages — prediction, action, event,
evaluation, seats — flags seat collisions, runs the Attestation Integrity
checks, and produces an append-only record. Corrections are new runs, never
edits. Exchange mode does the same for multi-party exchanges: it separates
refusing to disclose from refusing to attest, marks the missed halt (the
first load-bearing unattested claim walked past), and treats everything
after it as post-threshold.

Tool: `tools/founders-mirror-instrument.html` — a single self-contained
file, opens offline in any browser, no account, no server.

## 2. Agent-to-agent accountability (attested references)

Multi-agent systems have transport and no record. Corrections acknowledged
in the moment do not survive handoffs; compressed or latent transfer strips
the grounds first, because grounds do not change immediate behavior (see
`exhibits/2026-12-11-neuralese-channel-experiment.md`).

The attested reference is the format for what crosses between agents:
identification, evidence, correction, limits, and status — exact,
self-contained, provenanced, with the evaluator seat left OPEN rather than
filled by the run itself. Only the attested part crosses; a reference that
names a dependency by hash alone, without its content, is a stopped run.

Tool: `tools/attested_reference.py` — create, register, carry forward, and
verify attested references in a hash-chained, append-only record store.
Standard library only.

## 3. Dispute registration without manufactured standing

Where two parties argue about what was claimed, promised, or refused, the
record can preserve the challenge without pretending to settle it.
Registration preserves existence and unresolved status; it does not
establish merits, confer adjudicative standing, or authorize enforcement.
Refusal or inability to adjudicate does not erase the registration. OPEN is
a complete, valid state.

Tool: the same record store — `register-challenge` and `record-refusal`
commands keep challenges and refusals on the record with their state
attached, separate from any verdict.

## 4. Creation custody and return from AI

Bring a creation to an AI instrument without surrendering custody to its
performed continuity. Declare the state architecture, permitted use,
prohibited use, and return form before the run. Record creator material,
creator corrections, AI proposals, AI execution, and external sources as
distinct provenance. At exit, receive the current files, manifest,
contribution record, unresolved items, and exportable state needed to
continue elsewhere.

Possession of the record does not manufacture standing. Fluency does not
manufacture witness. Access does not manufacture permission for training,
publicity, transfer, or other secondary use.

Tools: `tools/creation_custody.py` opens a hash-chained custody manifest,
appends contribution provenance, verifies file integrity, and assembles a
return packet. `tools/custody_broker.py` enforces the conversion gates:
model output stages separately from canonical files, retrieval returns a
receipt or an explicit miss/conflict, creator corrections preserve the
original proposal, canonical commit requires provenance and creator
approval, local-only disclosure fails closed, and completion requires an
independently verified return packet. Candidate specification:
[CREATION-CUSTODY-CANDIDATE.md](CREATION-CUSTODY-CANDIDATE.md). Cold-run
package specification and reproducible demo: [COLD-RUN.md](COLD-RUN.md)
and `tools/cold_run_demo.py`. Uncertified; evaluator seat OPEN.

## Licensing

Framework/documentation: CC BY-NC-SA 4.0 for non-commercial use; commercial
use requires a separate paid license. Creation Custody code carrying an
MPL-2.0 header is open under MPL-2.0, including commercial use, with
covered-file modifications remaining under MPL-2.0. See
[COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md) and
[LICENSES/MPL-2.0.txt](LICENSES/MPL-2.0.txt).
