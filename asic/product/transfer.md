# Can a timing residual transfer with the same clock constraints?

An additional predictive check follows the [four interval calculations](derates.md). It uses the 96 local arithmetic setup paths from each corner of the **known** two-tile SV5 DSP macro as training data. The interval pilot is known. Five one-tile layouts and their prior path studies are public. They are a sensitivity set only. The two new compiler layouts have been requested but no corresponding STA results have been inspected. No product macro has been built. Issue this method and the fitted parameters before reading any of those endpoint observations.

The target is the signed residual of a recomputed maximum setup requirement **on the reported path** with the same original SDC and nominal SPEF. The estimator consumes the actual path identity. It has no independent ability to find the worst path, predict an unseen route from RTL or infer a silicon period. The target is simulated. Report each result in that evidence class. Fitting these data will never populate the hardware optimizer.

## Comparisons

Use five period estimates in femtoseconds. The first four use the upper endpoint of each original interval. The fifth adds a signed prediction to the scaled upper endpoint. Fit one ridge model per corner. Fit no coefficient on transfers. Use all 96 rows with equal weight. No intercept penalty. Penalize each of the following five coefficients by one in a sum-of-squares objective with these fixed scales.

1. The scaled upper endpoint divided by 1,000,000.
2. The scaled interval width divided by 100,000.
3. The modeled common clock correction divided by 100,000.
4. The number of common clock entries divided by ten.
5. The rounding allowance divided by 10,000.

Exclude observed STA delays, target slack and computed STA pessimism removal from the inputs. Solve in exact rational arithmetic and round the signed correction once to the nearest integer with halves to even. Freeze the parameters, design names, code and training data digest before any test use.

For each assignment and corner score mean and maximum absolute error and signed mean error on all 96 data endpoints. The primary comparison is mean absolute error versus the scaled upper endpoint. Compare with all other estimates too. Take the largest predicted and observed endpoint requirements within each word and the larger of the two replicas for each method. Count method-pair reversals and ties separately. Evaluate the cost of a strict choice as excess period in femtoseconds and percent of the better observed period. Report both copies and unfavorable examples.

For the two compiler assignments use the three comparisons specified in [the original arms](../deployment/records/panel.json). Keep each assignment separate. Their six programs are the same and sample dependence precludes pooling for an interval. For the new product macro, compare all three pairs among the frozen selections, taking 16 endpoints per copy. For the five one-tile sensitivity cases tabulate all endpoint errors and only compare the fixed same-function pairs listed in their original arm definitions. Keep any unqualified route out of the eligible comparison, and disclose it. A result on the gated paths is a check of the reconstruction method on a new implementation under the same libraries. It establishes no physical improvement.
