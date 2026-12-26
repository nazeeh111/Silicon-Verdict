# A density request can leave the placement unchanged

OpenROAD raised **both 76% and 78% to 80%** when global placement started. The two orders ran separately. For each order the new DEF, powered and unpowered gate graphs and the three decoded timing reports reproduced the originals. Count these as repeats. The [subsequent experiment](../density82/plan.md) fixed a setting above that floor before requesting new builds.

[Registered question](plan.md) · [Search sequence](search.md) · [Project lock](registered.json) · [Placer observations](records/placement.json) · [Signed differences and bypass checks](records/contexts.csv) · [Summary](records/comparison.json)

## What the tools actually did

Each project changed one field. GPL-0302 warned about insufficient room. GPL-0023 reported 0.8000 for the initial target, and GPL-1004 reported the same feasible minimum in all four runs. For Skip 8 first, congestion-driven inflation then issued twelve GPL-0063 updates and retained a minimum-congestion target of 0.8601. These are placement settings, distinct from the Metal2 coverage requirement.

| Order | Original | 78% repeat | Registered sites moved | Calibration sites moved | Normalized GDS SHA-256 |
| --- | --- | --- | ---: | ---: | --- |
| Direct first | [76%](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50653773418/job/156301002415) | [78%](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51932029378/job/160562997826) | 0/142 | 0/143 | `2278b0c526a5a870645cd72086ae175fc30b7f1e17776f31aafc266e2e888cb3` |
| Skip 8 first | [76%](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50653782478/job/156301027813) | [78%](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51932115184/job/160563264299) | 0/142 | 0/143 | `7b21c92f1c1d0d5795a45e50c4ed97608132e5cbf6bfc9e65065b1ebfe8a8809` |

The [raw replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51948341838) compared the actual streams. Skipping only the date fields of 43 and 42 GDS records, respectively, reproduced every remaining byte in original order. SPEF and the three SDFs in each pair matched after replacing one date line per file. The unmodified deliveries keep their own digests and are never replaced by normalized files. The component origins, orientations and netlist bindings are in the [delivery records](records/).

Both new layouts passed the 142-register equivalence proof with nine fault controls, the official precheck and the 544-trial gate test with 15,776 byte checks and 18 guards. ABC reported a combinational-network diagnostic under its area script, also present on both original runs. The proofs and gate scoreboards check the resulting netlists separately. The [timing archive](https://github.com/nazeeh111/Silicon-Verdict/tree/594431c28f327fce9cba45e9ad88399a99dbff73/audit/carryline-reports) covers fast, typical and slow libraries. All six Direct minus Skip 8 maxima exceed 50 ps, exactly as in the original, with zero change. All 180 steps between consecutive tap periods were positive. The 24 sign-specific arithmetic peaks and 24 bypass peaks are inside the reference span by more than 50 ps. None is a hardware observation.

## Fixed-wire detached proposals

The [first Direct job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51946901962) and [first exchanged job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51946910500) stopped at the missing Liberty cache before reading geometry. The [setup repair](https://github.com/nazeeh111/Silicon-Verdict/commit/0413a49952334fa73518e7330d13671cfd00e821) fetched the pinned files. The two process jobs below use the original 78% builds without another hardening attempt.

| Order and reports | Drawn M2 (µm²) | Total with fill (µm²) | Margin to 35% (µm²) | Islands | Bare / filled markers |
| --- | ---: | ---: | ---: | ---: | --- |
| [Direct first](https://github.com/nazeeh111/Silicon-Verdict/tree/ab768422424f98c9c3609ef995ff251756fc6407/audit/carrier27/tile-edge/reports) | 4,672.682775 | 11,465.498975 | +504.073535 | 1,197 | 4 / 0 |
| [Skip 8 first](https://github.com/nazeeh111/Silicon-Verdict/tree/7375d343b47621bf400ff2effd320d4667fb2e9e/audit/carrier27/tile-edge/reports) | 5,212.009100 | 10,949.877225 | −11.548215 | 1,107 | 4 / 1 |

The first assignment met the working target after the base scan. The exchanged assignment still failed M2.j after the four line cycles and eight patch passes. The [previous, different search](../../../manufacturing/panels/full_setback/third-series.md) on the same routed geometry missed by 10.284240 µm². The registered search must retain its own outcome. Both strict scans were below threshold in each order.

Independent device comparisons matched the references and rejected the planted input and device-width changes on the bare and filled layouts. The powered schematics have 7,514 devices of each MOS polarity in the first order, 7,500 of each and two antenna diodes in the second. The following are sums of Magic capacitor entries in fF. They cannot be read as switching energy or timing effects.

| Assignment | Bare | Fill purpose | Drawing-purpose control |
| --- | ---: | ---: | ---: |
| Direct first | 17,386.03232 | 17,310.62447 | 21,657.89402 |
| Skip 8 first | 18,778.36737 | 18,707.41542 | 22,900.35454 |

The second control puts only the new rectangles on the drawing purpose. Every diagnostic is detached. The carrier boundary, interpretation of allowed fill, integrated density, performance of any altered geometry, and actual access to pulse and capture equipment remain open. **HOLD for fabrication.**

## Reproduction

Run from the root with Python 3.12 or later. The first four checks are offline. To independently retrieve job-log values before GitHub expires them, add `--live` to the first command with the GitHub CLI installed. The second block uses temporary Git stores. The solver replay requires a C++17 compiler and the KLayout 0.30.14 Python package.

~~~sh
python3 -Bu -m asic.carrytile.density78.placement
python3 -Bu -m asic.carrytile.density78.audit
python3 -Bu -m asic.carrytile.density78.process_check
python3 -Bu -m unittest discover -s asic/carrytile/density78 -t . -v
~~~

~~~sh
python3 -Bu -m scripts.temporary_replay placement-repeat
python3 -Bu -m scripts.temporary_replay fill-repeat
~~~

To restore the untouched review bundles and the source trees, use a fresh destination.

~~~sh
python3 -Bu -m asic.carrytile.density78.delivery --fetch --extract build/review78
~~~

This explicit extraction downloads the delivery records into the current Git database. It cannot submit a design.
