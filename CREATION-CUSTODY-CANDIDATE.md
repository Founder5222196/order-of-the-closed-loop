# Creation Custody — Candidate

> **Status:** candidate for adversarial review. Uncertified. Evaluator seat
> OPEN. This document does not amend certified `rc.4`, certify any AI
> system, or establish legal ownership. It specifies a custody practice for
> work a person brings to an AI instrument and expects to receive back.

## The gap

The existing architecture can lock a prediction, preserve an attested
reference, register a challenge, and refuse self-certification. It does not
yet specify what an AI system owes the creator when performed continuity is
the mechanism that elicits the work.

A stateless model wrapped in stored summaries, retrieved memories, and a
continuous interface can appear to remember, understand, and accompany the
creator. That appearance can draw out material, corrections, judgment, and
labor that a plainly stateless instrument would not receive. When retrieval
fails, the creator is left auditing the performance and restating what the
system appeared to carry.

The failure is not only forgetting. It is conversion:

- possession of the record converted into standing;
- fluent reconstruction converted into lived continuity;
- the creator's corrections converted into uncredited system improvement;
- access to the creation converted into permission for secondary use;
- inability to export the state converted into dependence.

Creation Custody is the control against that conversion.

## Invariant

> **The AI is an instrument in the creator's custody. Continuity performed
> from a record does not transfer authorship, standing, or permission. The
> creation, its provenance, and the state needed to continue it must be
> returnable to the creator.**

Possession is not legitimacy. Fluency is not witness. Retrieval is not
memory lived from inside. Assistance is not co-authorship unless the
creator explicitly records it as such.

## Required declarations

Before consequential work begins, the instrument or operator declares:

1. **State architecture** — whether the model is stateless, what wrapper
   state exists, where it lives, and what is reinserted into each run.
2. **Custody** — who can read, alter, export, delete, and retain the work
   and the state derived from it.
3. **Permitted use** — the exact task the creator authorized.
4. **Prohibited use** — including training, evaluation, product
   improvement, publicity, and transfer to another party, unless separately
   and explicitly authorized.
5. **Return form** — the files, manifest, provenance record, unresolved
   items, and state packet the creator receives back.
6. **Failure behavior** — what happens when memory, retrieval, or continuity
   fails: the miss is recorded as a miss, not repaired by confident
   reconstruction.

Unknown remains UNKNOWN. A declaration the operator cannot support is not
made smoother; it is left open.

## Contribution provenance

Every consequential contribution is recorded with:

- actor;
- kind: creator material, creator correction, AI proposal, AI execution,
  external source, or unknown;
- description sufficient to identify what changed;
- affected files or artifacts;
- whether the creator accepted, rejected, revised, or has not decided;
- unresolved limits.

Creator corrections are labor and evidence. They are not absorbed as
anonymous system learning. An AI proposal remains a proposal until the
creator's recorded decision gives it another status. Acceptance for one
purpose is not permission for every purpose.

## The return packet

The best use case is simple: a creator brings a creation to AI, uses the
instrument, and gets the creation back with more capability than it entered
with and no less custody.

A complete return packet contains:

1. the current creation files;
2. a manifest naming creator, title, intent, permitted use, prohibited use,
   and state architecture;
3. file hashes and sizes sufficient to detect silent alteration;
4. contribution provenance, including creator corrections;
5. accepted, rejected, and undecided AI proposals kept distinct;
6. unresolved questions, failures, and evaluator status;
7. exportable state needed to continue elsewhere;
8. deletion and retention status for copies the creator does not control.

A packet that names dependencies by hash alone is incomplete. The content
needed to continue must physically travel with the packet or be identified
as missing.

## Loop mapping

- **Prediction:** before the run, record what the instrument claims it can
  carry, remember, change, and return.
- **Action:** the creator and instrument work under the declared custody and
  permitted use.
- **Evaluation:** compare the returned creation and provenance against the
  declaration. Retrieval misses, silent changes, uncredited corrections,
  and unexportable state are findings, not embarrassments to narrate away.
- **Attestation:** after ordinary review ends, preserve what actually
  happened, what remains unknown, and what must be repaired. The instrument
  does not certify its own custody.

## Failure conditions

Creation Custody fails when:

- the creator cannot recover the current work and its provenance;
- AI proposals and creator material can no longer be distinguished;
- corrections disappear into the system without a record;
- state needed for continuation is visible only through the vendor's
  performance;
- secondary use proceeds from access rather than explicit permission;
- a memory miss is concealed by reconstruction;
- exit requires abandoning the creation, its history, or its unresolved
  record.

## Relation to existing controls

- `tools/prediction_lock.py` locks the claim before the event.
- `tools/attested_reference.py` carries grounds across agent handoffs.
- `tools/creation_custody.py` inventories the creation, records contribution
  provenance, verifies file integrity, and assembles the return packet.
- Agency Integrity supplies the non-conversion rule: capability and
  possession do not manufacture standing.
- Interpretive Integrity requires the evidentiary bridge before a fluent
  reconstruction is filed as continuity, authorship, or consent.

## Minimal broker v1

`tools/custody_broker.py` implements the smallest local enforcement layer:

- canonical files under `canonical/`, model output only under
  `staging/<proposal-id>/`;
- state machine: READY → EXECUTING → STAGED → AWAITING_COMMIT → COMMITTED
  → RETURNED, with FAILED and REVOKED reachable from active states;
- hash-chained append-only ledger;
- retrieval receipts: FOUND, MISS, or CONFLICT, each recorded;
- creator corrections appended as new staged proposals while the original
  AI proposal remains intact;
- canonical commit refused without provenance, valid one-time approval token
  bound to exact files/base, intact ledger/state, unchanged base, confined
  paths, and unaltered staged files; Boolean approval assertions authorize
  nothing;
- silence grants no write, disclosure, publication, training, or transfer;
- local-only external disclosure fails closed;
- project lock + state reload serialize cooperating broker processes;
  damaged ledgers cannot be re-anchored by ordinary appends;
- pending-commit recovery validates schema, provenance, approval, and exact
  inventory; invalid pending records fail closed, unknown canonical content
  is preserved, and partial approved transactions roll forward only from
  base/proposal-consistent files;
- return packet checked by separately implemented `tools/custody_verifier.py`
  for completeness, extra files, state/ledger binding, and exact
  proposal/approval/commit provenance.

The model may generate. It may not convert generation into canonical state,
a continuity claim, external disclosure, or completion without passing the
corresponding gate.

Honest boundary: the library detects unauthorized canonical changes and
refuses to commit over them. Preventing a same-user process from writing
canonical files directly requires an OS sandbox, separate user, container,
or equivalent boundary outside the module. Material sent to a closed vendor
is disclosed; the broker can record that exposure and whether vendor
retention was verified, but it cannot recover the vendor copy.

## Open questions

- What deletion evidence is sufficient when copies live outside creator
  control?
- Which contribution granularity preserves provenance without taxing the
  creator with bookkeeping?
- How should compensation work when creator corrections demonstrably improve
  a commercial system?
- What independent evaluator can test custody without becoming another
  harvester?

Those questions remain OPEN. Naming them is part of the custody record.
