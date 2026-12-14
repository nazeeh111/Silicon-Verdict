# Could a single period distinguish two implementations on both copies?

This test follows the [monitor intervention](../intervention.md). Before writing the search we know that all four new six-lane banks clear the static control screen at ±25 ps. The original binary versions have at least one blocked lane in every bank. We have seen the earlier SV1 [paired](../../../characterization/paired/plan.md) and [cross-map](../../../characterization/crossmap/) results. We have checked the four netlists on the reference workload. The new limiting-path activation test is separate. We have not enumerated these prototypes' paired routes, selected any of their input triples or seen their case-constrained STA answers.

## Population and score

Use both whole Johnson layouts from runs 49252989955 and 49252994441. At command 0xd0 compare the direct recipe to the textbook and graph recipes separately in Add, FIR35, Sub and FIR57. Keep all eight comparisons. Use the same old 16-bit word (A in the low byte), single flipped bit and observed result bit in all four lanes of a comparison. The bit must change and each route must have a unique changing input and provably constant side inputs at every gate, under the previous three-valued test. No conditioning on later timing. Count every eligible ordered triple including both transition directions. Independently verify all selected vectors on the complete gate circuits.

For each corner use SDF intervals for register-to-register period as in the original [transition study](../../../characterization/transition-protocol.md). Keep conditional arc alternatives, base uncertainty 250 ps, and the maximum held-command control period C from the original static report of **that** layout and corner. Given assumed faster implementation F and slower S, let L and U be the interval endpoints and i the copy index. Define the following signed margins in femtoseconds.

* Control gap H is the minimum L over all four lanes less C.
* Common gap W is the lower of the two S lower bounds less the larger of the two F upper bounds. This tests whether a common clock setting could distinguish the implementations at that corner.
* Matched gap P is the smaller of L(S,i) minus U(F,i) over i. It allows the setting to vary with copy.

Every policy selects **one** triple and ordering per comparison. Minimize each margin across all three corners before combining them. One corner may have a different usable period from another. Allow independent bounded perturbations of ±25 ps on each estimated period, including C. The primary score is min(H,W). It must strictly exceed 50,000 fs. Also show 0 and 50 ps sensitivity. With this rule, a positive result at radius r allows the open period interval above max(C,max U(F))+r and below min L(S)−r at each corner in this idealized threshold model. Give its midpoint and half width, including half-femtosecond values. A further independent clock-setting error has to fit within the half width. No clock, monotonic transfer function, device or delay model is qualified by this calculation.

## Four choices at equal verification cost

1. **Common** maximizes min(H,W), the primary selection.
2. **Matched** maximizes min(H,P), the original paired policy.
3. **Ignoring controls** maximizes W.
4. **Uniform** takes one uniform draw among eligible triples in lexicographic order by observed bit, flipped bit, initial word. Use Python Random(774020 + 2j + a).randrange(N) where j is the zero-based task index in the order above and a is zero for textbook and one for graph. Choose the better ordering under the primary score for this draw. This is a descriptive input control, not a random sample of designs or devices.

Break all ties by Direct faster, then lower observed bit, flipped bit and initial word, in that order. If no triple exists, mark the comparison unavailable for all policies and count it as unsuccessful. Publish all census counts, selected routes, margins and forecasts in Git before running new timing queries. Report overlaps. Each policy is charged one quartet × three corners per available contrast even when identical queries can be shared. Do not choose a replacement.

## Independent endpoint and possible failures

For each choice, reconstruct the constrained period with the pinned instrumented OpenSTA, netlist, SDC, nominal SPEF and corresponding corner library. Use a fresh process per unique query, fix the stable side pins and match every ordered pin and transition exactly. Require a deliberately inverted direction to fail in the full gate test. Missing, divergent or disputed results get no credit. Keep them in every planned denominator. Recompute every score using the same predicted ordering and point periods from this second tool calculation. Count successes for the primary score fixed above. Additionally report where both calculations pass that rule, disagreement, the stricter interval that works in both models, and matched-only clearance. A conflicting order may be described but cannot win for the prediction. No new selection based on these answers.

These known practice designs and calculations are development evidence. A positive result concerns only a specified stimulus, bit and pulse protocol. Even when all tested models agree it does not establish a physical failure, monotonic behavior, die yield, an achievable measurement range or a general speed advantage. Pulse reception, other bits, baseline and reference readback, repeatability, setup, hold and environmental calibration still require independent testing. The data never enter the original acquisition forecasts or authorize a submission.
