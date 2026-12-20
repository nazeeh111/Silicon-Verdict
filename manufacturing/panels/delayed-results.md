# How much metal can fit without changing the circuit?

The [delayed-data study](delayed.md) covers eleven routed blocks. The original layouts passed hierarchical device comparison and rejected two intentional errors apiece. Every original still has a block-level density violation on M2, M3, M4 and TM1. The primary question was whether **both 1×2 carry blocks** could clear all four checks on detached copies. They did, using the exploratory 1 µm minimum. Their stricter 2 µm upper bounds are below 35%, ruling out that option under the documented spacing and shape assumptions.

## First geometry attempt on each layout

Read the numerical density columns as percentages of the complete block area. The two fixed scans start from the original stream. The strict result below is the better unthinned scan. The strict upper bound comes from a separate relaxation. A value above 35% does not prove a feasible placement. A final placement may be thinned once it reaches the fixed 37% target. Select a layout for the original rule report, a transistor count for its device results, or a marker count for the first detached experiment.

| Layout | MOS count | Original M2 | Strict scan | Strict bound | Policy used | Copy M2 | Copy markers |
|---|---:|---:|---:|---:|---|---:|---:|
| [carryspan](../../asic/carryline/devices/carryspan/drc.json) | [25556](../../asic/carryline/devices/carryspan/deep.json) | 15.751 | 28.158 | 31.577 | manual | 35.499 | [0](carryspan/density.json) |
| [carryflipspan](../../asic/carryline/devices/carryflipspan/drc.json) | [25580](../../asic/carryline/devices/carryflipspan/deep.json) | 15.628 | 27.957 | 31.164 | manual | 35.233 | [0](carryflipspan/density.json) |
| [carryspace](../../asic/carryline/devices/carryspace/drc.json) | [46990](../../asic/carryline/devices/carryspace/deep.json) | 12.167 | 37.125 | 42.920 | strict | 37.001 | [0](carryspace/density.json) |
| [carryflipspace](../../asic/carryline/devices/carryflipspace/drc.json) | [47002](../../asic/carryline/devices/carryflipspace/deep.json) | 12.338 | 36.360 | 41.765 | strict | 36.360 | [0](carryflipspace/density.json) |
| [carrysquare](../../asic/carryline/devices/carrysquare/drc.json) | [46950](../../asic/carryline/devices/carrysquare/deep.json) | 11.715 | 38.548 | 44.540 | strict | 37.004 | [0](carrysquare/density.json) |
| [carryflipsquare](../../asic/carryline/devices/carryflipsquare/drc.json) | [46998](../../asic/carryline/devices/carryflipsquare/deep.json) | 12.304 | 37.393 | 42.930 | strict | 37.002 | [0](carryflipsquare/density.json) |
| [carryseven](../../asic/carryline/devices/carryseven/drc.json) | [47424](../../asic/carryline/devices/carryseven/deep.json) | 11.819 | 38.297 | 44.283 | strict | 37.002 | [0](carryseven/density.json) |
| [carryflipseven](../../asic/carryline/devices/carryflipseven/drc.json) | [47460](../../asic/carryline/devices/carryflipseven/deep.json) | 12.427 | 36.971 | 42.257 | strict | 36.971 | [0](carryflipseven/density.json) |
| [offsetwide](../../asic/carryline/devices/offsetwide/drc.json) | [21028](../../asic/carryline/devices/offsetwide/deep.json) | 10.332 | 43.683 | 50.802 | strict | 37.006 | [0](offsetwide/density.json) |
| [offsetswapwide](../../asic/carryline/devices/offsetswapwide/drc.json) | [21182](../../asic/carryline/devices/offsetswapwide/deep.json) | 10.489 | 43.854 | 50.802 | strict | 37.014 | [0](offsetswapwide/density.json) |
| [offset](../../asic/carryline/devices/offset/drc.json) | [16242](../../asic/carryline/devices/offset/deep.json) | 16.040 | 26.437 | 29.721 | manual | 32.900 | [1](offset/density.json) |

The MOS counts include multiplicity and omit diodes. See the [raw inventories](../../asic/carryline/devices/index.json) and the [independent stream sweep](delayed.json). The full device checks use a transistor width change and a changed register input as negative controls. This is stricter than a cell-level comparison with black boxes.

The **strict** policy uses 2–5 µm rectangles, 425 nm clearance to drawn geometry and 600 nm between fills. The **manual** policy uses 1–5 µm rectangles and 425 nm spacing. Both use a 25 nm grid. See the [interpretation limits](../density/conservative.md) before choosing a design. A density repair does not resolve a fanout exclusion or validate the original timing model on a modified layout.

## The one-tile exception

The original `offset` filter is the only first copy with a marker. Its initial M2 coverage is 32.900117%. [Combining and refining the scans](refined/offset/density.json) reaches 34.506400%. A later search with the full 420 nm boundary reserve reached 34.657821%. The [edge experiment](neighbors/offset/density.json) reaches 35.006926% with a 210 nm boundary reserve and still requires at least 420 nm between actual shapes. A zero-marker block under that condition needs explicit neighbor and carrier checks. The modest margin is only 0.006926 percentage points.

The [wire-level study](../loading/carry/README.md) reports the three extraction controls on the first four layouts in the table. The [eight-lane isolated experiment](../../asic/carryjoint/plan.md) uses new GDS files with its own identities, retry rule and electrical exclusions.

## Verify

```sh
python3 -B -m asic.carryline.device_checks
python3 -B -m asic.carryline.device_checks --fetch
python3 -B -c 'from manufacturing.panels import bounds, diagnostic
bounds.check_lines(fetch=True)
for mode in bounds.PREVIOUS:
    diagnostic.verify(mode)'
```

The first command reads the compact Git records. The second authenticates the original device reports. The last refetches the unmodified streams, recomputes their area and geometry, and reconstructs each first detached copy. None changes a submission ZIP. All eleven originals remain on hold.
