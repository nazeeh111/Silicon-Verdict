# How far from the edge can we keep the filler?

The primary one-tile layout now clears the **Metal2 area calculation at a 325 nm internal margin** under the 1 µm rule interpretation. That leaves 0.167760 µm² to spare, less than one minimum island. At 330 nm our candidate falls short by 2.498190 µm². This failure leaves a better geometry possible. The exchanged layout clears the area test at 420 nm. **Both original layouts remain on hold.** No submitted GDS has changed.

[Scope and method](plan.md) · [Placements and receipts](records/study.json) · [Tiny oracle](tiny.py) · [Independent checker](audit.py) · [Original simulated timing](../../../asic/fourway/)

## What changed?

Each update removes one to four islands and solves a small placement problem on their local mesh. A cut can leave different subregions on its two sides. For two rectangles, the solver also checks diagonal gaps. A 300 nm horizontal gap and a 300 nm vertical gap together give just over 424 nm of Euclidean distance. Such a pair need not have a 420 nm gap in either direction alone. The search is adaptive and local. Independent enumeration checked 6,779 legal rectangles in 285 reduced examples.

All figures concern the 202.080 × 154.980 µm footprint. The target for 35% is exactly 10,961.425440 µm². Fixed routing contributed 5,026.017600 µm² on the primary and 5,074.340475 µm² on exchange.

| Copy | Internal margin (nm) | M2 sum (µm²) | Density | Surplus (µm²) |
|---|---:|---:|---:|---:|
| Earlier primary | 420 | 10,865.027925 | 34.6922% | −96.397515 |
| New primary | 420 | 10,883.376625 | 34.7508% | −78.048815 |
| Earlier exchange | 420 | 10,995.368750 | 35.1084% | +33.943310 |
| New exchange | 420 | 11,065.276850 | 35.3316% | +103.851410 |
| New primary | 320 | 10,964.259400 | 35.0090% | +2.833960 |
| New primary | 325 | 10,961.593200 | 35.0005% | +0.167760 |
| New primary | 330 | 10,958.927250 | 34.9920% | −2.498190 |

### How an exact cutoff can fail to transfer

For each of 43 margins, clip the earlier 210 nm pool at the boundary. Extend the new 420 nm pool toward it, retaining the side cap. Select from their union. The [320 nm](records/certificate-320.csv) and [325 nm](records/certificate-325.csv) certificates charge individual conflict edges in square nanometres. A charge cannot exceed the remaining area at either endpoint. Every feasible selection must omit at least one endpoint, so all charges together lower-bound the area it must discard. The retained solutions attain this bound.

At 320 nm the best choice from these two pools clears by 1.743185 µm². At 325 nm it misses by 0.905190 µm². Increasing the margin can only shrink or remove candidates. The moving outer edge cannot create a new positive separating gap because every candidate extends at least 1 µm inward, past the entire 420 nm band. Thus no new compatible pairs appear. The 320 nm optimum is exact **in these pools**. Repositioning eight groups at 325 nm supplied a feasible counterexample to extending that conclusion to all placements. The [earlier 285 nm result](../perimeter/) retains its own pool definition.

## What if the two footprints count together?

With both internal margins at 420 nm, the two rectangles together reach 35.0412%, a 25.802595 µm² surplus. Removing any one island costs at most 25 µm². A worst removal leaves 0.802595 µm². Two existing 25 µm² islands supply a failing pair. This is an arithmetic stress test for deleting filler during integration.

Holding all metal fixed, counting an additional **73.721700 µm²** of empty space exactly exhausts the combined surplus. At whole nanometres that permits a full-length empty strip of 475 nm side by side or 364 nm stacked. On the 5 nm grid the limits are 475 and 360 nm. These figures describe just the two rectangles and that strip. The global chip window, actual positions, routes, fill permissions and 800 µm local density windows must be checked independently. For the 325 nm diagnostic, a facing conductor would need another 95 nm of clearance at a straight edge. No particular neighbor or gap is promised.

## Standalone checks on the three copies

The two assignments reach zero standalone markers at **different** boundary margins. The 420 nm primary still fails. Every comparison below uses KLayout 0.30.14 and the same main, antenna, density and maximal checks. Each original schematic matched the corresponding layout. The same procedure detected the wrong flip-flop and wrong transistor width in all three copies. The table preserves the failed density check. A successful job means this evidence was recorded.

