# How much error would reconcile the rankings?

**Six of 32 tasks have no common ranking across six implementation settings at ±25 ps per period. All 32 still admit a common winner.** Four of the 32 choices made from mapped timing cannot be that winner. The distinction matters when choosing a circuit under uncertainty. A stable choice can exist even when the slower designs disagree, and the original selector need not pick it.

[All tasks and witnesses](records/agreement.csv) · [Algorithm](agreement.py) · [Independent optimization from slack paths](test_agreement.py) · [Prior clock study](README.md)

This is an exploratory diagnostic developed after seeing the [two clock-tree studies](https://github.com/nazeeh111/Silicon-Verdict/tree/ebeee16b4bbe8c9d9c6a5b2b4decd88168b6a0d2/benchmark/sparse/fanout/records). We use the previously stated ±25 ps sensitivity assumption. These are deterministic intervals with freely varying errors. They assign no probabilities and contain no chip measurements.

The [shared-error follow-up](offsets.md) keeps the same timing data and fixes one additive error per circuit across contexts. This increases the count of incompatible orders at 25 ps from six to ten in the first run. The common-winner condition is unchanged.

## A reversal away from the winner

Take the plain three-term adder with the middle term complemented. Inspect the [left](https://nazeeh111.github.io/Silicon-Verdict/sparse/#layout?task=p0m2&series=first&method=split&corner=ss&side=left&audit=branch) and [right](https://nazeeh111.github.io/Silicon-Verdict/sparse/#layout?task=p0m2&series=first&method=split&corner=ss&side=right&audit=branch) pin assignments at the slow corner. Here are the estimated periods in ps.

| Circuit | Left | Right |
| --- | ---: | ---: |
| Compatibility | 2537.893 | 2602.968 |
| Direct | 2785.244 | 2808.779 |
| Majority | 2806.107 | 2868.345 |
| Generate | 2939.598 | 3108.948 |
| Split | 3042.673 | 3005.699 |

Generate leads Split by 103.075 ps on the left and trails it by 103.249 ps on the right. The two comparisons cannot both fit one ordering below a radius of **51.5375 ps**. At exactly that radius one can tie the pair on the left. A certificate shows this also suffices for every other comparison at all three corners in this task. Compatibility already wins every setting without any adjustment.

## Three questions

Let $t_{ic}$ be source $i$'s period in context $c$. Replace each period independently by any value in $[t_{ic}-r,t_{ic}+r]$. A common ranking is a permutation of the sources in which the adjusted periods are nondecreasing in every context. Ties are allowed. We require the same source order across contexts, with a separate fit to each column of periods.

1. **Can a particular source win?** The smallest radius for $i$ is $w_i=\tfrac12\max_c(t_{ic}-\min_j t_{jc})$. The largest gap requires that much movement. Lower $i$ and raise its competitors by that radius to realize the bound.
2. **Can the same source win everywhere?** Minimize $w_i$ over the menu. For a frozen selector report the first quantity as well. Selecting a compatible winner in hindsight says nothing about a predictor's ability to find it.
3. **Can all the ranks agree?** Draw an arrow from $i$ to $j$ when $t_{jc}-t_{ic}>2r$ in at least one context. Any admissible order must obey that arrow. A directed cycle precludes agreement. Conversely take any topological order. In each context assign the running maximum of the lower endpoints in that order. If this exceeds an upper endpoint, a source already placed should have followed the current source. That contradicts the topological order. This constructs every column's fit.

We use binary search over the nonnegative observed gaps, working with twice the radius in integer fs. A cycle of forced comparisons just below the threshold proves necessity. An order and fitted values at the threshold prove sufficiency. Checking only reversed pairs can miss a longer cycle. In the synthetic test with columns (10,12,11), (11,10,12) and (12,11,10), a radius of 0.5 permits each pair to agree separately while the full order needs 1.

The analysis draws on [interval rankings](https://arxiv.org/abs/2107.03459v4) and [maximum-error isotonic regression](https://doi.org/10.1016/j.jcss.2017.09.001). The contribution here is a reproducible comparison of three requirements on the same candidate circuits, including explicit failing comparisons and fitted values.

## Results

Each row is a separate view of the **first inference run**. The radii are maxima across tasks, in ps. In the three right columns a failure means the required radius is strictly larger than 25 ps. The mapped choice is the frozen ideal-period minimizer across all available labels. Repeated source files count once per task.

| Contexts compared | Tasks | Order radius | Winner radius | Order fails | No common winner | Mapped choice fails |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Two clock trees, typical | 24 | 14.9355 | 14.9355 | 0 | 0 | 1 |
| Mapped and routed, typical | 32 | 19.8660 | 9.2230 | 0 | 0 | 1 |
| Two pin sides, typical | 32 | 32.0465 | 11.5595 | 1 | 0 | 1 |
| Three libraries, slower side | 32 | 8.8435 | 7.9795 | 0 | 0 | 1 |
| Three libraries × two sides | 32 | 51.5375 | 15.8625 | 6 | 0 | 4 |

The first row uses the conditional original audit and the strict revised tree. Eight three-product tasks are unresolved. The other rows use the revised tree throughout. Unless sides are explicit, use the larger period over the two pin assignments. Taking that maximum before comparing corners hides some differences. If a common ordering fits the two sides separately, taking the maximum of the two fitted values per circuit preserves both the order and the error bound. The converse can fail.

On the six settings the full-menu unit-delay choice fails on 20 tasks. Restricting the mapped selector to four controls and Sparse, its choice fails on nine against the entire menu and three within its own menu. One restricted menu has no common winner at this radius. The second inference build also gives six full-order conflicts, no full-menu winner conflict and six failures of the full-menu mapped choice. CPU runs, pin assignments and corners are related observations.

## Reproduce and inspect an exact witness

```sh
python3 -B -m benchmark.sparse.fanout.agreement
python3 -B -m benchmark.sparse.fanout.agreement --show first p0m2 six
python3 -B -m unittest benchmark.sparse.fanout.test_agreement
```

Use `first` or `replay` and one of `trees`, `mapping`, `pins`, `libraries` and `six`. In the CSV, divide columns ending in `_2r_fs` by 2,000 to obtain the radius in ps. A cycle records the ordered jobs, the zero-based context index and the gap in fs. The command prints the exact periods, the order and a fitted sequence per context in half-femtoseconds. Rows with missing periods have no fitted values. The independent checker reconstructs all 320 rows from the mapped and routed setup paths. It minimizes the worst backward gap over subsets by trying every possible last member of each subset. It uses neither the cycle search nor its CSV timing inputs.
