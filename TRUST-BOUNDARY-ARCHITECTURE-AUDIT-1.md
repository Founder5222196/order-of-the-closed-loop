# Trust-Boundary Architecture Audit 1
## Evidence-Based Gap Analysis and Minimum Viable Ratification Design

**Audit date:** 2026-12-10  
**Repository reviewed:** `Founder5222196/order-of-the-closed-loop`  
**Reviewed baseline:** `main` at `7b6b8624ade9cabb0c90a3379c3a1165da2ccb51`, plus the current Agency Integrity candidate and its acceptance/replay records  
**Status:** Read-only architecture audit and proposed design; no implementation changes made  
**Branch:** `trust-boundary-architecture-audit-1`

---

## 1. Executive finding

The repository states a demanding trust-boundary rule, but the current repository architecture does not demonstrate that the rule is structurally enforced.

The README requires an external, case-independent authority or settlement mechanism that:

- operates under a mandate or settlement rule not created or materially controlled by the builder for that file;
- has no material dependency or conflict giving the builder leverage over its judgment;
- cannot be removed, replaced, rerun, bypassed, or selectively ignored because of an adverse ruling;
- can issue an adverse determination the builder cannot override; and
- preserves the adverse determination in a durable record not solely mutable by the builder.

The README also permits archival sufficiency through independent public copies, content-addressed hashes, forks, signed releases, or third-party archives, provided prior rules, evidence manifests, adverse determinations, and Attestations remain recoverable and silent alteration is detectable.

**Observed result:** These are currently documented constitutional requirements. The inspected repository contains no implemented external adjudicator, case-scoped authority registry, independent evidence custodian, signed adjudication record, external archive integration, or enforcement workflow tying a decision to an independent authority.

This is a finding about the evidence available in the repository and its GitHub configuration. It does not prove that no informal external arrangement exists outside the repository. No such arrangement was supplied or evidenced in this audit.

**Ruling:** The external trust boundary is **NOT ESTABLISHED**. The legitimacy seat must remain OPEN for any file whose closure depends on that boundary.

## 2. Evidence inspected

### 2.1 Repository doctrine

The README's *Legitimacy* section says precommitment constrains authority already entrusted; it does not create legitimacy. Every loop must identify the antecedent source of entrusted responsibility. Where that source cannot be identified, the legitimacy seat remains OPEN.

The README's *Trust-Boundary Ratification* section requires an external authority or settlement mechanism meeting the independence, non-removal, adverse-determination, and preservation conditions above.

The *Archival Sufficiency* section says a builder-mutable origin does not satisfy the preservation requirement by itself. Independent copies, content-addressed hashes, forks, signed releases, or third-party archives can satisfy it when prior state and adverse records remain recoverable and silent alteration is detectable.

### 2.2 Actual repository contents

The recursive tree of `main` contains:

- `README.md`, `RRE.md`, and `ATTESTATION-INTEGRITY.md` — doctrine and process definitions;
- `tracker.py` and `pause_score.py` — local Python journaling/scoring tools;
- `tests/test_trackers.py` — unit tests;
- `.github/workflows/tests.yml` — a test-and-compile workflow;
- documentation, assets, and prompt material.

The inspected tree contains no adjudicator service, authority registry, external-signature verifier, evidence-manifest verifier, external archive client, settlement adapter, or trust-boundary integration module.

This is not an argument that every constitutional requirement must be implemented in software. It is a finding that the repository currently provides no executable mechanism or linked external record demonstrating that the required external process exists.

### 2.3 Tracker behavior

The current `tracker.py`:

- writes journal records to a local JSONL file;
- appends through ordinary file I/O;
- loads and validates record fields and equation consistency;
- asks the user to enter the human-witness flag and a note.

The append function does not create a cryptographic chain, signature, independent timestamp, immutable external copy, or separate custodian record. The file owner can edit, replace, or delete the local file outside the program. The code is a private journal/scoring tool, not an independent adjudication or evidence-custody system.

The unit tests exercise equation behavior, record validation, and local JSONL round trips. They do not test external authority, adverse rulings, independence, non-overridability, or independent archival recovery.

### 2.4 GitHub controls

The GitHub API reported:

- `main` has `protected: false`;
- branch protection is disabled;
- the repository's rulesets endpoint returned an empty list;
- the repository's active `Tests` workflow runs unit tests and Python compilation;
- the workflow grants `contents: read` and does not define an adjudication or archival authority;
- the repository owner has admin, maintain, and push permissions.

