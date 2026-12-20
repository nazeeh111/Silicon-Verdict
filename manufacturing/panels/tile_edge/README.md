# How much room is left at a one-tile boundary?

The exchanged Skip 8 and Direct layout reached **35.047802% Metal2 coverage with a 400 nm setback**. That leaves 14.970735 µm² above the stipulated minimum. The same search missed the target by 26.432890 µm² at 405 nm and by 33.317865 µm² at 420 nm. The 400 nm solution cleared the standalone carrier-fork deck and the controlled device comparisons. It remains a detached diagnostic. **Fabrication is on hold.**

[Plan before this search](https://github.com/nazeeh111/Silicon-Verdict/commit/bfc0c85138674eb67289a65df9a34c411b8e4305) · [All 43 choices](records/selection.json) · [Rectangle sweeps](records/sweeps.json) · [Neighbor checks](records/clearance.json) · [Carrier checks](records/report.json) · [Alternate Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50690454981)

## The search

Start with the [earlier pair search](../tile-neighbors.md). It missed the target with a 420 nm margin and passed at 210 nm. Reuse both original candidate sets. For each, hold off-line islands fixed and solve the placement of the islands intersecting one grid line. Sweep both axes four times using the [line implementation](../perimeter/strip.cpp). Clip the resulting 210 nm pool at each tested margin and merge it with the 420 nm pool, maximizing area within the two finite pools. Keep the largest margin reaching 35%. No global optimality follows from these local steps.

The tile is 202.080 × 154.980 µm. The threshold is 10,961.425440 µm². The manual interpretation allows rectangular sides from 1 through 5 µm on a 5 nm grid. Separation between each island and any other island or existing conductor within the layout stays at least 420 nm. The setback below is a separate distance to the layout boundary. The previously established [strict-class shortfall](../tile-repair.md) still applies.

| Setback (nm) | Islands | Clipped pool (µm²) | Merged (µm²) | Margin (µm²) |
|---:|---:|---:|---:|---:|
| 210 | 1,136 | 11,101.364450 | 11,101.364450 | +139.939010 |
| 390 | 1,134 | 10,983.983950 | 10,988.486675 | +27.061235 |
| 395 | 1,134 | 10,980.846725 | 10,985.522375 | +24.096935 |
| **400** | **1,132** | **10,970.495950** | **10,976.396175** | **+14.970735** |
| 405 | 1,124 | 10,928.585400 | 10,934.992550 | −26.432890 |
| 420 | 1,124 | 10,919.869950 | 10,928.107575 | −33.317865 |

Thirty-nine of 43 settings met the area target. The selected GDS has SHA-256 `700f2f8046c055e93ff2c617a69f0303a7d441a6aa733e2502a1ab70ecce3a8f`. The original routed bytes can be recovered by removing the inserted records. The two endpoint sweeps and selection record reproduced byte for byte on macOS and Linux. The small-case oracle checked 44,803 candidate rectangles in 200 examples.

## Boundaries, addresses and assumptions

For every ordered pair of the six one-tile layouts, including self pairs, check eight possible abutting directions and four possible reflections of the second block. The 1,152 cases per set produced no sub-420 nm spacing between new fill and neighboring fill or existing Metal2, both before and after the change. All cases share a small set of layouts. The negative controls include a reflected self pair at 200 nm separation, where shifting by 220 nm is necessary, plus a 220 nm fill-to-wire gap in both directions.

The dated [expanded carrier map](../../../characterization/shuttle27/expanded/) contains 526 drawn outlines spanning 560 positions. The smallest gaps in the grid are 15.360 µm horizontally and 3.780 µm vertically. We accounted for the six larger outlines and converted display rows to selector coordinates. The closest boundaries among the eight proposed blocks are 3.780 µm apart. Those footprints are a hypothetical assignment. Unknown wiring, obstructions, neighboring projects, package access and the actual carrier layout still require separate checks. A conductor on an arbitrary abutting boundary could approach the new fill within 400 nm. This exercise cannot guarantee 420 nm for such a neighbor.

## Carrier-process reproduction

The [technology audit](../../../characterization/shuttle27/technology.py) pins the source revision `e73adb4045731ddec21634146d536380057f6a26` and the carrier-fork revision `04d45a1494e8f6d3337971e7105ee6b456ad9d38`. Each run repeated the bare and diagnostic checks, including the main, antenna, density and maximal decks. In each run the bare stream produced four density markers, and the filled diagnostic produced zero. Every intended schematic matched. Both a device-width mutation and a flip-flop substitution were rejected on each of the 14 checks. There are 13 distinct GDS geometries in those checks because two runs share the same bare layout.

| Lane order | Recovery | MOS with multiplicity | Bare capacitors | Diagnostic capacitors | Purpose-control capacitors |
|---|---|---:|---:|---:|---:|
| Direct, Neural | [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50690354950) | 14,940 | 219,721 | 216,378 | 321,080 |
| Neural, Direct | [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50690370063) | 14,988 | 222,241 | 219,193 | 323,326 |
| Neural, Skip 8 | [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50690384846) | 15,040 | 229,520 | 226,079 | 326,741 |
| Skip 8, Neural | [Retry](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50691126244) | 14,926 | 219,871 | 216,832 | 321,641 |
| Direct, Skip 8 | [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50690416997) | 15,028 | 218,183 | 215,251 | 312,498 |
| Skip 8, Direct (210 nm) | [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50690436618) | 15,000 | 233,013 | 229,757 | 333,154 |
| Skip 8, Direct (400 nm) | [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50690454981) | 15,000 | 233,013 | 229,754 | 333,371 |

The two orientations ending in Direct each have an additional pair of antenna diodes. The [initial Skip 8 and Neural run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50690404111) failed during package setup when an unrelated vendor repository returned HTTP 403. The retry [limited the package sources](https://github.com/nazeeh111/Silicon-Verdict/commit/7778163f6a692bbc8a94937532a9fa713bbfbc7f) for the extractor build. It used the same design and checker inputs.

For 19 of the 21 exports the input GDS was identical to the source-process reference, including one repeated bare control. All 19 exported SPICE texts were identical across the two checkouts. Intermediate files still differed. The alternate diagnostic and its purpose control changed geometry and both exported texts changed. The two filler exports list 18,710.81735 fF at the earlier margin and 18,709.48802 fF at the new margin. This aggregate alone yields no estimate of the change on a selected wire. Keep the [frozen per-wire study](../../loading/tile-results.md) and the original timing predictions separate.

## Replay

The default checks use the compressed records in a normal checkout. The first online check reconstructs the original layouts, reads all capacitor records and repeats the neighbor study. The last command uses a C++17 compiler and a new directory to repeat the entire line search. The two geometry records should match the checked-in bytes.

~~~sh
python3 -B -m unittest -v manufacturing.panels.tile_edge.test_edge
python3 -B -m manufacturing.panels.tile_edge.audit
python3 -B -m manufacturing.panels.tile_edge.audit --fetch
python3 -B -m manufacturing.panels.perimeter.tiny
python3 -B -m manufacturing.panels.tile_edge.geometry --solve build/new-perimeter
cmp build/new-perimeter/sweeps.json manufacturing/panels/tile_edge/records/sweeps.json
cmp build/new-perimeter/selection.json manufacturing/panels/tile_edge/records/selection.json
~~~

To repeat the tool runs, use the [manual workflow](../../../.github/workflows/reproduce.yml) stage `process-tile-carrier` with each of the six `manual-` panels and `edge-carryflipbase`. Each [receipt](records/) includes the run, archive commit and complete file hashes. Keep all diagnostic and purpose-control copies outside submission archives.
