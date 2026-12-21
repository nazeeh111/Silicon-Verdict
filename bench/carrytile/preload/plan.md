# Can a different preload make a missed capture visible?

This follow-up starts after the [stopped-clock results](../README.md), the symbolic read-pulse proof and the original [routed port observations](../../../asic/carrytile/direct-observations.md). The two examples in Table 5 have been inspected. We know that the stored result can mask a missed burst in 70 of 792 settings. We have derived the optimization below and worked out its two headline inputs by hand. We have not run the search on the panel or probed a redesigned preload.

## Allowed intervention

Keep each netlist, path selection, register address, carry, branch, launch direction and inhibition flag fixed. For each original pair of words, exchange the two operand bits at any subset of the positions where they differ. Both lanes still load the same Q. This preserves bitwise propagate `A XOR Q` and generate `A AND Q`, hence the integer sum before truncation. In particular it preserves the carry-chain class and the logical endpoint directions for both carry transitions. It need not preserve the electrical behavior of a specific circuit. The test does not compare power or measured delay.

For a 32-bit operand pair, the possible completed words are `A+Q`, `A+Q+1` (both modulo 2^32), zero and all ones. In each byte take the smallest Hamming distance from the candidate preload byte to the four completed bytes. A zero permits an unchanged byte to look correct for at least one command. Define the score to be the smallest of the four byte scores. Report the full vector too. A positive score requires every byte of every completed word to differ from the original state. This auxiliary check does not detect an additional read edge after capture.

## Search and comparators

Use all 99 operand pairs in family and low-one order from [the driver](../../../firmware/carrytile.py), each with both initial carries and four control settings. Report unchanged, complete word exchange and exchanging just the positions selected by mask `AAAAAAAA`, along with the exact score histogram over every possible exchange for each input pair. Report averages of within-pair fractions over the 99 pairs separately from any counts of settings. This is a finite designed panel.

Compute a maximum independently in every byte by trying at most 256 allowed assignments. Break ties by smallest unsigned A byte. For the two Table 5 inputs, additionally require the **same A** and a change of just the top bit of Q. Use a common left byte attaining each individual local maximum for both inputs, breaking ties by the smallest such value. If no common choice exists, report failure of the coupled comparison. Do not substitute an easier pair. Keep the ordinary independent solution as well. The implemented policy uses the joint solution for those two entries. It uses the ordinary solution elsewhere.

Check the separable search by a second calculation. Preserve all original, exchanged and optimized words, four local optima, exact multiplicities at all scores and negative tests. Check exhaustion by direct enumeration whenever at most 12 positions differ. Retain cases that cannot be improved. Predictions before execution follow.

* At least one case must remain at score zero. In particular (A,Q) = (0,0) has no legal swap. The policy cannot reduce the score on any pair. We predict a strictly higher score than each fixed comparator on at least one pair.
* For the two Table 5 settings we predict common A = 0F0F0F0F, Q = 70F0F0F0 and F0F0F0F0 respectively, and optimal scores three and four. Each output byte should distinguish a complete from a missing capture. For the whole panel predict fewer than 70 word-level coincidences between omitted and complete histories. This last prediction is separate from the byte objective.
* Expect exact equality with the original complete **result words** on every setting. Preloaded Q and readback of A are meant to change. Expect no change in the classifications of the timing table under its strict criterion.

## Independent circuit checks

Observe all six existing routed netlists under the original IHP functional models. Collect all 27 forward and reverse readouts before and after the two-edge capture and compare both scans with arithmetic. Observe the selected path pins with the original separate four-edge harness for the full changed-input panel, including held controls. Compare endpoint signs and strict support with the old case and foreseen class. Report internal differences even if the endpoints agree. Keep the matched two-edge and four-edge runs distinct. Any missing run, changed label, failed check or unsupported path must be visible. Retain the raw observations and independent replay.

The proposal is a stimulus optimization for this particular instrument. Stronger visibility of omitted capture under these exact digital checks does not imply a faster adder, a better prediction model, improved silicon reliability or a substitute for calibrated clock capture. Neither the source layouts nor the paper's prior experiment change.
