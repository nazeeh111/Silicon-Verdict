# How much error can the policy comparison withstand?

This supplementary question was written **after** the [four-term predictions](https://github.com/nazeeh111/Silicon-Verdict/commit/cb553b0fd4b65b3f2824a6cedb12e2eb58763729) and the start of routing. The four changed selections are known. We have seen the complete prior three-term results and the four-term synthesis data. We have not read the new routed periods. This is an additional sensitivity analysis. Keep the primary [plan](plan.md), all choices and all exclusions unchanged.

On each complete task hold the two chosen programs fixed. Measure the difference between their worst losses, with the mapped choice first and fitted second. A positive difference favors the fitted rule. Perturb the routed periods, recomputing the fastest program separately in every setting after every perturbation. Allow ties. The two losses on one task must use **the same perturbed table**. Two copies of one decision always have difference zero.

## Error models

Use each radius 0, 2, 5, 10, 25 and 50 ps per period. Compute a sharp interval for the paired difference at each radius, allowing one bounded additive error per group.

- Group source files separately or tie the errors of all programs with identical mapped-file digests in the same task.
- Within each of those groups, either permit a distinct error for every setting, share it across corners at each pin assignment, share it across pin assignments at each corner, or require a single error everywhere.

Cross the two options with the four setting partitions. Do not pool physical observations or estimate the probability of a reversal. The same mapped input does not guarantee identical downstream data. These constraints only test how error dependence changes the comparison. Under each model, task errors may vary independently, so the exact equally weighted mean interval is given by the means of the task endpoints. Identify conditional averages if any task is missing.

## Witness calculation

Write A and B for the mapped and fitted choices. A loss is the largest period difference from a competitor k in a setting c, including the choice itself. For the upper endpoint, try each (c,k) for A as its witnessing difference. Subtract **every** possible difference for B and take the smallest resulting value. For that fixed witness the coefficient of each unknown error has one weak sign across all the subtractions.

To see this, subtract the competitor's group indicator from A's group indicator in the specified setting. A coefficient of +1 there can never become negative when we subtract a B comparison. Similarly a coefficient of −1 cannot become positive. For a zero coefficient, groups of B can only decrease the difference and other groups can only increase it. This last step uses the same partition of settings for each program. Assign the corresponding extreme errors. This maximizes all the subtractions simultaneously for that witness. Maximizing over the witnesses gives the exact upper endpoint. Swap A and B and negate to obtain the lower endpoint.

Return a checkable table realizing each bound. Compare to independent exhaustive enumeration on small examples, including tied decision identities, aliases, zero errors and reversals of the worst setting. For a nonzero initial difference on a changed task, find the first radius at which zero is feasible. A fixed witness has integer intercepts in femtoseconds and slopes in {0, 2, 4} when evaluated with the maximizing signs. A finite first zero therefore lies on a quarter-femtosecond grid. This is a property of the arithmetic on reported values. It conveys no physical precision. Report no finite threshold if a constant inequality rules it out for every witness.
