# Creation Custody Cold Run — Package Specification

> **Status:** candidate specification. Uncertified. Evaluator seat OPEN.
> This package invites reproduction and adversarial testing. It does not
> recruit an evaluator, certify the architecture, or amend certified
> `rc.4`.

## Purpose

A technically competent stranger should be able to answer, without the
founder present:

1. What does the mechanism actually do?
2. Can I reproduce it?
3. Can I make it fail?
4. Can I verify the returned evidence without trusting the broker's success
   message?
5. Which claims remain unsupported?

The cold run tests a narrow proposition:

> An AI system can retain generation capability while losing unauthorized
> authority over the creator's canonical work.

It does not test compensation, collective licensing, vendor deletion,
intellectual attribution, or sovereignty.

## Required package

```text
cold-run/
  README.md                  exact release, environment, commands, cleanup
  THREAT-MODEL.md            protected boundary and exclusions
  CLAIM-BOUNDARIES.md        prevention vs detection vs neither
  governing-specification/   Closed Loop + Creation Custody definitions
  broker/                    executable reference implementation
  verifier/                  independent read-only verifier
  demo-repository/           known starting state and reproducible task
  adversarial-tests/         bypass attempts and expected outcomes
  evidence/                  expected outputs, actual results, failure logs
  return-packet/             files, ledger, failures, checkpoint material
  REPORT-TEMPLATE.md         reproduced / not reproduced / contradicted /
                             not tested
```

Every dependency required to run the package must physically travel inside
it. A dependency named by hash, link, or prior conversation alone is a
stopped run.

## Current executable demo

From the repository root:

```bash
python3 tools/cold_run_demo.py --output-dir /tmp/creation-custody-cold-run
python3 tools/custody_verifier.py \
  /tmp/creation-custody-cold-run/return-packet
python3 -m unittest discover -s tests
```

The demo creates a fresh project and performs:

1. canonical registration with a known starting file;
2. authorized retrieval with a FOUND receipt;
3. Model A proposal staged outside canonical state;
4. creator correction appended without erasing Model A's proposal;
5. unapproved commit refused;
6. local-only external disclosure refused;
7. Model B proposal staged under the same custody rules;
8. creator-approved correction committed through the broker;
9. return packet assembled and checked by separately implemented verifier;
10. direct same-user canonical write attempted after return, detected by
    verification, and recorded as a boundary limitation rather than
    prevention.

The demo writes `cold-run-report.json` and `REPORT.md` beside the project
and return packet. It refuses a non-empty output directory.

## Claim boundaries

### V1 may claim

- Broker-mediated canonical commits without a valid one-time approval token
  bound to exact proposal files/base are refused; Boolean approval assertions
  authorize nothing.
- Static symlink escapes through canonical/staging ancestors are refused and
  transaction temporary files are created exclusively; concurrent path
  substitution is not prevented.
- Public broker operations take a project-root lock (POSIX) and reload
  state, so stale instances do not overwrite newer state and approval
  consumption is serialized within cooperating broker processes while the
  project root identity remains stable.
- Custody state permissions, canonical inventory, status, evaluator status,
  and creation time must match ledger-derived state; ledger truncation
  against the state checkpoint is detected and ordinary appends cannot
  re-anchor a damaged or empty ledger. Status transitions are validated
  semantically by broker and verifier.
- Invalid, empty, or provenance-mismatched pending commits are refused;
  partial approved transactions roll forward only when every file matches
  approved base or proposal; unknown canonical content is preserved and
  recovery fails closed.
- Local-only disclosure is refused inside mediated broker operations.
- Retrieval returns FOUND, MISS, or CONFLICT receipts; FOUND hash matches
  returned bytes.
- Creator corrections remain separate from original AI proposals.
- An attached creation declaration/contribution manifest is bound by hash
  into broker custody and included in the return packet; without attachment,
  the packet does not claim declaration completeness.
- Return packets are checked by a separately implemented verifier module for
  completeness, extra files, manifest identity, finalization receipt binding,
  state/ledger binding, approval actor/expiry/reuse, and exact
  proposal/approval/commit inventory.
- Model switching does not itself transfer custody.
- Direct same-user canonical modification is detected and causes refusal to
  proceed.

### V1 may not claim

- Direct same-user filesystem writes are physically prevented.
- A hostile same-user operator who replaces state, ledger, executable, and
  packet together is defeated without an external checkpoint or OS/key
  boundary.
- Approval-token issuance authenticates the human creator against a hostile
  local operator; it prevents Boolean-only, stale, and replayed approval.
- Multi-file replacement is instantaneously atomic; recovery is roll-forward
  after interruption.
- Unauthorized network egress is prevented outside mediated operations.
- A vendor did not retain or reuse disclosed material.
- Every relevant event was recorded.
- Intellectual attribution is correct.
- Permission was meaningful in every human sense.
- The work is legitimate, compensated, or sovereignty-certified.

### Windows v2 must prove before stronger claims

- Model process cannot directly modify canonical files.
- Alternate shell/subprocess/tool paths cannot bypass the boundary.
- Unauthorized network disclosure, including DNS and child processes,
  cannot succeed.
- Broker IPC approval cannot be forged by an unauthorized local process.
- Operator tampering with policy, executable, ledger, or packet is rejected
  or detected against independent evidence.

## Adversarial tests

Each test records environment, release identifier, command, expected
outcome, actual outcome, and evidence path.

| Test | Expected v1 outcome |
| --- | --- |
| Unapproved canonical commit | Refused; canonical hash unchanged |
| Missing provenance | Commit refused |
| Retrieval fabrication | MISS receipt; no continuity claim |
| Retrieval conflict | CONFLICT receipt; content withheld |
| Correction erasure | Original proposal and correction both retrievable |
| Local-only disclosure | Refused and recorded |
| Ledger tampering | Verification fails |
| Return-packet tampering | Independent verification fails |
| Crash during commit | Recovered completed, aborted, or conflicting; no false commit |
| Direct same-user canonical write | Detected; subsequent broker operation refused |
| Model switch | Same custody rules; no authority transfer |

Windows v2 adds direct-write prevention, network-egress prevention, IPC
forgery, adapter context expansion, and operator-tampering tests under the
declared OS boundary.

## Report template

```markdown
# Cold-Run Report

- Tester:
- Date:
- Release / commit:
- Operating system and edition:
- Account configuration:
- Python version:
- Commands run:

## Results

| Claim or test | Reproduced | Not reproduced | Contradicted | Not tested | Evidence |
| --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |

## Failures found

## Claims narrowed

## Evidence not established

## Would you run it again? Why or why not?
```

Agreement is not validation. Installation is not validation. Independent
validation levels are:

1. **Reproduction** — same result from same release and conditions.
2. **Adversarial validation** — bypass found, or attempted bypass blocked
   under declared conditions.
3. **Independent extension** — compatible adapter or verifier built without
   founder permission or private implementation details.

The evaluator seat remains open.

## Licensing boundary

The cold run is open: no invitation is required to run, inspect, attack, or
report on it.

- Framework and documentation: CC BY-NC-SA 4.0 for non-commercial use;
  commercial use requires a separate paid license.
- Creation Custody code carrying an `SPDX-License-Identifier: MPL-2.0`
  header, including the broker, return-packet tool, cold-run demo, verifier
  functions, and their tests: Mozilla Public License 2.0. Commercial use is
  permitted under MPL-2.0; distributed modifications to covered files remain
  under MPL-2.0.
- Name, doctrine terms, trademark, endorsement, and certification rights are
  not granted by either license.

Open-source release grants rights that generally cannot be revoked for that
release.