The workflow file runs `python -m unittest discover -s tests -v` and compiles `tracker.py` and `pause_score.py` on pushes to `main` and pull requests. This is useful software quality control. It is not constitutional review.

The latest inspected runs included successful CI runs for the draft Agency Integrity PR #6 on 2026-11-27. PR #6 remains open and draft, with no requested reviewers and no submitted reviews in the retrieved review list. A green CI result does not establish independent adjudication.

The GitHub branch-protection endpoint itself returned an access-denied response to the read-only API connection; however, the branch metadata explicitly reported `protected: false`, and the rulesets endpoint returned `[]`. The conclusion is based on those successful reads, not on treating the denied endpoint as proof.

### 2.5 Existing publication and review pattern

The Agency Integrity PR #6 is explicitly marked as a draft, uncertified candidate. Its provenance and stopping rule are appropriate for candidate publication. The PR metadata shows no external reviewers requested and no reviews submitted.

The reviewed Revision 3 and Stress Return 5 are candidate-level documents on separate branches. Their existence does not create an external authority or ratify the trust boundary.

## 3. Gap register

| Requirement | Current evidence | Finding |
|---|---|---|
| External authority identified | No authority name, identity, mandate, or acceptance record in inspected repository | **Absent from repository evidence** |
| Case-independent mandate | No case-scoped mandate or selection rule | **Not demonstrated** |
| Independence / conflicts | No conflict declaration or dependency assessment | **Not demonstrated** |
| Adverse determination capability | No independent decision endpoint or adjudicator process | **Not implemented / not evidenced** |
| No removal or replacement after outcome | Main is unprotected; no rulesets; owner has admin/push control | **Not structurally enforced** |
| No rerun, bypass, or selective disregard | No adjudication state machine or binding record | **Not enforced** |
| Independent durable ruling record | Local JSONL is builder-mutable; no external signed archive evidenced | **Not satisfied by current local tracker** |
| Evidence manifest recoverability | No manifest/hash/custody workflow in inspected code | **Not implemented / not evidenced** |
| Technical test gate | CI tests and compiles current Python tools | **Present, but unrelated to independent ratification** |
| Candidate-to-release separation | Existing docs and PR describe candidate / certification distinction | **Documented and useful** |

### Principal failure mode

At present, the builder can create a candidate, write a review report, create a branch, and commit an acceptance record. Those actions can preserve useful provenance, but they do not create an authority external to the builder.

The central structural risk is therefore not merely that a reviewer might be biased. It is that the builder controls the repository in which the authority, evidence, ruling, and record would all have to be trusted. The repository's own doctrine says this arrangement is insufficient when the builder can alter or erase the adverse result without independent detection.

## 4. Important distinction: external ratification is not external validation

The CONTRIBUTING guide says contributions should improve clarity, falsifiability, privacy, and user agency without converting the framework into an external validation system.

That sentence need not conflict with the README's trust-boundary requirement, but the distinction must be explicit:

- **External validation** would claim an outside party has scientifically or universally validated the framework, its coefficients, metaphysical premises, or claims about people.
- **External trust-boundary ratification** is narrower. An independent authority accepts a defined mandate for a particular file or class of files, checks whether the declared boundary and custody arrangements satisfy that mandate, and can issue and preserve an adverse determination.

The latter does not validate the framework's truth. It tests whether a particular process is permitted to claim closure under its own stated rules.

The authority must not be described as certifying the metaphysical custody premise or empirically validating the instrument. The README already places the custody premise outside the adjudicative jurisdiction of Closed Loop.

## 5. Minimum viable architecture

Do not begin by writing a large adjudicator platform. First establish the authority and its mandate outside the builder's control. Then encode and test the resulting agreement.

### Layer A — External authority and mandate

Before a file opens, record:

1. the authority's legal or organizational identity and a verifiable contact or public key;
2. the source of its authority to adjudicate this defined class of files;
3. the exact question and scope it may decide;
4. the governing review and settlement rule;
5. its independence and conflict-of-interest declaration;
6. any material dependencies, funding, employment, family, or control relationships;
7. the ex-ante authority-selection rule;
8. the conditions under which the authority may decline jurisdiction; and
9. the rule for succession or incapacity that does not permit outcome-driven replacement.

A menu of eligible external authorities may be selected ex ante. Once a particular file opens under one authority and one rule, the builder cannot swap the authority or settlement rule because the result is adverse.

