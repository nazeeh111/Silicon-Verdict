# Can a different edge row supply the missing metal?

**One change gained 0.154825 µm². The layout still needs 10.129415 µm².** Starting from the improved layout, none of the 12 tested one-side families can reach 35%, even at untested depths on the 5 nm grid. The most permissive upper bound still leaves a deficit of at least **3.581040 µm²**. This result leaves open a simultaneous change of several rows, a different selection of neighbors, or an interior rearrangement.

[Registered question](https://github.com/nazeeh111/Silicon-Verdict/blob/e91426be1e19854090335c8e8f3fbb6f05fa06f1/manufacturing/panels/full_setback/junction/edge/plan.md) · [Machine record, including the accepted edit](record.json) · [Earlier regional bounds](../) · [Fixed routing and rule assumptions](../../plan.md)

## What the search found

We kept all 21,573 drawn Metal2 rectangles of the routed `carryflipbase` block. The starting fill is the exact output of [the third search](../../third-series.md). Four controls let any number of rectangles touch the same setback line, holding everything else fixed. None could improve its row. Coupling the bottom row to 37 neighboring rectangles did help. On step 17 of the second pass, 21 rectangles replaced 21 others. The total count remains 1,109. Each new rectangle must clear every wire and island by 420 nm and remain at least 420 nm from every edge.

| Area in µm² | Before | After |
|---|---:|---:|
| Original metal | 5,212.009100 | 5,212.009100 |
| Added fill | 5,739.132100 | 5,739.286925 |
| Total | 10,951.141200 | 10,951.296025 |
| Missing to reach 10,961.425440 | 10.284240 | 10.129415 |

The recorded result is **34.967657%** of the 202,080 × 154,980 nm block. The comparison uses integer nm². The three adaptive passes comprise 8, 20 and 7 steps. The plan fixed the geometry and question before the search. The menu spacings, further trials and bounds were developed after inspecting results. Equal-area proposals never replace the incumbent.

## What one more change can do

Each trial below starts from the same improved layout. Replace any number of islands touching one setback line with any number on that line. Move or remove one separated set of additional islands. Everything else stays fixed. Each movable neighbor keeps its along-edge projection and stays in the same free interval across the row. It may change both perpendicular faces. The allowed side lengths are 1 to 5 µm. The neighboring islands have disjoint projections separated by at least 420 nm, so they cannot conflict with one another.

| Edge | Different sets | Selected neighbors | Largest possible gain bounded by (µm²) | At least this much still missing (µm²) |
|---|---:|---:|---:|---:|
| Bottom | 1 | 35 | 6.548375 | 3.581040 |
| Left | 3 | 16–17 | 1.140950 | 8.988465 |
| Top | 4 | 37 | 5.361500 | 4.767915 |
| Right | 4 | 25 | 1.565625 | 8.563790 |

These are upper bounds on gains, including unsampled depths. All 12 finite searches tied the new incumbent. The entries cannot be added to bound a joint search. Each assumes a different frozen complement.

### Choosing the movable set

Place the origin at the intersection of the two setback lines nearest the start of the row. Rotate or reflect the frame so the depth increases inward. Work in units of 5 nm. Let the minimum and maximum dimensions be $m=200$ and $M=1000$, with required gap $g=84$. Consider neighbors whose nearer face lies strictly between 0 and $M+g$. Visit candidates in order of increasing depth, decreasing depth, lexicographic coordinates, or reverse lexicographic coordinates. Break depth ties lexicographically. Accept a span when its along-edge gap to every previously accepted span is at least $g$. Remove duplicate sets.

### Solving each finite search

For a horizontal gap $0\le d<g$, the smallest safe vertical gap is $\lceil\sqrt{g^2-d^2}\rceil$. Both solvers use integer distance comparisons, including equality. Each computes the height limit on every closed unit interval along the edge. The minimum over an island's footprint gives its fixed-obstacle height limit. All widths and all row endpoints on the grid are eligible in the final twelve trials.

* The [forward sweep](row.hpp) stores the best area through endpoint $r$. For a new island on $[l,r]$, start from $\max(0,l-g)$. At most one neighbor with projection $[a,b]$ can satisfy $a<r+g$ and $b>r$. Retain its choice across the cut. Charge a neighbor when it first enters. An interior projection is fully above the island, so its best compatible reward depends only on the island height. Between consecutive compatibility changes that reward is constant and the island area increases. Testing the last legal height of each such interval suffices.
* The [reverse sweep](reverse.cpp) starts from the opposite end. It constructs its own obstacle limits, neighbor lists and available depths. At start position $x$ retain the choice with $a<x<b+g$. Advance to the far endpoint plus the gap. The suffix score includes its active neighbor once. Combine piecewise constant rewards and test the last allowed height of each piece. This implementation shares no project geometry headers with the forward sweep.

### Bounding the omitted depths

For a neighbor of width $w$ grid units in a fixed free interval with far limit $T$, the best height at near face $y$ is $\min(M,T-y)$. Larger height cannot make a row collision worse if the near face is unchanged. Moving shallower than the old far face minus $M$ is dominated by moving back to that limit with height $M$. Beyond $M+g$ every edge height already clears. Deletion is explicit. A neighbor moved flush can instead be represented as an edge island.

Partition the remaining integer depths into bins ending at tested values. Include both limits and the original near face. Let $W$ be the sum of selected widths in nm. Choose the maximum pitch in grid units as

$$
p=1+\left\lfloor\frac{8{,}650{,}000}{5 W}\right\rfloor.
$$

Rounding up to the end of a bin only improves clearance to the edge row and costs at most $5(p-1) W$ nm² over all neighbors. For a tighter bound the reverse calculation gives every bin the **area at its first depth and clearance at its last**. This optimistic alternative dominates every member of the bin. Its optimum therefore bounds the full integer search from above. The table uses the largest such bound for each side. The earlier adaptive passes used different menus. For the original 37-neighbor bottom trial the coarse relaxation allows 11,172.757825 µm² including drawn metal. That calculation alone cannot settle its full-grid case. The improved frame selects 35 neighbors along this edge.

## Return to the initial row

The 37-neighbor trial is worth checking separately because the accepted edit changes which neighbors are selected. After reviewing the coarse result we [ran both directions again](original.json) on the **starting** frame with pitch 22. The total menu grew from 140 to 1,203 choices including deletions. Both sweeps recovered the same optimum. The forward sweep even chose the same 21 replacements. With the optimistic bin rule the new cap on fill alone is 5,745.980100 µm². Adding the fixed drawing gives 10,957.989200 µm², at least **3.436240 µm² short** for the original selection. This check leaves the earlier history and the twelve later bounds unchanged.

## Reproduce

From the repository root use Python 3.11 or newer, KLayout 0.30.14 and a C++17 compiler. The fetch option obtains the pinned public comparison inputs when absent.

~~~sh
python3 -Bu -m unittest -v manufacturing.panels.full_setback.junction.edge.test_edge
python3 -Bu -m manufacturing.panels.full_setback.junction.edge.audit --fetch
python3 -Bu -m manufacturing.panels.full_setback.junction.edge.audit --fetch --solve
~~~

The short audit checks the record and source digests, replays the accepted coordinates on the original wires, checks separation and recomputes the bound arithmetic. Use the last command to regenerate every finite optimum and upper bound. It builds both engines in a temporary directory and requires byte-identical results. The [small-grid checks](miniature.py) enumerate 77,457 candidate edge rectangles and 1,939 neighbor assignments over 340 cases. During development they caught a missed unit interval at the left end of a wire's clearance zone. The permanent corner test requires area 9 where the defective calculation allowed 21.

**HOLD.** This is a detached geometry calculation under the manual spacing interpretation. No new process stream, timing result, manufacturing approval or physical observation follows from it. The [stricter rule interpretation](../../../tile-repair.md) and the [separate layout studies](../../../) have different assumptions.
