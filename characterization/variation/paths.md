# Does a change of winner persist when path devices vary?

This is a prospective numerical experiment on **old designs and old timing labels**. We know the [static screen](../../asic/fourway/support.md), earlier transistor studies and the [variation controls](README.md). We have examined the static scores and signal paths used to construct these forecasts. We have not run the new path circuits. The distinct units below are computational inputs. No board, fabricated device, instrument, measured variance or production yield is involved.

## Contrast and sampling

Compare Binary and Skew for `(21A + 25Q) mod 256`. Binary is a conventional construction. Skew is a strategy proposed during the model-assisted design session. They share the same state transition and have two copies per assignment. Also retain Direct and Signed in every circuit. Compare the **slower of the two copies** of each method. Report all four alternatives even if the primary pair ranks poorly.

Use the 818 registered word and output-bit pairs with a sensitized path on all 16 lanes across both assignments. These are a restricted subset of the 65,536 input words. At each corner calculate Binary's minus Skew's maximum conditional setup time, separately for original and exchanged. A stable reversal means that all three corners point in one direction on one assignment and all three point in the opposite direction on the other. There are 248 such pairs. Its strength is the least absolute lead across the six contexts.

1. **Reference** a is the smallest pre-existing SHA-256 draw over all 818 rows, independent of score. It happened to have a reversal. This one deterministic reference cannot estimate prevalence. Do not pool it with the adversarial extremes.
2. **Largest** b maximizes the strength of a stable reversal among remaining words. Break ties by the same digest and then the row name.
3. **Closest** c minimizes that strictly positive strength among remaining words. Apply the same tie rule. This arm is selected for sensitivity. There is no claim that corner-invariant direction requires useful margin.

| Arm | Probe | Minimum setup lead over six contexts | Original typical Binary minus Skew | Exchanged typical Binary minus Skew |
|---|---|---:|---:|---:|
| Reference | w47102-4 | 63.931 ps | +393.767 ps | −84.188 ps |
| Largest | w12610-4 | 86.140 ps | +535.090 ps | −124.888 ps |
| Closest | w57794-4 | 0.183 ps | +465.665 ps | −0.183 ps |

These three labels concern bit 4. They do not broaden coverage to new functions. Static predictions are calculated twice. The first includes launch, capture, setup and clock terms from the conditional setup report. The second subtracts arrival at the launching Q pin from arrival at the end D pin in that very same report, isolating the propagation comparison. Preserve both rankings.

## Scope of the circuit

Take all eight path slices in one assignment and arm simultaneously. Recheck their ordered pins, nets and rising or falling directions with the underlying typical OpenSTA reports. Retain the actual combinational standard-cell implementations of every traversed gate and distributed RC of every traversed signal net from Q to D. Preserve coupling between retained wires. Ground coupling to cut nets. Replace each cut receiver with the corresponding typical Liberty input capacitance. Drive each proven stable side input from its settled level. Reject shared gates, reused changing signals, unknown logic or a side wire intersecting a driven path.

Drive ideal sources at the original Q pins. Each linear input ramp crosses half the rail at 600 ps. Set its half-duration to five sixths of the reported 20–80% slew, rounded to the nearest femtosecond. The extracted wire loads remain. There is no driver resistance at the Q source. Omitted switching logic, launching flops, capturing flops, power impedance, clock trees and controls are outside this experiment. An earlier D crossing cannot by itself establish an earlier reliable capture. The comparison isolates a particular propagation component of a registered decision.

Use 25 °C, 1.20 V, the nominal parasitic network, and distinct model families from the control trial. Use the original typical card, the typical statistical card and the typical local mismatch card with `mm_ok=1` at all MOS calls. Do not combine the last two. All cells within one solve use the same selected card. Include two independent copies of the pilot's five-inverter monitor, with a single common input and 3 fF loads. They must agree within 1 fs on both delays for each nominal and common draw. At least one delay must differ by more than 1 fs on local draws. A failed control withholds the entire affected panel from a positive joint result.

## Frozen jobs

Set the seed both during startup and as a circuit option. Run the nominal control once per numerical setting using seed 1013. The two varying cards use the same list of 24 distinct integers. They are one plus the first 12 hexadecimal digits of SHA-256 of `sv-variation-paths-v1/i` reduced modulo 2,000,000,000, where `i` runs from 0 to 23 in unpadded decimal. Repeat the first seed at the end of each list. Each call starts in a new process. Require exact equality of the retained numerical waveforms on repeats. Exclude duplicates from all denominators. The common index is computational blocking and is not a shared die or an assertion about identical physical transistor mismatch between layouts.

Run at maximum steps 5 and 2.5 ps with relative tolerances 0.0001 and 0.00002, respectively. The total is 102 transients per circuit, six circuits and 612 calls. Freeze the circuit and startup digests, selection, roles, exact setup and propagation forecasts, directions, seeds and control checks before these jobs. Retain failed jobs. Retry the same inputs on an infrastructure failure only. Any correction to the protocol needs a separate public record.

## Readout and decisions

Record the two monitor outputs and their source and all eight Q and D voltages to 4,200 ps. Require time coverage, valid diagnostics, correct rail states before and after switching and exactly one half-supply crossing of each Q and D in its stated direction. Require the interpolated Q crossings within 1 fs of 600 ps. Withhold rather than impute a missing edge. Enclose each D crossing using the adjacent solver samples and round outward to femtoseconds. Subtract the ideal 600 ps launch. Take the hull over both settings. Report interpolated differences between settings as diagnostics. These bounds describe the saved trajectories. They are not proofs about continuous transistor solutions, model uncertainty or silicon.

**Primary forecast.** On b, both nominal assignments and every paired seed index on each varying card will give a strictly earlier worst-copy D crossing for Skew on original and for Binary on exchanged. Strict means upper bound strictly below the competitor's lower bound. One forced opposite direction refutes the corresponding all-cases prediction. Missing, overlapping or vetoed cases cannot count as confirmation. Report both per-layout counts and joint counts. Report every arm identically. A secondary expectation is that the narrowest setup reversal on c may be less stable, although the propagation gaps can be different.

For every arm, card and assignment count strict ordering reversals among all six pairs relative to each static rule and across assignments, retaining overlaps. For each fixed choice the smallest possible excess delay is its lower bound minus the smallest rival upper bound, floored at zero. The largest is its upper bound minus the smallest rival lower bound, also floored at zero. Keep the chosen method out of the rival set. Report the sum over both assignments for each seed, distinguishing direct synthesis, all fixed rivals, conditional setup choice and Q-to-D choice. Report counts and ranges across seeds, never a die-level confidence interval. The static selection and one example of each kind preclude an estimate of the relative quality of model and human designers.