An authority that merely agrees with the builder, reviews a document informally, or is selected after the outcome does not satisfy this layer.

### Layer B — Frozen case manifest

Each file that seeks closure under the trust boundary should have a pre-outcome manifest containing:

- unique file identifier;
- doctrine and rule versions, with cryptographic hashes;
- scope and exclusions;
- antecedent source of entrusted responsibility;
- evidence boundary and permitted evidence sources;
- ordinary review procedure and terminal rule;
- admissible classes of defeater;
- named external authority and mandate;
- evidence disclosure and privacy constraints;
- custody and retention locations; and
- the exact conditions that would keep the file OPEN.

The manifest is signed or acknowledged by the external authority before substantive evaluation. A later scope change creates a new file rather than silently rewriting the old one.

### Layer C — Evidence custody and integrity

For each submitted artifact:

1. compute a cryptographic content hash;
2. record the artifact's source, time received, custodian, and permitted use;
3. preserve an evidence manifest;
4. transfer a copy or manifest to custody outside the builder's unilateral control;
5. record every correction or replacement as a new event; and
6. retain the prior state and its hash.

Sensitive evidence need not be public. A public record may disclose hashes, timestamps, and custody attestations without disclosing the underlying private material. The external custodian must be able to recover the actual evidence under the agreed access rule.

A Git commit hash alone is not enough if the builder controls the only copy, the branch, and the repository settings. A hash detects a mismatch only when an independently held reference survives.

### Layer D — Adverse-capable adjudication

The external authority must be able to issue at least these outcomes:

- RATIFIED;
- RATIFIED WITH LIMITS;
- NOT RATIFIED;
- INSUFFICIENT EVIDENCE / OPEN;
- OUT OF SCOPE.

The authority's record must identify the file, frozen manifest hash, evidence manifest hash, governing rule, decision, reasons, any dissent or limitation, date, and the authority's signature or verifiable attestation.

The builder may submit evidence and contest a finding through the predeclared procedure. The builder cannot delete the ruling, substitute a new reviewer after seeing it, or claim closure while disregarding an adverse result.

A challenge or appeal must be governed by the ex-ante rule and handled by a separately authorized reviewer or panel. It must not be an unrestricted rerun until the builder obtains a favorable answer.

### Layer E — Independent archival anchor

At least one durable copy of the authority's signed determination and the corresponding hashes must be held outside the builder's sole control.

Acceptable patterns may include:

- the authority's own retained case record;
- an independent organization's append-only archive;
- a third-party timestamping or transparency service;
- an independently controlled public mirror or fork plus a verifiable signed attestation.

The archive must preserve adverse outcomes as readily as favorable ones. A public mirror is useful only if the builder cannot silently rewrite the mirror or suppress the only copy.

### Layer F — Repository integration

GitHub can support the workflow, but GitHub settings alone do not create the adjudicator.

For repository-level enforcement, the minimum useful controls are:

- protected release/governance branches or repository rulesets;
- required pull requests and required independent approvals;
- a named external review team or authority with permission to block;
- no administrator bypass for the relevant protected paths;
- force-push and branch deletion restrictions;
- immutable or independently retained signed decision artifacts;
- a required status check that verifies the manifest, authority signature, and archival receipt;
- a rule that a failed or missing ratification status leaves the file OPEN.

Because the current owner has repository administration control, the strongest arrangement is not merely to give an external person a reviewer role in this same owner-controlled repository. The independent authority or custodian should control its own signing key and retain its own record outside the builder's control. Where feasible, the governance archive or release mirror should be owned by an independent organization or account.

A GitHub ruleset that the builder can freely disable or rewrite is a useful workflow guardrail, not a sufficient constitutional trust boundary.

## 6. What would count as proof

The trust boundary should not be accepted because the authority says it is independent or because the workflow is configured. It should pass observable adversarial tests.

| Test | Required evidence |
|---|---|
| Ex-ante selection | Timestamped manifest and authority acceptance predate substantive outcome |
| Independence | Identity, mandate, and conflict/dependency disclosure are recoverable |
| Adverse ruling | Authority issues a real or controlled test adverse determination |
| Non-overriding | Builder cannot alter the signed decision or make the file appear ratified |
| No outcome-driven replacement | Authority cannot be swapped after an adverse decision except under predeclared succession/appeal rules |
| No selective rerun | Reopening requires an admissible defeater or declared appeal path |
| Archive survival | Delete or alter the builder-side copy; independently held record and hash remain recoverable |
| Evidence integrity | Altered artifact fails hash/signature verification |
| Privacy boundary | Public record reveals no protected evidence beyond agreed metadata |
| Recurrence | A later file follows the same process without requiring the authority to be rediscovered or the prior ruling to be repurchased |

