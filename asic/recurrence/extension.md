# Can another reachable state expose the DSP comparison?

This is a follow-up after the [first six screens](records/feedback-screen.json) and the [first conditional results](records/feedback-evaluate.json). The three DSP trials in that experiment failed its joint criterion. The largest alternate win in the conditional model was insufficient to justify changing the original rule. We keep every earlier result, including absent paths. No silicon or board data have been collected.

## Extend stimulus coverage and test the actual controls

Use the original two-tile DSP GDS, without layout changes. The reference draw, largest-loss pair and model-proposal pair keep the same roles. Retain the two identical capture commands with operands held fixed. In a new, separate table compare the following four cases.

| Reachable transitions in each lane | Reference timing |
|---|---|
| All 2,048 single-bit transitions | Original held-command setup maximum |
| All 65,536 ordered states | Same maximum |
| All 2,048 single-bit transitions | Actual switching controls |
| All 65,536 ordered states | Actual switching controls |

First re-derive the original single-bit results and require exact agreement. Then allow the remaining state pairs, still requiring a changed output and **one identical launching bit on the four target paths**. Other bits may toggle. Propagate a ternary stability guarantee from every simultaneously changing state bit through the whole directed cone. Require one switching input and proven stable sides at every gate on the selected route. Endpoint equality alone is insufficient. Distinct switching paths to the same output, including hazards from changing off-path pins, preclude certification by this sufficient test. These calculations cannot certify analog behavior.

At each trial, the echo D is a function of fixed A. Each XOR's next D flips exactly where A has a one. Count moves 000 to 001 and D moves 001 to 011 in the pulse monitor. Require support for the actual toggling reference arcs and retain both copies, every switching bit, and the monitor. Use the same logic stability certificate. Reproduce the control chains in a full gate test. Query OpenSTA for each actual combination of reference bit, polarity and settled side inputs, verifying the exact directed path. If equivalence across the other inputs is not proven, split the case or leave the trial unresolved. Zero changing XOR bits still requires a successful echo, both XOR readbacks and pulse-count check.

Use the original reference in the first two rows. In the other two, use the larger of the switching references' SDF upper ends and their exact OpenSTA requirements in each corner. This common conservative limit applies to both estimators. No estimated change in global uncertainty is allowed. Keep the original SDF scoring, both copies, all three views, the strict 50 ps separation for two 25 ps radii and the same tie-breaks. In addition, report the original choices with the changed control only. Never treat the reduced number of changing bits as permission to ignore a failed physical reference.

## Sequence and interpretation

Fix this protocol before opening multi-bit timing or conditional control results. Freeze the best SDF trial in each row and arm before any new conditional **data** queries. Include nonpositive and missing choices. Describe overlap with the first three known trials. Compare the two estimators separately and together. Exact conditional matches must reproduce every pin and direction and pass uncut-gate replay with adverse controls. Count unresolved pairs and individual bit stimuli, keeping dependent cases together. Publish the full search space or a deterministic way to regenerate its paths and membership.

This study measures assay feasibility on disclosed models. It can identify a testable conditional transition, a confound or an endpoint disagreement. It cannot validate model accuracy on physical samples, estimate a population improvement, or justify submission. A new campaign on integration geometry must have its own freeze and test budget.
