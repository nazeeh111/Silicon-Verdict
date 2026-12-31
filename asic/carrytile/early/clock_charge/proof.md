# Checking the sign of a modeled charge change

[Results and assumptions](README.md) · [Response bounds](bounds.py) · [Subset search](monitors.py) · [Independent verifier](audit.py)

First bind the circuit comparison to a response matrix. Then determine what ideal observations can identify in that matrix. The second check cannot validate the underlying extraction process.

## From terminals to wire responses

A capacitor contributes once to an unordered pair of endpoints. The reader requires nonnegative combined pair values. Values are represented as integer multiples of 10⁻²⁴ F. One femtofarad is 10⁹ such units. We match the two graphs to the same powered schematic and treat each clock net as one equipotential conductor.

Consider a node connected only by capacitors with values c₁,…,cₙ and total d. If d is zero there is no positive connection. Otherwise zero net charge at the node sets its voltage step to the weighted average of the neighboring steps. Substitution adds cᵢcⱼ/d between each pair of distinct neighbors. We can discard an edge between two prescribed nonclock terminals after this operation. Neither terminal will be eliminated and no clock equation depends on that edge. The calculation uses rational arithmetic and [a second implementation](../../../../manufacturing/loading/rational.py) checks every clock diagonal with an independent elimination.

Let S contain the clock input and each non-inverting clock-buffer output. All take a normalized +1 voltage step. An edge from a clock wire i to another terminal j contributes cᵢⱼ(1−xⱼ) to charge per unit step. Clock-to-clock edges contribute zero. Use the same terminal steps in both extractions and subtract the responses. A terminal fixed at zero contributes the full coupling difference. A specified inverter output at −1 contributes twice the coupling difference.

Write the response difference on wire i as

~~~text
qᵢ(x) = dᵢ − aᵢ · x,     −1 ≤ xⱼ ≤ 1.
~~~

Here aᵢ contains the coupling differences to free terminals, dᵢ gives the difference at x = 0 and the dot means a sum of products over the free terminals. A coefficient can be negative even though every original pair value was nonnegative. Identical columns can be combined by multiplying their coefficients by their count and using the mean step as the new variable. Every mean between −1 and +1 can be realized by assigning that value to all its terminals. The compressed tables preserve the joint range and the dependencies between wires.

Let C be the sum of dᵢ and t the sum of aᵢ over S. The tree score is C − t · x. It is a sum over the clock conductors. It does not give supply energy or time to reach a threshold.

## What follows from a measurement at the reference reading?

Fix each chosen wire's difference at its own reference. Thus aᵢ · x = 0 for each chosen row. This is one constraint on the **difference** between two models. It leaves both individual charges free to change. Let A contain the chosen rows. The allowed box slice is symmetric, so the tree range is C ± R, where

~~~text
R = max t · x     subject to A x = 0 and |xⱼ| ≤ 1
  = min ∑ⱼ |tⱼ − ∑ᵢ λᵢ aᵢⱼ|.
~~~

The minimum is over unrestricted real multipliers λ. The original maximization is a feasible bounded linear program. In the dual, the two nonnegative multipliers for each coordinate's box bounds must differ by the residual coefficient. Their smallest possible sum is its absolute value. Linear programming duality gives equality. The strict sign is determined exactly when **R < |C|**. Equality allows zero.

With a single observed row r, take a weighted median of tⱼ/rⱼ for nonzero rⱼ, weighted by |rⱼ|. The median minimizes the sum of absolute deviations. Assign untied coordinates the sign of their residual. The total weight of the ties is enough to cancel the row imbalance. Scale their row signs by one common fraction to obtain equality. When the observed row is zero, use the unconstrained signs. The program checks the box, the row equality and matching objective values. A target can be one wire or the sum of any specified group.

## How the search rules out whole families

Let F = ∑ |tⱼ|. To certify the sign, the chosen rows must reduce F by **more than F − |C|**. Bound that reduction without first solving for the multipliers. Fix a pool of available observation rows.

For a coordinate j used by just one row i in the pool, count the exact reduction

~~~text
|tⱼ| − |tⱼ − λᵢ aᵢⱼ|.
~~~

For a shared coordinate, give each participating row an allowance

~~~text
min( |tⱼ|, max(0, sign(tⱼ) λᵢ aᵢⱼ) ).
~~~

The true reduction cannot exceed |tⱼ| or the sum of the favorable signed contributions. If any one contribution reaches the cap, the sum of the allowances reaches at least the cap. Otherwise that sum equals the sum of favorable contributions. A zero target cannot give positive improvement. Thus the sum of allowances upper-bounds the improvement.

Maximize the sum of those terms **separately for each row**. Call that maximum the row's price. On either ray λᵢ = ±h with h nonnegative, slope changes occur at favorable ratios |tⱼ/aᵢⱼ|. A favorable private term increases then decreases, a favorable shared term increases then saturates. An unfavorable private term decreases linearly and an unfavorable shared term contributes zero.

The optimizer walks slope changes in increasing order. The independent checker uses a weighted upper quantile. On one ray, a favorable private term equals twice |aᵢⱼ| times the minimum of h and the breakpoint, minus |aᵢⱼ|h. A favorable shared term uses the minimum with weight |aᵢⱼ|. All private terms count toward the linear penalty. To maximize the sum, offset the penalty against the largest breakpoints first. The remaining weighted breakpoints sum to the maximum. The two formulas are also tested against literal evaluation on small signed instances.

Order rows by decreasing price. If the selected prices plus the largest available prices cannot exceed the required reduction, discard every extension and count the family with a binomial coefficient. For each surviving subset, reclassify coordinates relative to **just that subset**. A newly private term now contributes its exact value. The tighter sum can eliminate further sets. The field `after_price` counts candidates **before** the second check.

## Checking all remaining cases

A yes entry gives integer multipliers divided by 100,000,000. The sum of absolute residuals must be strictly below |C|. If each observed difference can err by at most e, add at most e times the sum of the absolute multipliers. Divide the remaining margin by that sum and round down to obtain the sufficient per-reading bound. Use a strict inequality.

A no entry supplies signed coordinates for every column touched by the chosen rows, in sorted index order. These are seeds. For each row choose its largest-magnitude private coefficient, breaking ties by smaller index. Reconstruct the corresponding coordinate from the exact row equation. Every untouched column takes the sign of its target coefficient times 100,000,000. Divide by the maximum absolute coordinate. The verifier checks the selected rows vanish and t · x ≥ |C|. Reversing this vector if needed gives a zero or the opposite sign. These are mathematical counterexamples in a continuous box. They need not occur in a logic simulation.

The optional [candidate search](search.py) uses floating point and may fail to find a suitable witness, for example if a private coordinate is unavailable. It cannot issue an unverified result. The [independent checker](audit.py) uses integer and rational arithmetic. It recomputes the prices, visits families by inclusion and exclusion, counts skipped subsets, checks witnesses, recomputes wire appearances and rejects unused entries.

For Direct first at stage 112, 38,320,568 seven-wire subsets reduce to 25 after the first screen. The subset-specific check eliminates all 25. At eight wires, 177,232,627 subsets reduce first to 4,253, then to 71. One passes the multiplier check and 70 admit counterexamples. The uniqueness result concerns **one minimum-size subset in this model**, with one matched difference per observed wire at its reference value. It does not identify unique weights or a physical instrumentation design.
