# Two new placements in the one-tile adder test

Increasing the starting placement target changed both layouts. **Skip 8 still had the lower required period in all six timing comparisons.** The difference grew by as much as 785.321 ps in one order and shrank by as much as 96.535 ps in the other. Both new detached metal proposals met the 35% Metal2 target with 420 nm to each edge. Neither proposal has integrated signoff.

[Placement plan](plan.md) · [Input digests](registered.json) · [Placement log values](placement.json) · [Every timing comparison](records/contexts.csv) · [Summary](records/comparison.json) · [Subsequent geometry and loading questions](post-layout.md)

## What changed in the physical designs

These are two *conventional* 32-bit adders with the launch, capture, bypass and reference circuitry of the [two-lane experiment](../). Each occupies a lane on one 202.08 × 154.98 µm macro. Exchange the two programs, build both ways and keep the two answers. The four other assignments involving the learned adder retain their original layouts.

The [76% and 78% requests](../density78/) both started at 80% and produced the same geometry within each order. The [new builds](https://github.com/nazeeh111/Silicon-Verdict/tree/928191c4976d4690b3a7280773406717eb3999ac/asic/carrytile/density82) change only the two digits in `PL_TARGET_DENSITY_PCT` against the 76% inputs. GPL-0023 now reports 82% for both orders. The feasible minimum remained 80%. The exchanged assignment received seven congestion adjustments and reached minimum reported congestion at 83.96%. Final cell utilization and Metal2 area are different quantities.

| First lane | State origins moved / 142 | Changed orientation / 142 | Calibration origins moved / 143 | Signal route, µm | Delay cells |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Direct](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51947985947) | 139 | 85 | 140 | 58,165 → 63,709 | 171 → 182 |
| [Skip 8](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51948036082) | 142 | 93 | 141 | 65,599 → 60,581 | 178 → 179 |

Counts of changes overlap. Route lengths and delay counts run from the original 76% request to the new build. The gate netlists also changed. Isolating a wire-length effect would require a different intervention.

Both builds carry the ABC combinational diagnostic and DPL-0700, DRT-0349 and PDN-1051 warnings. We retained them. The first legalizer negotiation still had 30 and 4 cells to place respectively. The second completed. The [independent site check](sites.py) uses the LEF cell widths and the final DEF origins and orientations. It checks every one of 409 × 39 sites per macro, including filler cells, across the old and new pair.

