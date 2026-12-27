# How much timing error can erase eight reversals?

We revisited the [37 completed menus](../) after scoring. The search based on layout error scenarios found 56 reversals, against 48 found by taking the smallest mapped timing margins. Each list contains three pairs per task. We freeze both lists throughout. This analysis asks whether their **difference in strict hit counts** can change. It does not measure uncertainty in a future chip population.

**With mapped timing held fixed, the first possible tie is at 5.1175 ps per routed estimate.** If errors can also affect the mapped order, the learned search keeps a positive lead at exactly 2.901 ps. A tie becomes possible at every larger radius within the tested 25 ps range. The boundary is open. The one reversal exceeding 50 ps on both margins came from the reference list and is outside this contrast.

[Frozen pairs](../pairs.csv) · [Observed timing](../records/timing.csv) · [Certificate with every attainable score and witness](thresholds.json) · [Solver](method.py) · [Independent verification](verify.py)

## Assumptions and results

For every task let $X_j$ denote mapped typical period and $Y_j$ the larger of two routed typical periods. A strict reversal of $i,j$ requires $(X_i-X_j)(Y_i-Y_j)<0$. Ties never count. Subtract the number found by Margin from the number found by Scenarios. The 75 pairs common to both lists cancel. Eleven tasks have no exclusive pairs. The other 26 contribute 36 exclusive pairs per side. Count a shared circuit consistently across its comparisons.

Each additive error belongs to $[-r,r]$. Distinct mapped netlists can have different errors, independently across tasks. Within a task identical mapped bytes share errors. We checked their periods for equality before identifying them. Keep eligibility and queries fixed in each model.

* **Routed only.** Each routed typical period can move within its box. The maximum of the two periods ranges exactly over the box around $Y_j$. One can move both by any common increment in that range. Keep $X_j$ fixed.
* **Separate.** Additionally allow a separate mapped-period error per map.
* **Persistent.** The same shift per map affects the mapped and both routed values. This is a sensitivity model, with no empirical precedence over the other two.

The reported extrema are attainable. Scores are integers and intermediate values should be checked in the certificate. The computed ranges in the last two columns agree at the displayed radii. Their complete score thresholds differ.

| Radius in ps | Routed only | Separate | Persistent |
|---:|---:|---:|---:|
| 0 | 8 | 8 | 8 |
| 1 | 8 to 9 | 7 to 11 | 7 to 11 |
| 2 | 6 to 9 | 2 to 12 | 2 to 12 |
| 5 | 1 to 13 | −9 to 16 | −9 to 16 |
| 10 | −2 to 17 | −21 to 25 | −21 to 25 |
| 25 | −18 to 25 | −36 to 34 | −36 to 34 |

| Condition on $r$ in ps | Routed only | Separate | Persistent |
|---|---:|---:|---:|
| A tie is possible | $r\ge5.1175$ | $r>2.901$ | $r>2.901$ |
| Margin can win | $r\ge6.7375$ | $r>2.9935$ | $r>2.9935$ |

## Exact treatment of strict inequalities

Enumerate less, equal and greater for each relevant comparison at each uncertain stage. A gap strictly greater than $2r_{\max}$ fixes the sign. The largest menu has nine signs left to vary. A branch is a graph of difference constraints, a classical method in [temporal networks](https://doi.org/10.1016/0004-3702(91)90006-6). For instance, $c_i+z_i<c_j+z_j$ imposes $z_j>z_i+c_i-c_j$. Equality imposes two weak inequalities. We retain strictness separately. With $n$ offsets, multiply every integer edge weight in femtoseconds by $S=4(n+1)$ and add one on a strict edge.

A simple cycle now has positive weight exactly when its unscaled weight was positive or it had weight zero and contained a strict edge. Such a cycle forbids the branch. Otherwise compute longest walks from a common zero lower bound, allowing the empty walk at any vertex. Removing a cycle never decreases the walk weight, so at most $n-1$ edges suffice. Every optimum distance has the form $Sd_i+h_i$, with $0\le h_i<n$. The rescaling compares integer weight first and number of strict steps second on simple paths.

Let the maximum distance be $Sd+h$. Summing along an attaining path proves the necessary condition $2r\ge d$, strict if $h>0$. Conversely, translate the vector of distances back to $d_i+\epsilon h_i-r$. For a positive $\epsilon$ small enough it fits the box whenever that condition holds. Along an edge a strict integer slack absorbs the small perturbation, while at zero integer slack the secondary coordinate enforces the required relation. Thus closed and open activation radii are exact. The proof is independent of the number of decimal places printed.

An integer code $2d$ denotes $r\ge d/2$ fs and $2d+1$ denotes $r>d/2$ fs. The certificate holds one feasible assignment for each attainable local score at the probe radius of code divided by four in fs. Offsets are integers in units $1/S$ fs. At an open boundary the checker also recovers the limiting assignment, preserving every weak orientation and equality. Interpolation with the strict probe proves attainability arbitrarily close above the limit.

For each local score keep the earliest activation code. The combination of two choices requires the larger code. Among ways of reaching a given sum, take the smallest such maximum. This recurrence gives all attainable total scores. No independence of comparisons inside a task is assumed. Exponential enumeration is restricted to the observed small comparison sets.

## Reproduce

Use Python 3.12 or later from the repository root. The first three commands use only the standard library and checked-in files. The last additionally requires Z3.

~~~sh
python3 -Bu -m benchmark.sparse.polarity.consensus.ordering.study
python3 -Bu -m benchmark.sparse.polarity.consensus.ordering.verify
python3 -Bu -m unittest -v benchmark.sparse.polarity.consensus.ordering.test_order
python3 -Bu -m benchmark.sparse.polarity.consensus.ordering.verify --smt
~~~

The verifier reads the six nominations per task including overlaps, uses the two original routed columns and checks 294 local witnesses. It recomputes the aggregate by sets of sums at each activation. In the [Z3](https://github.com/Z3Prover/z3) run, all 666 possible non-nominal local score queries are unsatisfiable **below their stated thresholds**, including the endpoint when open. A score absent from the certificate is tested over the whole 25 ps box. These are exact comparisons of released pre-silicon numbers with fixed search lists, with no fitted error distribution or new physical evidence.
