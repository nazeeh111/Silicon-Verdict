# Metal2 with the full edge distance

The first joint search recovered 18.240425 µm² in the one layout where the earlier method needed a smaller edge distance. The best of these trials reached **34.951858%**, 15.077440 µm² below the 35% target. This is a failed density test, with no proof of infeasibility. The [previous 400 nm diagnostic](../tile_edge/) keeps its separate result. The original GDS and any submission files are unchanged.

[Registered conditions](https://github.com/nazeeh111/Silicon-Verdict/blob/a6d8eff4d877c9a41d73bddba16611829ed7e17d/manufacturing/panels/full_setback/plan.md) · [Move log and all 32 states](records/strip_trials.json) · [Independent enumeration](oracle.py)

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
