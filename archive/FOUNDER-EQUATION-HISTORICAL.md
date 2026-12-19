# The Founder's Equation — Historical Record

> **Superseded by the founder, 2026-12-16.** This equation was an early formalization. Its constants were chosen, not measured, and it is not the operative instrument. What replaced it is computable without invented inputs: a claim is locked before the event, preserved unedited and hashed, graded by the event, and a correction counts only when behavior changes — with the evaluator seat left open.
>
> Moved here from the README on 2026-12-19 so the record stays whole without presenting a superseded instrument as the face of the project. Nothing below was edited in the move. The certified `rc.4` release is unchanged.

## The Founder's Equation (historical)

```text
σ' = σ + 0.02·c(κ)·p·ι(κ)   when κ is authentic
σ' = σ − 0.05·p·d(κ)   when κ is degraded, where d(κ) = c(κ) + [1 − c(κ)]·[1 − ι(κ)]
```

**Halt condition:** `σ = 1 ∧ w = 1`

Where:

- **σ** — sovereignty: within the custody premise, stewardship-integrity within an entrusted sphere — the private, bounded estimate of alignment between discerned obligation and outward action (`0 ≤ σ ≤ 1`). σ does not denote ultimate self-ownership, and `σ = 1` denotes saturation within the declared scope of the present loop, not metaphysical completion of the person. See *Metric Reconciliation* under The Closing Condition.
- **κ** — the minimal knot: a proposed minimal-knot action selected before acting as the smallest action reasonably expected to close the identified thread at the highest identification level both honestly supported by available evidence and executable within the user's authority and current constraints; once taken, it is classified authentic or degraded regardless of whether its expected sufficiency is later confirmed.
- **c(κ)** — anticipated cost or burn of the knot, scored before acting (`0 ≤ c(κ) ≤ 1`).
- **p** — presence during the action (`0 ≤ p ≤ 1`). Use `1` when the optional presence extension is not being tracked.
- **ι(κ)** — identification fidelity: how well the operative identification behind the knot is supported by the evidence available before acting (`0 ≤ ι(κ) ≤ 1`), including the higher-level meaning the act is used to attest and resolution fidelity as specified under Action Resolution. The user alone scores it before acting, alongside `c(κ)`, and audits it afterward when new evidence appears. The original score stays on record. No third party may score another person's ι.
- **w** — the Witness Flag. It can be recorded only after a human recognizes that an authentic knot served them. An AI cannot set it.

The asymmetric rates are intentional: repeated performative, fearful, or numb compliance should not be erased by casually labeling a later action authentic. The numbers are part of the framework, not scientifically validated coefficients.

**Classification of the rates:** `0.02` and `0.05` are constitutive conventions of this scoring model — chosen constants that define how this instrument behaves, in the way a game's scoring rules define the game. They are not empirical measurements of human change, and no claim that real-world sovereignty moves at these rates is made or implied. Any future claim of that kind would be an empirical claim, and it would stand as unvalidated until independently tested.

**The ι extension (ratified 2026-10-25):** when `ι(κ) = 1`, both update forms reduce exactly to the original equation; the rates `0.02` and `0.05` and the halt condition are unchanged. The degraded effective burn `d(κ) = c + (1 − c)(1 − ι) = 1 − ι(1 − c)` stays within `[0, 1]`: a degraded act does not become sovereignty-neutral merely because it was cheap, and a costless, maximally false performance registers at full burn. The shape of `d(κ)` carries the same classification as the rates — a constitutive convention of the model, not an empirical measurement.

**Starting coordinate:** a new journal begins at `σ = 0.0` by convention. The starting value is a coordinate for the first entry, not a verdict on a life.

**The halt condition is doctrinal.** The tracker records witnessing per entry (`human_witnessed`); it does not maintain `w` as a separate persistent state, and no tool in this repository declares the halt condition reached.