Each new build passed ten Tiny Tapeout prechecks, block DRC and macro LVS with standard cells treated as black boxes. The [separate logic and timing records](https://github.com/nazeeh111/Silicon-Verdict/tree/99d8cde5cf0350c2439dfe11c511d54ff9145fba/audit/carryline-reports) include the state checks, nine negative controls and an extracted-path analysis. The gate scoreboard ran 544 trials, 15,776 comparisons and 18 guards per build. Neither has a recorded fanout violation or electrical waiver. The smallest reported hold slack was 124.121 ps for Direct first and 129.761 ps for Skip 8 first. These checks apply to the unmodified archives.

## How much did the timing gap move?

Take the maximum modeled arithmetic period over 32 destination bits and both launch signs **separately for each lane**. Subtract Skip 8 from Direct. A positive number favors Skip 8. The last column compares this difference with the earlier request in the same lane order and library corner. The 50 ps threshold was set before building.

| First lane | Library | Direct (ns) | Skip 8 (ns) | Gap (ps) | Change in gap (ps) |
| --- | --- | ---: | ---: | ---: | ---: |
| Direct | Fast | 34.861394 | 34.174910 | 686.484 | −21.174 |
| Direct | Typical | 51.839592 | 50.904284 | 935.308 | −55.060 |
| Direct | Slow | 82.663903 | 81.247706 | 1,416.197 | −96.535 |
| Skip 8 | Fast | 34.471363 | 33.571226 | 900.137 | +337.927 |
| Skip 8 | Typical | 51.254915 | 49.948661 | 1,306.254 | +491.489 |
| Skip 8 | Slow | 81.788436 | 79.697749 | 2,090.687 | +785.321 |

Across twelve combinations of assignment, corner and polarity, all 180 consecutive tap differences were positive. The 24 arithmetic maxima and 24 bypass maxima each lay more than 50 ps from both reference endpoints. This is a necessary check on the range of the on-chip reference. It says nothing about where a particular input transition will fail or how accurately an external instrument can deliver an edge. The six comparisons share two modeled layouts.

## Detached density and device checks

Apply the [same ordered search](../density78/search.md) as in the repeat. Direct first reached the working target in the base scan. The exchanged assignment used the four line cycles. We stopped at the first eligible result on each side. In the older geometry, the same search missed by 11.548215 µm² on exchange. Placement varied here. Comparing those areas cannot establish an improvement to the fill solver.

| First lane | Metal2 islands | Total Metal2 (µm²) | Excess over 35% (µm²) | Bare / altered standalone markers |
| --- | ---: | ---: | ---: | ---: |
| [Direct](https://github.com/nazeeh111/Silicon-Verdict/tree/c84acbd50cf6ceaf2d67974eb2294874397396a8/audit/carrier27/tile-edge/reports) | 1,106 | 11,481.667500 | +520.242060 | 4 / 0 |
| [Skip 8](https://github.com/nazeeh111/Silicon-Verdict/tree/5e45bad78035146e1c4672db6d668649f5191feb/audit/carrier27/tile-edge/reports) | 1,157 | 11,072.986300 | +111.560860 | 4 / 0 |

The carrier-fork standalone deck includes density checks beyond the earlier block flow. Both original streams have four markers under this interpretation. Both detached copies cleared the deck. The separate device checks matched the powered references and rejected width and flip-flop faults on each bare and altered stream. The copies use the manual rectangle rule. The stricter interpretation, the actual carrier rules and permission to insert metal remain separate questions. No timing result above applies to an altered stream.

## What happens at a shared edge?

For a [subsequent check](post-layout.md), combine these two proposals with the **four original diagnostic copies involving Neural**. The [neighbor record](records/neighbors.json) pins the six stream identities. All 36 ordered pairs, including self-pairs, passed in eight abutting directions and four relative reflections. The resulting 1,152 tests check gaps involving new Metal2 islands. They do not cover signal-to-signal routing, carrier straps or density windows.

There is a simple independent bound. For two axis-aligned rectangles with disjoint interiors, at least one coordinate separates their outlines. Every inserted rectangle is at least 420 nm inside its own outline. Every wire stays inside its own outline. Along the separating coordinate the gap is therefore at least 420 nm for island to wire and 840 nm for island to island. Reflection preserves the bound. [The checker](neighbors.py) evaluates the insets on every rectangle before filtering the boundary. A [415 nm counterexample](test_neighbors.py) must fail. The outlines in the dated public example are unassigned. This construction does not pool the timing of six differently obtained placements.

## Lower totals can hide higher loads

The follow-up was recorded **after** the aggregate sums were known, before inspecting individual wire changes. All values below are computed. The drawing-purpose control puts the same inserted rectangles on a different purpose.

| First lane | Bare (fF) | Fill (fF) | Drawing control (fF) | Data nets lower / equal / higher | At least 0.01 fF lower / higher |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | 18,535.23226 | 18,462.97935 | 22,595.48798 | 339 / 23 / 111 | 191 / 46 |
| Skip 8 | 17,786.88685 | 17,717.54766 | 21,966.90421 | 368 / 26 / 81 | 172 / 19 |

The first three numbers are sums of capacitor entries from Magic. For the last two columns, the [network comparison](verify_loads.py) aligns the extracted devices and paths to the schematic, eliminates floating nodes at zero net charge and holds other terminals fixed. It checks each exact diagonal change against independently calculated numerical bounds. Of 948 data nets counted within their own layouts, 192 gained capacitance and 65 gained at least 0.01 fF. Grounded, coupling and floating-node terms enter the two calculations differently. Neither calculation estimates switching energy without a stimulus and an electrical model.

The [archived reports and graphs](https://github.com/nazeeh111/Silicon-Verdict/tree/060cb7205a175d29a9d9e6d9dc1b5cc8ace54a6b/audit/carryline-reports) cover 960 paths per layout. The 64 lane endpoints and 16 reference endpoints appear in two modes, three corners and two launch signs. The following populations overlap, so their counts must not be added.

| Population | Direct first, lower / equal / higher | Skip 8 first, lower / equal / higher |
| --- | ---: | ---: |
| Arithmetic mode | 327 / 23 / 110 | 359 / 26 / 77 |
| Bypass mode | 251 / 12 / 63 | 262 / 17 / 51 |
| Bit 31 | 156 / 5 / 35 | 165 / 2 / 25 |
| Reference taps | 152 / 4 / 18 | 157 / 0 / 16 |
| Clocks | 25 / 0 / 4 | 24 / 0 / 3 |

## Replay or recover the designs

Use Python 3.12 or later from the repository root. The first group checks the compact local records. The second retrieves the archived evidence into temporary Git databases and removes them on exit. The fill solver needs a C++17 compiler and the KLayout 0.30.14 Python package. The [placement](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51950827584), [fill](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51952383940) and [network and neighbor](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51959164511) replays run on public Linux workers.

~~~sh
python3 -Bu -m asic.carrytile.density82.audit
python3 -Bu -m asic.carrytile.density82.sites
python3 -Bu -m asic.carrytile.density82.process_check
python3 -Bu -m asic.carrytile.density82.verify_loads
python3 -Bu -m asic.carrytile.density82.neighbors
python3 -Bu -m unittest discover -s asic/carrytile/density82 -t . -v
~~~

~~~sh
python3 -Bu -m scripts.temporary_replay placement-transfer
python3 -Bu -m scripts.temporary_replay fill-transfer
python3 -Bu -m scripts.temporary_replay transfer-networks
python3 -Bu -m scripts.temporary_replay placement-panel
~~~

To keep the **original** review ZIPs and source in a new directory, run `python3 -Bu -m asic.carrytile.density82.delivery --fetch --extract build/review82`. That explicit extraction keeps Git objects in the current checkout. No detached stream replaces a delivery file.

**HOLD for fabrication.** The outstanding work includes selecting a host and exact placement, obtaining its density rules, repeating extraction and timing on the final carrier, checking integrated DRC and LVS, and qualifying a clock source, instruments and board. Any physical experiment needs a new frozen forecast and explicit authorization. See the [continuation procedure](../../../docs/continuation.md).
