# Candidate — Prediction Accountability

> **Status:** proposed protocol for adversarial review. This file is not part of certified release `rc.4` and does not create a new stage in the adjudication sequence.

## 1. Purpose

Closed Loop's adjudication sequence is:

**Prediction → Action → Evaluation → Attestation**

Prediction Accountability specifies what a testable claim must commit to before the relevant evidence arrives, and what must change when the declared test fails.

Without that commitment, a system can preserve its conclusion by changing the meaning of the prediction, narrowing its scope, or treating every contrary result as irrelevant after the fact.

## 2. Governing law

> **A claim must remain accountable to the observations it identifies as capable of testing it.**

A prediction is not accountable merely because it was written down. It is accountable when its target, horizon, test conditions, contrary condition, scope, and revision consequence are sufficiently clear to prevent retrospective escape.

## 3. Pre-outcome declaration

Before the test begins, record:

1. **Target:** The exact proposition being predicted.
2. **Prediction:** The observable result expected if the proposition is adequately supported.
3. **Horizon:** When, or over what interval, the prediction is expected to be testable.
4. **Evidence rule:** Which sources and observations count, including known limitations.
5. **Decision rule:** How the result will be classified (for example, supported, weakened, failed, or unresolved).
6. **Contrary condition:** What observable result would count against the prediction.
7. **Scope:** The population, domain, conditions, and level of generality to which the claim applies.
8. **Revision cost:** What part of the model, confidence, scope, or downstream action must change if the prediction fails.
9. **Review rule:** What ends ordinary review and what admissible defeaters can reopen the file.

Where a field is genuinely inapplicable, mark it not applicable and explain why. Do not fill gaps with invented precision.

## 4. Evaluation after the result

When the evidence arrives:

- preserve the original prediction and its timestamp or equivalent provenance;
- record the observed result separately from the predicted result;
- apply the declared evidence and decision rules;
- identify whether the test was valid, incomplete, contaminated, or outside the declared scope;
- state what the result supports, weakens, defeats, or leaves unresolved;
- apply the predeclared revision consequence;
- preserve the original file when a new model or scope is proposed.

A test may be invalid or inconclusive. That conclusion must itself be supported by a reason declared in advance or by a case-independent rule; it cannot be invented solely because the result is adverse.

## 5. Revision cost

A failed prediction must change something.

Depending on the claim, the required cost may be:

- reduce confidence;
- revise a causal or explanatory mechanism;
- narrow the claim's scope;
- abandon the claim;
- change a decision rule or implementation;
- suspend downstream use until the claim is retested;
- record an unresolved result where evidence is insufficient to choose among alternatives.

The revision consequence must be proportionate to what the test actually discriminates. One failed instance does not automatically defeat a universal model if the test was not diagnostic of that model; equally, a broad model cannot survive repeated diagnostic failures by treating each one as an isolated exception.

A model may be revised. The original prediction may not be rewritten.

## 6. Scope changes

> **A post-outcome scope change creates a new claim; it does not repair the original prediction.**

If a result leads the author to narrow, broaden, or otherwise redefine the claim, preserve the original scope and outcome. Record the revised proposition as a new version or new file with its own prediction, evidence rule, horizon, contrary condition, and revision cost.

A scope change may be justified. It must not erase the fact that the original prediction failed or was overbroad.

## 7. Outcome is not a complete decision verdict

Prediction Accountability does not equate a failed outcome with a bad decision.

A decision may have been reasonable on the information available and still produce an adverse result. The evaluation must distinguish:

- whether the prediction was accurate;
- whether the decision was justified ex ante;
- whether the action was executed as intended;
- whether the evidence was capable of testing the prediction;
- what the result teaches about the model.

This preserves outcome feedback without turning hindsight into a verdict on the decision-maker.

## 8. Anti-evasion rules

The following do not, by themselves, excuse a failed prediction:

- the result was inconvenient;
- the author now prefers a narrower interpretation;
- the model remains coherent in some other domain;
- the result can be explained by a possibility never declared as relevant;
- the author says the prediction was only illustrative after it was treated as operative.

A legitimate exception must be tied to the declared test conditions or a case-independent rule, and the file must preserve why the exception applies.

## 9. Framework self-application

The Closed Loop must apply Prediction Accountability to its own empirical and operational claims.

- A claimed prediction must identify what would count as failure.
- A claimed correction must identify what future behavior should change.
- A claimed implementation must be tested through its ordinary execution path.
- A claimed persistent correction must be checked when an analogous condition recurs.
- A claimed external validity or generality must not be inferred from one successful case.

The framework's philosophical axioms may be declared as axioms, but they must not be presented as empirically confirmed predictions. An axiom outside the procedure's adjudicative jurisdiction cannot be smuggled into the empirical file as though it had passed a test.

## 10. Relationship to existing doctrine

Prediction Accountability is proposed as a protocol within the existing **Prediction** and **Evaluation** stages, not as a fifth stage after Attestation.

It complements:

- the Closing Condition, which fixes scope, evidence, decision rules, ordinary review, and admissible defeaters before the relevant outcome;
- Scope Integrity, which prevents post-outcome narrowing from manufacturing closure;
- RRE, which requires a correction to be replayed, persisted, and carried forward;
- Interpretive Integrity, which requires an explicit bridge between an observation and the conclusion drawn from it.

## 11. Open questions for ratification

1. Are the declaration fields sufficient to make a prediction testable without making ordinary judgment unusably bureaucratic?
2. How should repeated probabilistic predictions be aggregated without confusing calibration, discrimination, and individual outcomes?
3. What counts as a case-independent reason to classify a test as invalid or inconclusive?
4. How should the protocol handle predictions whose relevant evidence is delayed, inaccessible, or irreversibly lost?
5. Does the existing Closing Condition already contain enough of this protocol, making a separate document redundant?

The candidate should be integrated into existing doctrine if it adds no distinct operational control.
