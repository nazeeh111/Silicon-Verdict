# December 27 shuttle drawing

The [public TTIHP27a map](https://app.tinytapeout.com/shuttles/ttihp27a) showed **170 open tiles out of 560**. The eight tiles that disappeared since [December 26](../../snapshot.json) were all on one row of the right half. Their selectors are 354, 356, 358, 360, 362, 364, 366 and 368. None could be paired with a free mirror on the opposite half.

**The three branch assignments still cover any fourteen further withdrawals** with movable local slots. Fifteen can prevent every placement. The [updated planner](https://nazeeh111.github.io/Silicon-Verdict/fallback/) accepts only the 170 open sites for new withdrawals. To replay an older export, the reader checks its map digest against the older coordinates. Neither drawing grants a reservation. The engineering decision remains **HOLD**.

[Recorded inputs](snapshot.json) · [Free rectangles](free.csv) · [Result and blocking set](result.json) · [Coordinate check](transfer.py) · [Original proof](../)

## What changed

| Module shape | Dec 26 footprints | Dec 27 footprints | Distinct mirrored footprint pairs on Dec 27 | Mirrored anchor choices on Dec 27 |
|---|---:|---:|---:|---:|
| 1 × 1 | 178 | 170 | 80 | 80 |
| 1 × 2 | 69 | 69 | 30 | 60 |
| 2 × 1 | 160 | 152 | 72 | 72 |
| 2 × 2 | 62 | 62 | 27 | 54 |

A selector can choose a different anchor for the same physical area. Footprint counts deduplicate such choices. The eight-block experiment requires three pairs of single tiles and one pair of squares. All allowed square and single-tile mirrors, their occupied cells and their selector addresses agree between the drawings. Ten currently open sites do not belong to any of those mirrors.

## Why the earlier proof applies

Let a withdrawal list forbid every panel whose occupied cells intersect that list. The complete set of possible mirrored positions and occupied cells is identical on both drawings. Every panel using those positions therefore survives on the newer drawing exactly when it would survive the same list on the older one. All 158,400 panels from the three assignments and all 4,276,800 panels from unrestricted branch selection transfer. We rechecked all nine archived examples, including the 15-tile blocking set. All losses in that set are still available. The upper bound also transfers to smaller menus, since removing a now-unavailable, unpaired site from any old blocking list has no effect.

One implementation translates the new drawing into the original grid and compares complete dictionaries of reflected footprints. The other derives physical addresses from the earlier independent decoder, rejects any new coordinate outside that drawing, and compares the occupied site sets for each reflected anchor. A test deletes an interior tile from a viable square to make sure a relevant change is rejected. Another checks that an old withdrawal of 354 is rejected if relabeled as a new-map result.

## Source and price

The allocation table was checked at 05:54 UTC on December 27, 2026. The free rectangles were read from the same drawing at 06:02 UTC. It showed 390 allocated sites, 80 subsidized boards available and 10 open analog positions. The upstream [carrier](https://github.com/TinyTapeout/tinytapeout-ihp-27a/commit/3c66f7c4593b62ca7990b1f4016b801352a6e5d4) remained at the recorded December 26 revision. The [IHP digital calculator](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=14&pcbs=3) displayed €1,120 for 14 tiles, €900 for three full-price kits and €45 for economy shipping, totaling **€2,065**. This is a single combined-area pricing scenario. Project grouping, assignment, invoicing, taxes, equipment, staff time and any additional costs need confirmation. No purchase or submission is authorized.

Run the following commands at repository root with Python 3.12 or later and Node.js.

~~~sh
p=characterization.shuttle27.expanded.branches.routes
python3 -Bu -m "$p.refresh.transfer"
python3 -B -m "$p.explorer"
python3 -B -m unittest -v "$p.test_explorer"
node test/fallback.cjs
python3 -B -m "$p.test_explorer" --cross
~~~

The drawing can change again. If a mirrored option changes, recompute the placement guarantee before applying it. A geometry check says nothing about the timing of any untested implementation. The [nine digital trials](../#digital-trials) remain limited to their exact prior inputs and addresses.