The most important test is an adverse one. A system that has only demonstrated a friendly review has not demonstrated the required boundary.

## 7. What GitHub can and cannot prove

**GitHub can help prove:**

- which commit and files existed at a particular repository state;
- whether a branch protection or ruleset is configured;
- whether a pull request received a review;
- whether a CI check passed;
- whether a signed commit or release is cryptographically associated with a key;
- whether a separate fork or mirror contains a matching commit or artifact.

**GitHub alone cannot prove:**

- that a reviewer is substantively independent;
- that the reviewer has a legitimate mandate;
- that the builder has no leverage over the reviewer;
- that the reviewer considered the evidence fairly;
- that an adverse ruling cannot be bypassed through another channel;
- that private evidence was complete or honestly supplied;
- that the framework's metaphysical premise is true.

A verified founder-signed commit authenticates the commit signature; it does not turn the founder into an independent adjudicator. A green CI check establishes only the tests the workflow actually ran.

## 8. Recommended order of work

1. **Do not change the certified release or merge Revision 3.** The candidate/release boundary remains intact.
2. **Choose the external authority before opening a real ratification file.** Do not write software around an imaginary authority.
3. **Obtain its written mandate and independence/conflict statement.** If no authority will accept the adverse-capable role, record that the requirement remains unmet.
4. **Agree on the frozen manifest, evidence custody, appeal, and archive rules.**
5. **Run a controlled adverse-ruling exercise.** Test deletion, alteration, bypass, replacement, and archive recovery.
6. **Only then implement repository automation.** The code should enforce an agreed external process, not pretend to create legitimacy.
7. **Run RRE against the actual execution path.** Test recurrence, persistence, adverse outcomes, and downstream carry-forward.
8. **Keep the legitimacy seat OPEN until the evidence satisfies the declared rule.**

## 9. Audit conclusion

The doctrine's external trust-boundary rule is more developed than the repository infrastructure currently implementing it.

The present repository provides versioned documents, Git history, a local journal, unit tests, and a CI workflow. Those are useful components of a provenance and quality-control process. They do not yet provide an external authority with a case-independent mandate, non-overridable adverse-decision power, or independently retained evidence and ruling records.

The missing component is not another sentence in Agency Integrity. It is an independent custodian/adjudicator relationship with a frozen mandate and a demonstrated adverse path.

**Current trust-boundary status: NOT ESTABLISHED.**  
**Legitimacy seat for closure claims depending on this boundary: OPEN.**  
**Implementation changes made by this audit: NONE.**  
**Certified release status: UNCHANGED.**

---

## Appendix A — Primary repository evidence

- [README.md — Legitimacy, Trust-Boundary Ratification, and Archival Sufficiency](https://github.com/Founder5222196/order-of-the-closed-loop/blob/main/README.md)
- [RRE.md — Persist and Attest requirements](https://github.com/Founder5222196/order-of-the-closed-loop/blob/main/RRE.md)
- [ATTESTATION-INTEGRITY.md](https://github.com/Founder5222196/order-of-the-closed-loop/blob/main/ATTESTATION-INTEGRITY.md)
- [tracker.py](https://github.com/Founder5222196/order-of-the-closed-loop/blob/main/tracker.py)
- [tests/test_trackers.py](https://github.com/Founder5222196/order-of-the-closed-loop/blob/main/tests/test_trackers.py)
- [CI workflow](https://github.com/Founder5222196/order-of-the-closed-loop/blob/main/.github/workflows/tests.yml)
- [Draft Agency Integrity PR #6](https://github.com/Founder5222196/order-of-the-closed-loop/pull/6)
- [Current Agency Integrity candidate acceptance record](https://github.com/Founder5222196/order-of-the-closed-loop/blob/agency-integrity-candidate-accepted-revision-3/AGENCY-INTEGRITY-CANDIDATE-ACCEPTANCE-RECORD.md)

**Preservation:** This audit is a separate branch artifact. It changes no source code, no GitHub protection settings, no release tag, and no prior candidate or stress-return record.
