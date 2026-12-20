# What fit the 384-tile IHP 27a map?

**Historical snapshot at 12:19 UTC.** The [later 560-tile configuration](../expanded/) changes the answer for tall blocks. This page preserves the first measurement and the original placement controls.

**No two-row design fits the fourteen visible free cells without moving existing allocations.** The [status display](https://app.tinytapeout.com/shuttles/ttihp27a) loaded at about 12:19 UTC on December 20, 2026. The positions describe that snapshot only. The organizer may rearrange projects or allocate space differently. This calculation confers no booking, integration approval or authority to spend.

![Occupancy in the 24 rows of the dated public drawing](drawing.svg)

## Choice at fixed allocation

Each candidate in a pair must have its own selector branch. This is a placement control in the proposed study. The two designs still share a chip and its environment. The counts are distinct footprints or unordered pairs of footprints. The [earlier calculator table](../../ihp-prices.json) and [two repeat checks](page.json) use the academic/industry tier. The estimates below assume one basket of three kits, economy shipping and shared access to every purchased block. Confirm the actual grouping, project fees, taxes and shipping.

| Physical outlines requested | Fits on the displayed free sites | Minimum reservations moved under the hypothetical rule | Three-kit estimate |
|---|---:|---:|---:|
| One 1×1 | 14 | 0 | €1,025 |
| Two 1×1 | 48 pairs | 0 | €1,105 |
| One 1×2 | 0 | 2 | €1,105 |
| Two 1×2 | 0 | 4 | €1,265 |
| One 2×2 | 0 | 4 | €1,265 |
| Two 2×2 | 0 | 8 | €1,585 |

Spending **€0** is the current decision. Ask the organizer whether they can confirm the correct rectangles, distinct selector branches, shared die and order terms before treating any option as available. Then require a full integrated geometry review, acceptable electrical and timing checks, qualified stimulus and readback, a measurement uncertainty budget and a prediction freeze tied to the final files.

The [four-method comparison](../../../asic/fourway/) can be represented as a pair of 1×1 macros. That pair has 48 geometrically admissible combinations on the displayed grid. Each original block still has four standalone density flags. [Physical qualification](../../access-and-cost.md) and the availability of distinct branch assignments remain open. The [one-tile accumulator](../../../asic/accumulator/) measures input lead under a specified test. Neither experiment is a substitute for the [two-tile mixed bank](../../../asic/mixed/) when the question concerns both a product and a filter.

## Why an apparent 14-tile gap may be unusable

The [anonymous list of rectangles](map.csv) has 350 visible tile rectangles covering exactly 384 cells. F denotes the legend's Available label, R denotes a Reserved label and U means everything else. The CSV stores each rendered rectangle's numerical x, y, width and height attributes multiplied by 1,000 and rounded to integers. It omits names, project links and small shapes inside the tile rectangles. The drawing scale agrees with the physical outlines in nanometers. Absolute drawing coordinates are only an index. Neither the status page nor a drawing replaces the integrated layout.

There are six open single tiles on one side of the center and eight on the other. Hence $6\cdot8=48$ unordered pairs across branches. Every free cell sits in a terminal row. A two-row block grows toward increasing row numbers from odd rows and decreasing row numbers from even rows. A block at row 0 or 23 would therefore extend outside the grid. A neighboring block from row 1 or 22 grows inward. No two-row block can use even one of the fourteen terminals. Placing two 1×1 projects side by side does not yield the physical interface of a 1×2 macro. The [pinned digital definitions](https://github.com/TinyTapeout/tt-support-tools/tree/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech/ihp-sg13cmos5l/def) include a 1×1, 1×2 and 2×2. They lack a 2×1 digital power-gated floorplan despite its entry in the [size table](https://github.com/TinyTapeout/tt-support-tools/blob/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech/ihp-sg13cmos5l/tile_sizes.yaml).

The drawing identifies the two public controls, chip ROM at drawing column 7 and row 12 and factory test at column 7 and row 13, indexed from zero. The [control record](controls.csv) places these at logical mux 0, blocks 0 and 1, respectively. This selects direct x and reversed y, giving logical row 23 with six candidate sites on mux 21 and eight on mux 23. The [address list](slots.csv) is for simulation. None of those addresses is assigned to this study. The [previous digital fixture](../README.md) used different, synthetic slots.

**Conditional exchange.** Assume the organizer can relocate ordinary single-cell digital reservations from R cells to distinct empty F cells. Keep all U cells fixed. Exclude inactive muxes and the two fixed system addresses from moves and new anchors. Do not assume a right to use reserved capacity. Each site of a two-row target must come from R. This gives the lower bound in the table. The [examples](screen.json) reach it using nonoverlapping blocks and empty destinations. The result concerns a hypothetical exchange of equal capacity. No reservation's actual mobility has been confirmed. More general rearrangements are outside the calculation.

## Verification

We use the [shuttle build instructions](https://github.com/TinyTapeout/tinytapeout-ihp-27a/blob/d2564eee50648a822456d362fdb3c50166b078f8/BUILDING.md), [system addresses](https://github.com/TinyTapeout/tinytapeout-ihp-27a/blob/d2564eee50648a822456d362fdb3c50166b078f8/modules.yaml), [16 by 24 grid](https://github.com/TinyTapeout/tt-multiplexer/blob/7c96bba11fcc9f0926e276c397cb2293961ed35d/cfg/ihp-sg13cmos5l-25.yaml) and [module placer](https://github.com/TinyTapeout/tt-multiplexer/blob/7c96bba11fcc9f0926e276c397cb2293961ed35d/py/tt/placer.py) pinned by the shuttle. The earlier [carrier fixture](../README.md) uses the same two addresses and the same geometry. Its power flags are specific to the digital test. They do not affect the anchor predicate. We check both directions of each drawing axis. This tests sensitivity to reading order. The four cases stress the axis convention on the same diagram. Their fixed counts and minima agree. The conditional counts vary and have no booking significance.

From the repository root the first three commands use checked-in data. The fourth independently restores the upstream carrier files if needed and requires PyYAML. The fifth checks the template directory against its Git tree.

~~~sh
python3 -B -m characterization.shuttle27.space.model
python3 -B -m characterization.shuttle27.space.slots
python3 -B -m unittest -v characterization.shuttle27.space.test_space
python3 -B -m characterization.shuttle27.space.native --fetch
python3 -B -m bench.lineage.outline.templates --fetch
~~~

The upstream check compared 27,648 anchor predicates across full, empty and masked grids and verified 24 placement examples, including previous occupancy when adding a second block. The masks come from our visual transcript. The check does not authenticate the historical page independently or guarantee a future allocation. To update the screen, capture the new displayed marks, status counts, UTC and prices together. Check the grid, templates and system addresses again before relying on new results. Keep dated data separate.
