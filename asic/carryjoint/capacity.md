# A counterexample to the two-credit schedule certificate

The [original experiment](plan.md) predicted a certificate with weights in {0, 1, 2} for every fixed number of private writes. It failed. The original program stopped before producing a joint schedule. The [replay](records/64/original.json) keeps the two missing budgets, their best lower bounds and the exact lane requirements. Source reports come from [six timing queries](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50634784872). No gate sensitization result for this experiment was consulted when choosing a stimulus.

| 64% layout and direction | Budgets checked | Uncertified | Private counts affected |
|---|---:|---:|---|
| Primary falling | 13 | 0 | — |
| Primary rising | 25 | 0 | — |
| Exchange falling | 13 | 0 | — |
| Exchange rising | 24 | 2 | 2 and 6 |

The exchange failed its fanout check. Its scheduling instance is a valid counterexample to the proposed certificate. It is excluded from electrical selection. Replicated placements are dependent, so 73 out of 75 is a finite inventory and no estimate of population frequency.

## A bounded extension

Here a word means a first-zero equivalence class for the carry test. A broadcast supplies the same word to every lane. A private load can supply one arbitrarily chosen word to each lane. A trial includes both normal and bypass evaluations. The objective is bus clocks under this protocol.

Fix a private budget `p` and write `S_i` for the words required on lane `i`. For a positive integer `d`, assign each lane an integer weight `0 ≤ w_i ≤ d`. For every distinct word `x` charge `min(d, sum of w_i over lanes requesting x)`. Denote total charge by `T`. If `b` words are broadcast, they can cover at most `d b` charge. All remaining words fit into private slots whose total available charge is at most `p sum_i w_i`. Thus every feasible schedule obeys

`T ≤ d b + p sum_i w_i`.

A complete certificate needs a list of `b` distinct broadcasts, at most `p` leftover words on every lane, and a price vector proving that `b−1` broadcasts cannot work. The inequality is sufficient for a proof when tight after integer rounding. It need not be tight in general.

On the failed case a post hoc enumeration with `d = 3` found the following separating prices. Lane weights are in wire order. The two-credit column is the maximum over all 6,561 choices, including zero.

| p | Two-credit lower bound | Weights at d = 3 | T | Sum of weights | Three-credit lower bound |
|---:|---:|---|---:|---:|---:|
| 2 | 25 | 0 1 1 1 1 3 0 1 | 92 | 8 | 26 |
| 6 | 17 | 0 0 0 1 1 2 0 1 | 82 | 5 | 18 |

These are derived from the 64% timing directions. They are exploratory. The software must independently verify the feasible schedules and price bounds before a minimum is reported.

## Follow-up locked before the 60% endpoint queries

The retry layouts already exist. Their gate-test statuses, original constraints, slack, fanout and DEF coordinates are available. No held-direction timing queries on those layouts have run at this registration. This is a transfer check across placement density on two more implementations of the same four programs.

1. Apply the unmodified algorithm first. Enumerate budgets from zero through the largest lane requirement count on each layout and sign. Preserve all failures, including an incomplete scalar envelope. Report the original forecast separately.
2. Keep every working two-credit bound and allocation. Only where that bound has no matching feasible witness, maximize the lower bound at `d = 3`. Retain the first maximizing price vector in lexical order and reuse the same deterministic construction and cost model. Stop and report an unresolved budget if no matching witness exists. No further price denominators are allowed in this test.
3. Predict that this combined rule will certify all fixed budgets and a unique minimum across all nonnegative per-trial overheads on each sign of both retry layouts. If it succeeds, publish all commands before computing symbolic input support. Predict zero loss relative to the signed paired cofactor target and at least 10% aggregate clock savings relative to the better pure policy chosen separately per sign and layout. Keep the stable-side-input test and any gaps visible.
4. Always report how often the second stage was needed. If the original rule works everywhere at 60%, the retry supplies no fresh evidence that the second stage resolves a hard case. The two physical layouts are design files only. Bus clocks are modeled transactions and say nothing about energy, silicon speed or adoption.
