# Historical check of a frequency extrapolation

This is a secondary analysis of [targeted/fpga-reg-power](https://github.com/targeted/fpga-reg-power/tree/77b3bfb326b52d0519eed9092876e3aeb6ea2b88), separate from every Silicon Verdict circuit. Its published ranking was visible before this plan. We have inspected source metadata, row labels, column headings and spreadsheet formulas. The protocol precedes computing the following comparisons. This is a retrospective test on previously published physical readings, without a prospective claim.

## Decision

The source subtracts reset power from USB input power on 24 development boards running chains of flip-flops. Recalculate the difference per instantiated register at 10, 25 and 100 MHz from raw voltage, current, reset power and chain length. Compare against the stored calculated cells with 0.000001 microwatt absolute tolerance. Do not impute missing or discrepant values. Report any data-quality failures before modifying a rule. USB supply power includes conversion losses, clocks, routing and board loads. Comparing boards with dissimilar chain lengths cannot identify the energy of a single register.

For every unordered pair, which has lower incremental supply power per register at 100 MHz? Compare all strict outcomes. Count ties separately and charge the average of the two costs for a predicted tie. Define excess as the chosen 100 MHz value less the smaller of the two. Report mean excess per pair and per pair of supplier groups, worst case, and the change from scaling the 25 MHz value. As an equivalent description at the fixed requested frequency, divide µW by 100 to obtain pJ per nominal register-cycle. No effect on an ASIC or a single logic element follows.

## Rules fixed for the replay

* Multiply 10 MHz power by ten or 25 MHz power by four. Use the latter as the designated baseline. Also take their arithmetic mean.
* Fit a constant additive correction to the baseline on other boards. Because the adjustment is shared by both competitors, it must preserve the baseline order. Use it as a negative control for model accuracy versus decision loss.
* Regress the residual from the 25 MHz baseline onto the two training-standardized covariates 4P25 and 4P25 − 10P10. Standardize with population variance among training boards. A zero-variance column is zeroed. Fit least squares with a unit penalty on both coefficients and an unpenalized intercept. Evaluate absolute errors and decisions without truncating negative predictions. No searches over penalties, transformations or exclusions.
* The development folds for each pair exclude **both** suppliers represented in the pair. Reuse a fit only when the excluded sets are identical. Group by the source's device order, keeping rows 1–6, 7–12, 13–17, 18, 19–21, 22–23 and 24 in separate blocks. Treat these as design-family blocks, not verified corporate lineages. Preserve same-block comparisons. Calculate a leave-one-block-out range by excluding all evaluation pairs touching one block at a time without refitting. This is descriptive sensitivity. Neither board pairs nor fold predictions are independent replicates.
* Repeat the sign and excess summaries for each raw input reading treated as perturbed over a hypothetical box of ±0.005 V, ±0.0005 A, ±0.0005 W reset. Hold predictor decisions at their point values and classify 100 MHz truth only when the resulting target ranges are disjoint. These numerical assumptions are a stress test, with no instrument calibration or confidence level implied. Report the denominator.

The [original ODS file](https://github.com/targeted/fpga-reg-power/blob/77b3bfb326b52d0519eed9092876e3aeb6ea2b88/docs/power_data.ods) has SHA-256 `3f6b7f8c5a71bbbe61ca420a0f347c39ecde1f9618cdcc16bff51643c716b264`. Keep the original upstream. Publish only an independent parser and aggregates. The experiment does not supply a training set for Silicon Verdict timing.

## Missing source values before model fitting

The strict import stopped at source board 14, Nandland Go Board. Its 10 and 100 MHz input readings and corresponding computed cells are empty. Inspection of all other numerical cells found no other missing blocks or stored-result discrepancies at the stated tolerance. This was discovered after commit [9da61d7](https://github.com/nazeeh111/Silicon-Verdict/commit/9da61d7f98d48459f13d3120d2ca4557950d3bb2), before fitting or scoring.

Omit this board from both training and evaluation, keeping 23 complete boards and 253 unordered pairs. Preserve the original group indices and all statistical rules. This exclusion also removes the only iCE40 entry, so even family-specific comparisons to the prototype would have no basis. Do not infer the missing results from a different frequency or an upstream rank table.
