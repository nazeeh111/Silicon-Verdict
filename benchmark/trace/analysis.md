# Reading the carry transfer comparison

Read the [registered plan](protocol.md) and [engineering changes](development.md) first. These conventions make the planned analysis executable. They were specified while the prior and mapping jobs were running, before any held-out orientation was placed. We have seen some initial failure status and some of the pairs with proxy disagreements.

## What the scores mean

For one implementation under one orientation, multiply the LEF area of all placed cells in square nanometres by the largest required setup period over TT, SS and FF in femtoseconds. Report the larger of the two products. Divide by $10^{12}$ for square micrometres times nanoseconds. A low score is desirable. Include wrapper, repair, launch and capture cells. Exclude the nominal unused die footprint. The setup period incorporates a 100 ps allowance. The register-to-register analysis does not replace assessment of the external launch path or power delivery.

Use separate columns for the pilot's `depth` construction heuristic and the best `logic_depth` found by synthesis. Use the three-seed median FPGA estimate in kHz, inverted as a rational number. Period, depth, area, ticks and the area-period product are integers. A pair that is tied on one criterion and strict on another is never called a reversal of those two criteria. For the stress draw, if two other criteria show both strict directions then the pair counts once. A group of identical programs contributes one point to fitting and pair counts. Restore all generating policy names when reporting choices.

## Eligibility and history

Display the unfiltered numerical comparison whenever the full data are available. Identify any task in which any routed candidate, even a losing one, fails the engineering rule. Separate the all-clean subset and withhold any claim about the complete engineering-qualified comparison if a required task fails. Mapping-only load flags remain visible as pre-repair diagnostics. The register checks, simulation and signed margins must still be recovered exactly. Primary transfer on cin-32 uses strict inequalities in both orientations, including direct synthesis and the additional sparse comparator. Report ties due to source identity explicitly. Compare to each fixed non-neural method and also to all other proposals, including the source ridge. No unique winner can be inferred from shared source bytes.

The regression has four parameters. For each validation fold, recompute the entire model on the remaining widths. The loss is evaluated per omitted task and averaged over the 14 held-out decisions. Ties among regularizers favor the simpler fit. An infinite penalty can therefore legitimately return the unmodified baseline. Choices for prior examples are cross-validated diagnostics. They do not enter the prospective loss.

## Uncertainty

Keep the three arms separate. A task's paired change is selected fractional regret from the fitted model minus that of the uncorrected mapped product. A negative change favors fitting. Report every change, the arithmetic mean, median, worst regret and the number of wins, losses and ties. Report ties in cost separately from identical choices.

For the reference arm, enumerate the $6^6=46{,}656$ ways to take two widths without replacement out of four within each operation. Calculate the mean paired change over the twelve selected tasks for every such sample, using the same fixed model and all the realized routes. Report the 2.5% and 97.5% empirical order statistics, the full range, the chance of each direction under this finite sampling rule, and the observed sample's location. This is a sensitivity distribution over reference sets conditional on the fixed panel and observed simulator outcomes. It provides no confidence interval for arbitrary circuits, models, dies or foundries. No selection uncertainty is estimated by resampling copies, corner reports or placement seeds. When eligibility is incomplete this distribution is a numerical diagnostic only.

Compare the area-period ranking between the two pin directions, before and after layout, and against each early proxy. Report within-task pair counts, ties and the extra product paid by the chosen implementation. Cost estimates derived from reported slack apply at the report precision. No routing uncertainty estimate may be interpreted as process variation or as measured energy.
