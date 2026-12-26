# Metal2 with the full edge distance

The first joint search recovered 18.240425 µm² in the one layout where the earlier method needed a smaller edge distance. The best of these trials reached **34.951858%**, 15.077440 µm² below the 35% target. This is a failed density test, with no proof of infeasibility. The [previous 400 nm diagnostic](../tile_edge/) keeps its separate result. The original GDS and any submission files are unchanged.

[Registered conditions](https://github.com/nazeeh111/Silicon-Verdict/blob/a6d8eff4d877c9a41d73bddba16611829ed7e17d/manufacturing/panels/full_setback/plan.md) · [Move log and all 32 states](records/strip_trials.json) · [Independent enumeration](oracle.py)

## Third series

Allowing deeper splits reduced the deficit to **10.284240 µm²**. The final 1,109 rectangles and unchanged Metal2 cover 10,951.141200 µm² or 34.967162%. This still fails the area test. All [eight attempts](records/patches.json) started at the preceding geometry, and each trial kept its incumbent on equal area. Of 2,778 proposed neighborhoods, 46 became stale after another move. The solver tested 2,732 and accepted 12. Only the gains along this path can be added.

| Maximum group | Cut budget per axis | Accepted | Cumulative deficit (µm²) |
| ---: | ---: | ---: | ---: |
| 7 | 18 | 4 | 11.082290 |
| 8 | 21 | 4 | 10.476215 |
| 8 | 20 | 2 | 10.347365 |
| 9 | 22 | 1 | 10.327265 |
| 10 | 24 | 0 | 10.327265 |
| 7 | 24 | 0 | 10.327265 |
| 12 | 27 | 1 | 10.284240 |
| 12 | 26 | 0 | 10.284240 |

[Window selection](joint.cpp) grows a connected set of neighbors, removes its islands locally and retains all other obstacles. Each axis gets a finite list of cut positions based on current faces, legal free regions and gaps. A cut reserves 420 nm between its children. [The recurrence](mesh.hpp) takes the best single island or any pair of child solutions at any listed cut, with no preset tree depth. For each free rectangle and subwindow the best single island occupies the capped width and height of their intersection. When the same area fits in a shorter menu interval the shorter state already provides that score. Induction on the two interval lengths proves optimality within **that recursive cut menu only**. Corners that share space diagonally, different cut positions and unsplit arrangements with several islands can fall outside it.

For a proposed replacement within 10% of the local incumbent, both orders of the earlier axis optimization can improve the faces. This refinement may leave the cut menu. Only an increase of the actual area survives. The [independent reader](patches.py) checks spacing to retained and new islands and all conductors, the search window, area, full transcript and final coordinates. A [separate enumerator](check_mesh.py) counts every legal single rectangle on small grids and tries every allowed recursive cut without the shortcut. Its 704 tests include a room for six maximum-size squares and a control with one less cut. An earlier test set never exercised more than four leaves. Malformed moves, changed transcripts, grid and boundary errors have negative tests.

~~~sh
python3 -B -m unittest manufacturing.panels.full_setback.test_patches
python3 -Bu -m manufacturing.panels.full_setback.patches --fetch
python3 -Bu -m manufacturing.panels.full_setback.patches --solve --fetch
~~~

The first reconstruction checks the project records and earlier move sequences. The last command also compiles the new C++17 solver and recomputes all eight trials. No process or layout approval is implied.

## Second series

The [second record](records/axis.json) reaches **34.962395%** with 1,111 islands. The total is 10,949.648250 µm², still 11.777190 µm² short. The complete geometry can be recovered from the source stream and compact move logs. No circuit, reference timing file or manufacturing submission has changed.

| Starting point or search | Deficit (µm²) |
| --- | ---: |
| First series | 15.077440 |
| Three wider scans | 13.248490 |
| One fixed rectangle and up to four cut rectangles | 12.384640 |
| Larger quota at the same stage | 12.384640 |
| Revisit one grid line at a time | 12.089765 |
| Alternative anchor positions | 12.084440 |
| Optimize all horizontal faces, then vertical | 11.777190 |
| Vertical first, then horizontal | 11.777190 |

[Anchor search](pivot.cpp) ranks a proposed rectangle by how much area it could preserve if the surrounding islands only shrank. It removes the conflicting islands and evaluates joint replacements with the chosen rectangle fixed. This is a heuristic. The second anchor setting checked 8,122 candidates with no accepted change.

### An independently checkable bound along one axis

Fix the vertical extents of every island. Keep the left-to-right order of every pair of shapes whose vertical separation is less than 420 nm, including wires. Integer horizontal coordinates then obey inequalities of the form `u − v ≤ c`. For two islands with vertical separation `d` in grid units, their horizontal gap must be at least `ceil(sqrt(84² − d²))`. A reference coordinate supplies the fixed wire and block boundaries. Each island contributes its height times its right coordinate minus its height times its left coordinate.

For any tight inequality a unit increase of `u` forces an increase of `v`. [The optimizer](axis.hpp) finds a maximum-weight set closed under those implications by a minimum cut. If the reference vertex moves, translate all coordinates back by the same amount. Take a positive-gain move up to the next active constraint. Keep the incumbent on ties.

[The Python verifier](dual.py) checks every proposed coordinate. It enumerates collisions one physical grid step beyond the candidate geometry, then tries to balance the face weights with nonnegative flows along the resulting tight inequalities. If the balance succeeds, the objective change of **any** feasible ordered motion is the sum over these flows times `Δu − Δv`. Every term is nonpositive. This independently proves an upper bound equal to the reported area for that direction. The argument applies after transposition as well. [Small grids](check_axis.py) and [negative controls](test_dual.py) test both readers.

Both orders reached the same coordinate hash. Further individual axis passes could not improve the area. The certificate permits no change to the fixed projections, relative orders or island count. Rearrangements and coordinated changes on both axes remain open.

```sh
python3 -B -m unittest manufacturing.panels.full_setback.test_dual
python3 -Bu -m manufacturing.panels.full_setback.motion --fetch
python3 -Bu -m manufacturing.panels.full_setback.motion --solve --fetch
```

The first replay checks the archived moves and both direction certificates. The last command also compiles the C++17 programs, runs the 264 small-grid comparisons and repeats the second series. Use the separate first-series command below to recompute its starting point. The density test remains failed. **HOLD** applies to every diagnostic.

## First series

The target was 10,961.425440 µm². Each rectangular island had sides from 1 through 5 µm on the 5 nm grid. All kept at least 420 nm to the four sides of the block and at least 420 nm Euclidean distance to each other and to drawn Metal2. The experiment uses the manual dimension interpretation. The [strict-class obstruction](../tile-repair.md) remains.

| Incumbent or alternative | Islands | Shortfall (µm²) |
|---|---:|---:|
| Earlier merged endpoint | 1,124 | 33.317865 |
| First joint pass | 1,109 | 24.649965 |
| Second joint pass | 1,108 | 18.994040 |
| Diagonal pairs from first pass | 1,108 | 21.420090 |
| Compatible subset of both | 1,109 | 18.732765 |
| Three wider neighborhood passes | 1,110 | 17.172015 |
| First two edge strips merged | 1,109 | 15.859040 |
| Ten further strip proposals merged | 1,110 | 15.077440 |

We evaluated 21,176 neighborhoods and kept 79 area-increasing replacements across the six scan passes. The two branches share one start. Their gains cannot be added. Both the merged pair and the final layout had no vacant minimum square when all other shapes were fixed. This only rules out a pure insertion.

## What the code optimizes

1. [Free rectangles](space.hpp) removes forbidden origins of 1 µm squares using integer distance tests. A contiguous rectangular block of legal origins describes the union of its squares. A histogram sweep lists the maximal such blocks. The independent reader enumerates every rectangle directly on small examples.
2. [Joint cuts](split.hpp) can replace a neighborhood by up to four islands. Split the window on either axis, then optionally split each half in the perpendicular direction. For fixed supporting blocks and inner splits, the area varies linearly between the limits imposed by minimum size, maximum size and clipping. The algorithm tests those limits. The best left-hand area can only grow as the split moves right, and the best right-hand area can only shrink. Their separate maxima bound the sum throughout an interval.
3. [Pairs](diagonal.hpp) also consider diagonal separation where both coordinate gaps are below 420 nm. Each coordinate allocation between two boxes has two extreme choices after minimum sizes. A bilinear objective reaches its maximum at some combination of extremes. Both diagonal orientations are included.
4. [Bands](band.hpp) use a finite menu of outer cuts and exact inner splits. The recurrence keeps the best preceding area, skips unused space or adds a strip with up to two islands. In a reduced test we initially excluded an empty prefix too short to contain an island. That cost one unit of area on a 21 by 20 grid. Including empty prefixes restored the optimum of 16 and reproduced both full-size pilot proposals byte for byte.
5. The [merge](../../density/combine.py) optimizes only among two candidate sets. The [reader](series.py) checks the removed and added islands, coordinates, spacing, total area and recorded solver output. The solver makes no claim of globally optimal packing. The search is adaptive and the same layout prompted it.

## Reproduce

The first command uses the previously published geometry archives and checks the stored moves. A full solve requires a C++17 compiler and takes longer. Run from the checkout root and omit `--fetch` with an existing evidence cache.

~~~sh
python3 -Bu -m manufacturing.panels.full_setback.series --fetch
python3 -Bm unittest -v manufacturing.panels.full_setback.test_series
python3 -Bu -m manufacturing.panels.full_setback.oracle --count 768
python3 -Bu -m manufacturing.panels.full_setback.series --solve --fetch
~~~

All distances and areas here refer to a detached geometric model. The results do not qualify a chip, an integrated carrier or a process interpretation. **HOLD.**

## Which regions still have room for improvement?

[Two independent computations](junction/) agree on 472 regions. In 374 the present area meets an upper bound even if the islands can be replaced, split or moved. The other 98 remain open. The last two perturbation runs gained no area. The 420 nm test remains 10.284240 µm² short. [Check the per-region numbers](junction/regions.csv).
