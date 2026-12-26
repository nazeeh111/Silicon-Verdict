# Does a timing correction transfer from addition to signed filters?

This is a prospective test on new circuits. We have seen [three-term timing](../fanout/) and the [four-term accumulator result](../accumulate/). The earlier correction changed four decisions out of 24 and all four reduced modeled loss. One task supplied over half the difference. A result on another version of the same adder could exaggerate transfer.

Keep that selector fixed. Give it a different task, namely picking a full-precision filter implementation **before either pin assignment is placed**. Compare with strong alternatives on exactly the same designs. Retain adverse, null and incomplete results. The study concerns transfer from synthesis to a particular routing and timing model. No selection rule here has seen a manufactured device.

## Input family

The 24-bit port carries four independent six-bit unsigned samples in order of increasing significance. The output is the ten-bit unsigned offset encoding of

`y = a x0 + b x1 + s b x2 + s a x3 + 63 sum(max(0,-ci))`,

where `c = (a,b,s b,s a)` and the last sum runs over those four signed coefficients. Negative terms can be implemented by complementing their own six-bit sample, then multiplying by the absolute coefficient. The offset removes any need to clip or wrap a negative output. This is the computational kernel with four samples presented together. No sample delay memory, scaling or rounding is included.

Use every **unordered** pair of distinct coprime positive magnitudes for which the peak output needs ten bits and fits in ten bits. The peak is 126 times the sum, so the sum must be 5 through 8. In increasing order of sum then smaller magnitude these are

| Pair index | Magnitudes | Peak |
| --- | --- | ---: |
| 0 | 1, 4 | 630 |
| 1 | 2, 3 | 630 |
| 2 | 1, 5 | 756 |
| 3 | 1, 6 | 882 |
| 4 | 2, 5 | 882 |
| 5 | 3, 4 | 882 |
| 6 | 1, 7 | 1,008 |
| 7 | 3, 5 | 1,008 |

For each pair use both assignments to inner and outer samples, both signs for the inner coefficient and both symmetric and antisymmetric forms. Keep the first coefficient positive. Bit 0 of the variant index exchanges the two magnitudes. Bit 1 negates the inner coefficient. Bit 2 sets `s = −1`. Label the resulting 64 tasks `f0v0` through `f7v7`. Treat each set of eight as one related family. Swapping inputs and complementing lanes can transform these variants into one another. We will report every family separately, the range of leave-one-family-out means and the worst family. We will not use 64 independent draws for significance tests.

This is a defined finite population. Earlier [two-input filter](../../mirror/) studies used two live bytes. The present family uses four independently varying samples, different weights and a packed sample order. It retains the three-byte wrapper and pin order of the first compressor tasks. In particular the physical pin interleaving remains byte-oriented, even when a sample straddles a byte boundary.

## Candidate menu

Keep these labels in the following order for mapping identical sources to one job and for breaking exact decision ties. Preserve all label-to-source and source-to-netlist aliases. Distinct source texts are the population for each decision. Repeated mapped files will be counted separately and disclosed, including how the error calculation changes if those files share a perturbation. Do not count repeated policy labels as additional proposals.

| Label | Construction |
| --- | --- |
| direct | Four constant products in a synthesis expression |
| balanced | Four products, added in opposite-end pairs, then combined |
| folded | Sum the two samples of equal magnitude first, then form two constant products |
| digits | Sum binary shifts of individual samples, using 8 minus 1 for a factor of 7 |
| csa | Two conventional 3-to-2 carry-save steps over the four weighted words |
| majority | Factor opposite pairs into XOR and twice their AND. Reduce both shifted AND terms and the outer XOR using majority carry, then add the remaining inner XOR |
| coupled | Multiply the sum of both paired sums by the smaller magnitude and add the excess weight on the larger pair |
| weave | Interleave uncombined shifted sample rows by shift and input, reduce groups of three in parallel, and finish with a two-row sum |
| contract | Use the compatibility search in the majority construction |
| sparse | Same substitution with the released Trace-RTL-1B policy |
| dense | Same substitution with that policy switched off |
| shift | Same substitution with shuffled routing of policy inputs |

The first six are conventional design controls. Coupled and Weave are architecture proposals from this GPT-6 development session. They combine established ideas. There was no blinded tournament among language models. For the four substitutions use the [locked first search](../frame.json) for two AND terms with phase zero. Expand the exact Boolean graph across ten columns. Give it two pairs of operand rows shifted left by one bit and the unshifted outer XOR. This embeds two real partial carries. Prior solutions and potential aliases are already known. This is a test of **reuse**, with no new policy training or claim of independent model authorship for each filter.

## Formal and physical evidence

