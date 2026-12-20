# May the copies be separated?

The [grouped result](https://github.com/nazeeh111/Silicon-Verdict/commit/2f143c3cb029ffaea00d0ddbb41c3f5e7d420c84) is known. Its distinct-word order meets the 98,739-write bound. Its two savings forecasts failed. In particular, the high product byte and filter register disagree on all but 278 launches. Every extra launch of the four [boundary words](../costs.json) requires three writes when identical copies stay together. No ordering with dispersed duplicates has been computed yet. This is a retrospective scheduling question on the four previously analyzed words and layouts.

## Change one constraint

Keep all [preload rules](../plan.md), including the reset before the cycle, word zero as its first trial, every stopped read, closure and command costs. Add $k$ copies of just one word $w$ to the uniform sweep. Allow them anywhere, including contiguously. Do not change the starting values, enable mask or launch functions. Include all four words 4,794, 6,558, 23,709 and 65,357. Score the two positive-budget boundaries for every appropriate condition, retain all 11 zero-budget cases, and bound the optimum through $k=262,144$. The grouped construction is the baseline. No comparison changes the separate worst-case score or turns an isolated state into a time-dependent prediction.

## Tests before solving

1. Predict that separating copies saves at least one write at both ends of each of the 19 positive thresholds compared with the grouped optimum. One failure counts against the prediction.
2. Predict that even optimal separation saves less than 1% of the **grouped cyclic edge count** in every one of those 38 cases. Include fixed launch, control and arm costs. Use unrounded counts.
3. Try to certify **every integer** through 262,144 extras for all four words. Report the count certified, any remaining gaps and any counterexamples. A matching relaxation alone is insufficient.

## Lower bounds and constructive schedules

Let $b_i=1+k[i=w]$ and $s_{ij}$ be the number of saved data writes between launches $i$ and $j$ as before. The loop at $w$ is permitted and saves zero. For nonnegative integer prices with $x_i+y_j\ge s_{ij}$ on every permitted arc, the total saving is bounded above by
$$
  \sum_i(x_i+y_i)+k(x_w+y_w).
$$
A collection of price vectors therefore yields a piecewise linear lower bound on the number of writes. Each positive single-byte match is contained in a complete bipartite group specified by low byte or high/filter value. The earlier sparse list covers double and triple matches. Exploit these groups when checking prices and solving for them. Ignoring the prohibition on loops at other words is permitted only for a relaxed bound.

For a construction, removing the extra copies leaves one cyclic order of distinct words. Between two different words $i,j$ the first insertion of $w$ changes savings by $s_{iw}+s_{wj}-s_{ij}$. Further adjacent copies change savings by zero. Check the cyclic order, each insertion site, monotone piece of the cost curve and the resulting count of every word. A published family of legal orders and exact prices may certify an entire interval. Compare the upper and lower bounds with integer arithmetic, never rounded percentages.

Recompile at least the extremal savings among the registered comparisons in the released low-rate byte interface and independently reconstruct the commands and stopped scans. Reject disconnected solutions, invalid prices and malformed schedules. Separate command checks from RTL tests, and both from real observations. No public release of this study authorizes physical use.
