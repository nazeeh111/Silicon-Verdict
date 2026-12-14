# Scoring details fixed before the first new tool trial

[Main protocol](plan.md) · [Earlier training table](../mirror/records/placements.csv) · [Compiler](rewrite.py)

The two task lists stay in their published order. This specification fixes how to handle ties, missing cells and mixed tool warnings. It derives no rule from new synthesis or placement. The ordinary sample is the primary cohort. The stress group is separate and descriptive.

## Eligibility

The earlier opposite-placement study excluded a task after a routed signal split into disconnected components in its SPEF. For this study independently match every signal terminal against DEF, check the extracted graph including interior nodes, and inspect explicit annotation messages for every view. A placement fails if a signal differs, diverges into disconnected components, lacks annotation or has an unaccounted check, negative setup or hold slack at 20 ns, electrical violation, antenna count or detailed-route count. Retain all warnings. The path reader also checks 24 registers, the eight endpoints in each direction, fixed pins and the map and routed SAT proofs with their expected failing controls. Damaged or absent provenance halts publication of a score. Missing placements are not an invitation to rerun with a different seed.

These criteria govern both **routed** views. Before placement the ideal-wire prediction can itself report electrical violations. Show those separately and retain the forecast unchanged. A second, stricter coverage count also requires that every ideal-wire candidate pass electrical limits. Never use outcomes from a placement to replace a forecast. The outcome of a method is the larger typical period for its two qualified placements, in whole femtoseconds. Unqualified observations stay in the released tables, labeled explicitly. The primitive truth table and reconstructed nextpnr path sums are additional data integrity checks. Physical timing, speed limits and comparisons between processes lie outside this analysis.

## Policies and disagreements

Each fixed method chooses its own output. Unit-delay settling, mapped logic depth, mapped ASIC period, median FPGA period and FPGA LUT count each choose the first minimum in method order. Only the last two need FPGA mapping and only median period requires FPGA routing. The ASIC forecast uses the ideal-wire netlist. Deploying any choice costs two ASIC layouts per function. The audit acquires all 18 layouts for that function.

Count the 36 unordered comparisons of the nine labels within each task. Keep duplicates. At each pair of prediction stages classify a comparison as strict agreement, strict reversal, tie in only the first, tie in only the second, tie in both or missing. Show denominators for both strict comparisons and all comparisons. Tabulate orientation sensitivity and agreement with the larger of the two periods separately. Count unique sources, ASIC maps and FPGA networks within a task. A source alias is an identity check, never independent corroboration.

## Uncertainty and failure

Use tasks as resampling units. For each contrast reset Python Random to 41007. Draw as many indices with replacement using randrange as there are complete tasks, 10,000 times. Sort the resampled paired mean differences and take elements 250 and 9,750 (one based). Keep exact integer signs for ties. The leave-one-out extremes use the same complete tasks. Report absolute per-task period differences even where an unknown third arm prevents a regret comparison. Bootstrap ranges describe variation in this cohort. They cannot express foundry, lot or die variation.

For a task with a missing outcome, the best observed period can only overstate the true minimum among the nine if each unknown period is positive. For a policy with a known period, its regret calculated using this best observed period is a lower bound. Otherwise use zero. There is no universal finite upper bound without additional assumptions. Count paired wins, ties and losses on all tasks with both selected outcomes. Each unknown pair can add at most one win to either policy. Do not impute a tie between two unqualified measurements. Suppress full-sample means if even one target is unresolved.

The primary difference in percentage points is learned minus analytic mean regret. The two secondary reference rules are Signed and smallest mapped ASIC period. A negative difference favors learned. As explanatory checks, compare the predicted and actual log ratios to Signed of the chosen analytic, learned and Joint methods. Report the number of clipped choices, the predicted and realized cost differences and which choices emitted identical sources. No fit on the new labels, no method-specific filtering and no inference of physical benefit.