A local feasibility exercise used a folded expression and an independent signed reference without computing timing, area or routes. A direct SAT comparison timed out on the first coefficient example. Treat that as a limitation of the proof strategy. Use a complete check of **all 16,777,216 input words** for each source, mapped implementation and each routed implementation. The scalar reference must use signed coefficients and the fixed offset. Cross-check encodings on directed and mixed vectors and require a changed output to fail. For the registered designs check the two-bank latency with reset inactive. Reject any unresolved dependency on initial state, another input word or an unsupported primitive. A SAT check on fixed inputs or ordinary simulation cannot substitute for the complete check.

Run the [existing transition stimulus](../vectors.py) on the 24-bit port, including 4,096 mixed Icarus trials and the 65,536 simultaneous transitions from complemented input to target. Apply the [same mapping](../engine.py), [clock recipe](../fanout/recipe.py), [SDC](../design.sdc) and [route script](../route.tcl) as for the prior clock study. Keep the original 20 ns analysis period, 100 ps setup uncertainty and 30 ps hold uncertainty. Verify the mapped file again before routing. Use both opposite pin placements and all three Liberty corners per implementation. Verify the full ten-endpoint setup and hold tables, routed pin positions, SPEF resistor connectivity, signal annotation, clock tree, electrical checks, antenna report and detailed-route markers. These isolated model blocks do not undergo foundry signoff.

Commit this registration before a scoring run. Commit the population before mapping. Archive the source and map audit before publishing the forecast. Keep routing disabled until the forecast and all policy decisions are public. A tool, runner or verifier interruption permits a documented repair and identical design inputs. Do not change the candidate menu, objectives, timing constraints or process after looking at scores. Report any qualification failure. A missing or failed source makes its **whole task** unresolved for the primary comparison. Give descriptive values for the complete subset but never silently shrink the denominator or declare the full prediction supported on partial data.

## Decisions fixed before mapping

For periods `T(j,c)` define the loss of a single implementable choice as

`R(j) = max_c [ T(j,c) − min_k T(k,c) ]`.

The six settings are typical left and right, slow left and right, fast left and right, in that order. For every policy report the mean of this loss, the maximum, exact minimax hits, wins simultaneously in every context, cases exceeding 50 ps, and mean excess over the smallest possible fixed-choice loss. Attribute each changed choice to its source and mapped file. Give costs in ps and compute all decisions in exact arithmetic.

* **Primary.** Compare minimum typical mapped period with the earlier [three-term residual fit](../accumulate/learn.py), using the previously selected penalty 1/256, the same eight features, the same 32 training tasks and 198 sources, six fitted columns and no retuning. Choose the smallest predicted `R`. Predict strictly lower mean loss for the fitted rule. Report less, equal or greater, including every changed choice. Equal weight over 64 tasks is also equal weight over the eight complete families.
* **Updated fit.** Include the 24 four-term tasks and their 190 distinct sources as additional, equally weighted training tasks. Use the same penalty on the combined summed within-task objective. No filter enters either fit. This tests whether adding the intervening cohort helps.
* **Conservative choice.** For each source take the larger of its predicted losses under mapping and under the updated fit. Choose the smallest of those values. This guards against a correction that overshoots. For any one setting and competitor the period difference is affine in a mixing weight between the two forecasts. Maximizing over the weight in [0,1], all settings and all competitors therefore gives this two-endpoint rule exactly. It accommodates a different weight per setting, shared across candidates of that setting. It gives no guarantee outside the modeled range.
* **Other controls.** Compare Direct, the shortest unit-delay settling time, the least mapped area, the fastest mapped among just the six conventional sources, and the fastest among those six plus Sparse. Also report the oracle among conventional sources with all six outcomes available. Make clear when a policy chooses a different label for the same physical map.

Only the first comparison is primary. We have seen earlier positive, negative and unchanged outcomes elsewhere. A close or negative result remains part of the public test.

## Pair sampling and sensitivity

Census every unordered pair of distinct sources within a task. Before looking at routed results take the [first three hash-ordered pairs](../choices.py) using the pair index, variant index and canonical method names. These controls are independent of the scores. Among remaining pairs where integer settling ticks and ideal mapped periods have strictly opposite orders, choose up to three by largest ratio disagreement as in the earlier study. Tabulate the eligible counts. For all, reference and stress groups separately, compare the mapped direction with the larger of the two routed typical periods per source. Count strict reversals, strict reversals wider than 50 ps at **both** stages, ties and unresolved pairs. Never use the stress subset to estimate population prevalence.

For the primary paired loss difference (mapped choice minus fitted choice), reuse the [exact offset analysis](../accumulate/sensitivity.py). The same realization perturbs both rules and the competing minima. Use the previous eight dependence patterns at 0, 2, 5, 10, 25 and 50 ps per estimate. Recompute sharp bounds across tasks with offsets independent between tasks. Report the first possible zero separately under independent source and context errors and under one shift per source across settings, when it exists. Error budgets are deterministic sensitivity parameters. They do not assign probabilities to chip outcomes. Signs, null choices, ties, failed runs and all costlier choices stay in the record.

No FPGA, physical chip, third-party replication, expenditure or submission is involved. The manufacturing hold remains in effect.
