# Where more Metal2 could still fit

On the 420 nm setback test, **374 of 472 independent regions are already full in the sense of optimal area**. They contain 461 of the 1,109 existing islands and 1,450.196925 µm² of fill. No permitted change in their sizes, positions or number can raise that area. The other 98 regions remain open. The two searches here saved no area. The total stays **10.284240 µm² short** of 35%. HOLD.

[Conditions fixed before this search](https://github.com/nazeeh111/Silicon-Verdict/blob/bb5c6bd87f65df886a790ea8d946e1a0c842fa1d/manufacturing/panels/full_setback/junction/plan.md) · [Per-region bounds](regions.csv) · [Results and hashes](report.json) · [Previous stream](../third-series.md)

| Integer-area comparison | µm² |
|---|---:|
| Drawn Metal2 held fixed | 5,212.009100 |
| Existing rectangular fill | 5,739.132100 |
| Total | 10,951.141200 |
| Threshold | 10,961.425440 |
| Upper bound on total, including all unresolved regions | 11,510.824050 |

These upper bounds leave as much as 559.682850 µm² unaccounted for. That number is slack in a relaxation. It is not achievable area. The largest allowance in one region is 221.210875 µm² along the lower edge. The bounds cannot establish either that the target is feasible or that it is impossible. The earlier [strict dimensional interpretation](../../tile-repair.md) is a separate problem. We made no new layout stream, timing run, foundry submission or physical measurement.

In a [subsequent perimeter search](edge/), moving a complete edge row and selected neighbors together gained 0.154825 µm². That study begins with the same layout used here. The gap after the edit is 10.129415 µm².

## Inputs and reproduction

The adaptive [third search](../patches.py) improved the starting point named in the plan. Both new perturbations and all reported bounds use its [exact last geometry](https://github.com/nazeeh111/Silicon-Verdict/blob/50e6f2ffde4947cbb620a685cc2647b71b01d8c8/manufacturing/panels/full_setback/records/patches.json), without selecting an electrical result. The 21,573 original wire boxes are identical. The first, preliminary partition used the older 1,111-island frame. The components depend on the wires and boundary alone. The input, plan, solver, coordinate, and table digests identify the reported run.

From the project root use Python 3.12, the project's KLayout environment, Git and a C++17 compiler. The first command only checks records and fault controls. The second reconstructs the original geometry from public evidence and runs the independent column sweep. The third repeats that sweep, both perturbations, the maximal-support computation and the exhaustive miniature comparisons. Omit `--fetch` when the pinned evidence is already available.

```sh
python3 -Bu -m unittest -v manufacturing.panels.full_setback.junction.test_regions
python3 -Bu -m manufacturing.panels.full_setback.junction.audit --fetch
python3 -Bu -m manufacturing.panels.full_setback.junction.audit --fetch --solve
```

## Why regions can be solved independently

Use integer steps of 5 nm. An island has side lengths from $m=200$ to $M=1000$. Put $g=84$. Rectangles interfere if the sum of the squared nonnegative coordinate gaps is **less** than $g^2$. Equality is allowed. The physical edge is inset by $g$ on every side.

Every legal island is the union of its minimum squares. Their origins fill an integer rectangle. Conversely, a rectangular array of allowed origins yields a wire-clear rectangle when each square is restored. The [support search](chains.hpp) uses [the existing enumerator](../space.hpp) to find all 318,156 maximal rectangles before the upper side cap is applied. Connect two of them if they interfere. Each island lies in at least one such rectangle. All rectangles containing it lie in one component. An interfering pair of islands forces an edge between their supports. The CSV bounding boxes are for identification. They need not be spatially disjoint.

The independent [column program](columns.cpp) uses no maximal supports. It subtracts forbidden origins directly at each horizontal distance from each wire, then scans vertical runs of legal origins. Union the minimum squares on each run. To join a new run to existing runs, retain the most recent physical column reaching each integer ordinate, endpoints included. If an older run at that ordinate could interfere, the more recent one could too and the two earlier runs must already have joined. Every nearest pair of vertical intervals has integer closest points. This tests every possible contact. A support is a connected union of these squares, so both constructions induce the same regions. Each legal incumbent is assigned by its lower left square, checked again with the axes exchanged.

## Area bounds without fixing island count

For each projection onto $x$, first ask whether any unit column of the available material has transverse span at least $2m+g$. If none does, two feasible islands cannot overlap in a column, so their projections form an ordered sequence. Index an island by its left and right faces $x,u$ and height $h$. Legal heights range from $m$ to the lower of $M$ and the tallest support covering the interval. The independent computation obtains the same heights by intersecting **all** vertical runs of legal origins across columns $x$ through $u-m$.

A previous right face $e$ at distance $d=x-e$ at least $g$ permits the entire earlier prefix optimum. For $0\le d<g$, the two intervals in $y$ must be disjoint. With previous height $k$, the following condition is necessary. Here $[L_e,U_e]$ encloses every possible vertical extent at the previous right face, and $[L_x,U_x]$ does the same at the new left face.

$$
k+h \le \max(U_e-L_x,U_x-L_e)-\left\lceil\sqrt{g^2-d^2}\right\rceil .
$$

The best area ending at $(u,h)$ is bounded by maximizing the allowed predecessor score plus $(u-x)h$. One program stores a prefix maximum over last-height caps only where a short gap could need it. The other stores every height before taking prefix maxima. We may admit incompatible vertical placements. Every feasible sequence is admitted. A traceback can be used as a replacement only after the actual distances pass. In the first, weaker calculation the right side was tested against just $2m$. It saturated 347 regions. Retaining both heights settles 27 more. To repeat the first calculation the full replay passes `--minimum-heights` to the same solver. The `comparison` object in [the record](report.json) lists all newly settled IDs and the old pair of limits for every changed row. The short replay restores the old table, checks its digest and tests that every directional bound is at least as tight as before.

If the narrow-column condition fails, each connected available vertical interval of length $L$ has at most

$$
\max_{q\geq1,\;qm+(q-1)g\leq L}\min(qM,L-(q-1)g)
$$

occupied steps in that column, or zero if the set is empty. Sum over columns. One computation checks the adjacent integers at the crossing of the two terms, the other enumerates all counts. Repeat with axes swapped and take the **minimum** of the two resulting area bounds in each component. Equality with the verified incumbent proves optimal area there, without asserting uniqueness.

## Attempts and controls

[Interrupt a single island](interrupt.cpp) in a cavity with other islands initially fixed. Generate alternative large supported rectangles, then move a neighborhood by alternating the exact [ordered face solver](../axis.hpp) for up to 14 steps, starting with each axis. The initial interruption may lose area. Keep only a complete net improvement. Distances below are grid units. The diversity filter uses the sum of the four absolute face changes.

| Neighbor radius | Cavity padding | Minimum proposed area relative to old | Diversity | Visit order | Trials | Accepted |
|---:|---:|---:|---:|---|---:|---:|
| 255 | 230 | 81% | 18 | forward | 4,094 | 0 |
| 424 | 565 | 52% | 8 | reverse | 18,340 | 0 |

Both runs include the unchanged seed and can repeat an endpoint. The counts refer to solver starts. They do not count distinct geometries. This neighborhood search cannot certify optimality.

[Reduced grids](miniature.py) use $m=3$, $M=7$, $g=5$. The independent Python enumeration evaluates the exact best compatible subset of legal rectangles. An earlier comparison failed on a 15 by 23 grid because the programs used opposite section directions for one fallback. We aligned the labels and the computation, then repeated all cases. The two programs now agree on every per-direction bound in 254 cases with 25,919 legal candidate rectangles. The bound equals the exact optimum in 249 cases including empty grids. It is conservative in five. Of the 254, 122 have a positive optimum. The [fault controls](test_regions.py) reject changed regions, missing or duplicated records, area changes, unexpected edits and inconsistent solver arguments.
