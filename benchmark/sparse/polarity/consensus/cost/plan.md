# How much delay did the reversal searches expose?

**Exploratory analysis of known results.** The [searches](../plan.md), their pair order and the [outcomes](../records/comparisons.csv) already exist. We know the hit counts, the only reversal above 50 ps on both margins and which search found it. This plan fixes a different cost calculation before totaling those rows. It is neither a new forecast nor an independent replication.

[Source revision](https://github.com/nazeeh111/Silicon-Verdict/commit/c7371b72fb9c19c528f8e7bdc3ccb845a0e6dd49) · [Shortlists](../pairs.csv) · [Observed settings](../records/timing.csv) · [Earlier count sensitivity](../ordering/)

## Fixed comparisons

Use all 37 complete menus. Each search has three ranked nominations per task, all with a strict mapped order. Orient each pair from the faster mapped source $i$ to the slower $j$. Let $y$ be the larger of the two routed typical periods for each source. The delay missed by trusting the mapped preference in this **two-circuit** comparison is

$$
c_{ij}(y) = \max(0,y_i-y_j).
$$

Report the sum and mean over all 111 nominated comparisons for each rule, including zeros. Report the largest term, number of positive terms and sum after removing the most costly term. Give the paired difference by task for Scenarios minus Margin, the two leading searches by count. Also report deletion of one magnitude family at a time. Count a source in every comparison where the search included it. This score is the total period penalty exposed by the search across hypothetical pairwise decisions. A larger value means a search found more costly errors in total. It does not represent end-to-end delay, a better selected circuit across the full menu or an independent sample of chips.

## Resource accounting

Compute the number of distinct mapped netlists needed by each list within each task. A netlist requires two pin assignments. Verify equality of the six periods before allowing two names to share a map. This accounting is retrospective. All 740 placements in this experiment were retained regardless of these scores.

For a common cap of $b=2,3,4,5,6$ distinct maps per task, inspect each list once in frozen rank order. Accept a pair when both endpoints fit alongside the maps already accepted. Otherwise skip the pair, charge nothing and continue. Keep any comparison that fits even if both its endpoints are already present. No reranking, new proposals, cross-task transfers or inference about the other possible pairs. Report actual maps used, pairs kept, strict flips and sum of costs. This compares the same upper limit on requested layouts. A limit need not be exhausted. This exercise is distinct from the fixed-count search and from fabrication costs.

## Sensitivity

Use **all original nominations** for the Scenarios minus Margin difference. Leave the mapped order and memberships fixed. Assign each distinct mapped netlist within a task an error between $-r$ and $r$ ps on $y$. Repeated appearances use the same value. Different tasks have separate boxes. This is exactly the range of the maximum of two typical periods when both may move within the same bound. It also covers a single common shift of the two periods. Consider all real radii from 0 to 25 ps.

Compute the complete sharp lower and upper curves, the first possible tie if any, and the endpoints at 0, 1, 2, 5, 10 and 25 ps. Report the corresponding relaxation that lets every occurrence move independently for the exclusive comparisons after cancelling identical nominations. Check the exact curves independently using a different optimization argument, test affirmative witnesses and reject a forged certificate. The earlier [hit-count analysis](../ordering/) changes the statistic and permits additional error models. Neither sensitivity calculation estimates an error probability.
