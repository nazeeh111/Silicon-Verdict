# Choosing before the layout is known

On the [two one-tile assignments](../../asic/fourway/), **Signed** minimizes the largest extra setup period over four programs, both assignments and all three library corners. Its maximum loss is 305.550 ps. This is a retrospective decision on six known modeled cases for the same byte function. It is useful only if the program must be chosen before the implementation context is revealed. It cannot identify a physically fastest design.

[Explore the timing choices](https://nazeeh111.github.io/Silicon-Verdict/assignment/) · [Source results before this analysis](https://github.com/nazeeh111/Silicon-Verdict/commit/bac3f726c1800c93cfdedd007e1afa5951ccd7f7) · [Exact calculations and counterexamples](results.json) · [Optimizer](robust.py) · [Independent enumeration](check.py)

## One slot

We read 384 held-command endpoint periods, 16 per program in each context. Let C(s,i) denote the largest in the two copies of program i under context s. The registered-path reports already include 250 ps clock uncertainty. Calculate the cost of fixing i using

$$
R_i(C)=\max_s\left[C(s,i)-\min_j C(s,j)\right].
$$

Loss compares with the best in each row. Minimizing the largest absolute period would answer a different question. No frequency of occurrence is assigned to the six contexts. The same routed design contributes three corner estimates. The two assignments change technology mapping as well as routing and placement.

| Fixed method | Worst loss (ps) | Worst relative loss | First tie with Signed, separate errors (ps) | First tie, shared bias (ps) |
|---|---:|---:|---:|---:|
| Signed | 305.550 | 7.780% | — | — |
| Direct | 503.571 | 12.822% | 79.44050 | 99.01050 |
| Binary | 665.835 | 16.535% | 90.07125 | 90.07125 |
| Skew | 829.800 | 21.129% | 170.25500 | 222.57225 |

The sensitivity columns apply to absolute loss. They report the least per-score perturbation for that rival to reach Signed's loss on **one shared realization of the table**. Some pairwise ties occur after another method has already won. The first overall tie occurs with Direct at 79.4405 ps when every cell can vary separately. On the attaining table both have loss 344.690 ps, below the other two. Direct never wins any of the six original rows.

If the same additive bias for a method applies to every row, Binary is the first challenger at 90.07125 ps. A common row offset cancels. The thresholds are deterministic robustness calculations. No calibration establishes either error model, and the two model classes do not exhaust possible timing errors.

| Restricted decision | Fixed winner | Worst loss (ps) | First tie, separate errors (ps) | Challenger |
|---|---|---:|---:|---|
| Fast, both assignments | Signed | 131.997 | 30.24450 | Direct |
| Typical, both assignments | Signed | 185.809 | 51.51150 | Binary |
| Slow, both assignments | Signed | 305.550 | 90.07125 | Binary |

**Stability and robust choice answer different questions.** A first tie means one allowed table ends the unique recommendation. If one must choose before errors are known and minimize the largest loss across all allowed tables, each single method’s worst loss here increases by 2r. Signed remains the minimax commitment. For example, at 25 ps the four worst losses become 355.550, 553.571, 715.835 and 879.800 ps in the order above. An extreme table for one method can differ from an extreme table for another.

The conclusion requires the stated six rows. As a mathematical counterexample, append a hypothetical seventh row with Direct, Signed, Binary and Skew costs of 3500, 4100, 4200 and 4300 ps. Direct then has the lowest maximum loss at 503.571 ps and the previously sufficient pair loses 600 ps on that row. No such layout has been observed.

## Two slots and an extra observation

Suppose one can retain a fixed list S, then actually identify its best member **after** the realized context and costs are known. For a uniform cell radius r the worst possible loss is

$$
\max\left\{0,\max_{s,j\notin S}\left(\min_{i\in S} C(s,i)-C(s,j)+2r\right)\right\}.
$$

A member already offered cannot produce a positive excess. For an outside witness raise the whole list and lower that competitor. The bound is attainable even with one offset per method. A full list gives zero under the stated access to exact scores.

| Two offers | Worst at zero error (ps) | Worst with 25 ps error (ps) |
|---|---:|---:|
| Binary, Signed | 0 | 0 |
| Binary, Direct | 347.844 | 397.844 |
| Binary, Skew | 608.834 | 658.834 |
| Direct, Signed | 305.550 | 355.550 |
| Direct, Skew | 503.571 | 553.571 |
| Signed, Skew | 305.550 | 355.550 |

Only Binary and Signed together cover all six winners. The nearest outside alternative is Direct at the primary fast corner, 130.899 ps behind Signed. Thus the pair covers at least one best method through a radius of 65.4495 ps, including equality. The model prices distinct offers, without assuming that measuring their relative performance is free. Rebuilding the device with two programs removed could change both costs. This is a result about subsets of these recorded implementations. It is not a claim about such a rebuild or about the best method at a physical operating point.

## Why the first tie is sharp

Let i be the unique nominal minimax choice and k a challenger. For a candidate row s attaining i's maximum loss define

$$
D_s=C(s,i)-\min_{j\ne i}C(s,j),\qquad
E_s=\max_{t\ne s}\left[C(t,k)-\min_j C(t,j)\right].
$$

D can be negative. With cell errors in [−r,r], a tie or overtake requires k to cost at most i on that row. Also the most i can lose on that row once k is no worse there is D plus 2r, and the least k can lose on the other rows is at least E minus 2r. Hence the minimum possible radius is bounded below by

$$
\min_s \max\left(0,\frac{C(s,k)-C(s,i)}2,\frac{E_s-D_s}4\right).
$$

This lower bound is attained. In the minimizing row raise i and lower all others. In every other row lower k and raise all others. Then k's excess in the first row does not exceed i's there, and its worst excess elsewhere is at most i's attained loss there. This construction explains why independently picking two extreme loss tables is unnecessary and can be misleading. With Direct the witness row is exchanged typical, where D is 185.809 ps. E is 503.571 ps at exchanged slow. Their difference divided by four gives the first tie.

For a single bias b per method, put A(u,v) equal to the largest row difference between u and v. Then R(i) is the maximum of A(i,j) + b(i) − b(j) over j. A tie or overtake by k needs just one j whose term meets or exceeds every term for k. A witness with j = i is redundant because k then has zero regret, so comparing i with k also works. For fixed j different from i, maximize all those differences simultaneously. Set the biases of j and k to −r, and all others to +r. Repeated indices cancel or reinforce. Each resulting inequality has slope 2 or 4, so the least r for that j is the largest nonnegative requirement from those inequalities. Minimize over j. This gives the shared-bias column and explicit realizing tables.

## Replay

~~~sh
python3 -m benchmark.assignment.study
python3 -m benchmark.assignment.check
python3 -m unittest benchmark.assignment.test_robust -v
python3 -m benchmark.assignment.export
node test/assignment.cjs
~~~

The optimization uses fractions. Starting from integer femtoseconds, a critical radius is a multiple of one quarter femtosecond by the formulas above. The independent checker rereads the endpoint reports, tests the simultaneous witness, and enumerates the sign choices at the boundary and one quarter femtosecond below it. For separate errors it retains all attainable pairs of running maximum losses as it visits each row. For shared offsets it enumerates 16 sign vectors once for the entire table. These extrema suffice by the monotonicity constructions above. The quarter-femtosecond unit describes the arithmetic of the stored estimates. It says nothing about timing accuracy.

The code tests all 729 two-row, three-program examples over costs 0 through 2. It rejects nonunique nominal choices and compares the optimizer to the corner checker for both rivals in every other example. Additional tests change the scores, radii, witnesses, list counts and units. Run the [original mapping, timing and correctness checks](../../asic/fourway/README.md) separately. A reported path can be unreachable under a proposed transition and a usable path can still be obscured by a control. No fabricated circuit, observed hardware limit or improvement follows from this calculation.
