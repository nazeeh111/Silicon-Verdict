# Transfer to fresh equal-area perturbations

The two one-tile experiments, their ranking errors and the exchanged paired-screen counts have been inspected. The larger [Mixed and Swapped](../../../asic/mixed/) circuits are also known. Their timing, routed networks and some one-port bare versus filled load comparisons are development data. No translated stream or associated extraction or signed score has yet been made for this test. The only new test is the **pair of unseen translations in each of two known assignments**. No fabricated data or independently sampled circuits enter this study.

## Interventions

Start from the checked separate fill positions in [Mixed](../../panels/mixed/) and [Swapped](../../panels/swapped/). Keep the original bare stream and all device, clock and route coordinates. In each, translate all Metal2 filler polygons by exactly −5 nm (west) or +5 nm (east) along x, one database manufacturing-grid step. Keep every other polygon fixed. No resampling, slack-based edits or thinning. The original nearest boundary distance is 425 nm and Metal2 uses the 1 µm minimum-width option. A successful isolated check does not validate that policy. Verify equality of area, layers and rectangle coordinates, exact byte recovery of the bare source, and eligibility on the same drawing and input register order within each pair.

Use the same two pinned PDK trees, checked 27a deep deck with antenna and density, KLayout hierarchical LVS and all its fault controls, and pinned Magic process as the one-tile corner check. Keep the exact unexecuted capacitor text, physical input digests, failures, warnings and results. Predict that the four copies have no standalone markers, agree on the intended device netlist and reject all faulty ones. If either member fails, report the geometric forecast as failed, keep the two records and separate any diagnostic score from results among eligible copies. If connectivity differs, leave the pair unscored. Verify the full MOS graph correspondence and base pin assignment before using numbers.

## Stimulus

Use every word $w=A+256B$, once per assignment, with all methods enabled by command 0x2f. Feed $w$ to every product register, $B$ to every filter, $A$ to the stationary data pins and hold the product mask at **53,257** (the original target mask). On the launch edge the new words must be

$$
 w'=(AB)\mathbin{\mathrm{xor}}53257,\qquad
 B'=(37A+45B)\bmod256 .
$$

Check each of the 96 data bits before and after the state update. Use the signed changes of all uniquely driven signals with nonzero change somewhere in the 96 immediate data-input cones, including the data registers. Use the same ideal settled, simultaneous convention, clamping, zero-change controls and explicit assumptions as [the earlier plan](../plan.md). Test the functional results and signed gate states against a routed Verilog simulator. The two circuit families have uniform individual input pairs but are deliberately correlated within an input word. They are not 131,072 independent tests of circuits or of process variation.

## Fixed comparison

Rank west then east in case of an exact tie. Compute both full point forms and independently verify the difference by dense rational solves on changed components if the paired assumptions hold. Apply the [paired screen](../paired/plan.md) as fixed, with zero, one, two and four Jacobi iterations. Never choose using overlap, equality or a guessed circuit match. If the labels, mutual graph or anchoring requirement fails, record no paired proof and do not tune a replacement on these cases. Retain the original separate screen. Keep ties out of strict reversal counts and count them as abstentions when testing coverage over all changing inputs.

In **each** assignment predict all three of the following.

1. Some changing word has a strict reversal between the effective diagonal and the full form.
2. The four-step paired screen certifies the unique winner for at least 95% of changing words. Count every unsupported comparison against coverage. One false certificate invalidates the screen.
3. The fixed midpoint has wrong choices on at most one in a thousand changing words.

Report the full fractions including failures. Also evaluate the original printed, incident, ground, lower, upper, diagonal and exact alternatives and the already fixed 0 and 7/16 mixtures on each pair. Do not refit. Report total, mean and worst excess over the full printed model. Compare the fixed uniform and worst-regret choices, and the independent capacitor-box thresholds in the paired plan. Include the unconditioned integer denominators. No change to a real design is recommended from an uncalibrated shift.

A word-specific answer compares choices before layout for different possible workloads. Filler is fixed after manufacturing. No test here establishes an energy or timing effect, physical manufacturability, a safe input setting or an approved carrier submission.