| Copy and run | M2 coverage | Full-deck markers | Bare / filler / drawing capacitor entries | Filler sum minus bare (fF) | Public tree |
|---|---:|---|---:|---:|---|
| [Primary 420 nm](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50053723299) | 34.750789% | 1 M2.j | 213,302 / 210,571 / 317,773 | −67.10775 | [four](https://github.com/nazeeh111/Silicon-Verdict/tree/b6241d2123239b13cbb6d21966d06d81450fbd6d/audit/carrier27/corners/reports) |
| [Exchanged 420 nm](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50053737557) | 35.331599% | 0 | 217,595 / 214,832 / 318,441 | −63.63190 | [exchange4](https://github.com/nazeeh111/Silicon-Verdict/tree/98244020f52338a42d13620ae14974dbe78730cf/audit/carrier27/corners/reports) |
| [Primary 325 nm](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50053752873) | 35.000536% | 0 | 213,302 / 210,662 / 317,950 | −68.57528 | [rim](https://github.com/nazeeh111/Silicon-Verdict/tree/e53edde95048d7c347c40119be2bfe27e0a561ce/audit/carrier27/corners/reports) |

[Source revision](https://github.com/nazeeh111/Silicon-Verdict/commit/933af7828a1eba59a833b7674207a00e5e905c89) · [Archive run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50059142402) · [Local receipts](validation/) · [Verification code](verify_physical.py)

All nine Magic outputs carry the same six diagnostic lines, including the file descriptor warning, Calma import, decap-cell warnings and CIF rescaling. The two primary runs used the same bare layout. Their intermediate extraction rows differed, with 581,780 and 581,788 capacitor entries. The corresponding final SPICE files are byte-identical. The validator tests both findings. See the [independent extraction study](../../extraction/) for a related distinction.

Counts include zero-valued entries. Sums are over the values as printed across the entire network. They do not identify a load on a particular timing path. The drawing-purpose copy changes the meaning of the filler and serves only as a control. A smaller sum provides no speed or energy guarantee. Evaluating a proposed carrier would require the actual assembly, the accepted edge policy, an approved fill interpretation and timing on the assembled network.

## Verify and regenerate

Use Python 3.12 or newer with a C++17 compiler for the full search. The first two commands check saved results and negative controls. The third emits three additional GDS streams into a fresh directory. The fourth recompiles the solver, checks the tiny oracle and compares every result with the archive.

~~~sh
python3 -B -m unittest -v manufacturing.panels.corners.test_geometry
python3 -B -m manufacturing.panels.corners.audit
python3 -B -m manufacturing.panels.corners.audit --out build/conditional-copies
python3 -B -m manufacturing.panels.corners.solve
~~~

To replay the rule and extraction checks, run the first two commands with the local reports. The last command fetches three pinned public Git commits and recounts 2,234,428 capacitor entries in all nine SPICE exports. Use `--raw` instead of `--fetch` if those commits are present locally. The independent `corners` option of [waveform-replay.yml](../../../.github/workflows/waveform-replay.yml) also rebuilds the placements.

~~~sh
python3 -B -m unittest -v manufacturing.panels.corners.test_physical
python3 -B -m manufacturing.panels.corners.verify_physical
python3 -B -m manufacturing.panels.corners.verify_physical --fetch
~~~

The manual `process-corners` stage of [reproduce.yml](../../../.github/workflows/reproduce.yml) accepts panel `four` for the primary at 420 nm, `exchange4` for exchange at 420 nm or `edge-four` for the 325 nm primary. It independently reads the GDS with KLayout, compares the device network and two faults, runs the full standalone rule deck and extracts bare, filler and drawing-purpose copies. These checks never upload a design to a shuttle.

**Hold for review.** The manual and defaults disagree on the minimum side and spacing. See the [rule sources and limitations](plan.md#geometry-and-limitations). The previously linked filler deck lives under the **beol** subdirectory. Any smaller boundary, local density assumption and final integration need their own checks. No extracted timing or physical measurement transfers from the original to a new fill.
