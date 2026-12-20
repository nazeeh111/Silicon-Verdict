# The same wire can change in opposite directions under two metal fills

The sum of the capacitors exported by Magic fell in all twelve trials. Individual loads still increased on **474 of 2,801 data wires** in the manual copies and **582** in the strict copies. On **303 wires**, one fill increased the load and the other decreased it relative to the same unfilled design. Most of the changes were small. Requiring at least 0.01 fF on both sides leaves **17**.

[Plan recorded before the comparison](https://github.com/nazeeh111/Silicon-Verdict/commit/77b979cffc4bd7ff7ba6d9415348dc66ebd403de) · [Machine-readable results](tile-comparison.json) · [Passive model](README.md) · [Independent reader](../../asic/carrytile/read_loads.py) · [Timing experiment](../../asic/carrytile/)

## What is being compared

Each of the [six placements](../../asic/carrytile/) has three relevant geometries. The unmodified design sets the reference. One diagnostic copy adds metal rectangles following the manual interpretation and a second follows the stricter placement policy. The two copies have different Metal2 rectangles. All other fill layers are fixed within a placement. Each strict layout retained its Metal2 density failure. The [detached manual copies](../panels/tile-repair.md) cleared the standalone deck, with one depending on a [reduced perimeter](../panels/tile-neighbors.md). The strict group is a control for sensitivity to the geometry. Neither group is eligible for fabrication.

Each proposal also has a positive control that changes layer purpose. The aggregate listed capacitance increased in all twelve positive controls. The [archived envelopes](carry/) cover the three streams. All six pairs have byte-identical bare exported SPICE text and equal transistor mappings, path membership and bare passive projections. All six intermediate extraction files differ. The comparisons use matching schematic terminals. The unmodified routes, timing reports and registered performance rankings remain fixed.

For a selected wire, drive just that terminal by a unit voltage and fix all other transistor-connected conductors at zero. Let capacitor-only nodes settle at zero incremental charge. The resulting diagonal capacitance follows from eliminating those floating nodes. The [rational method](rational.py) uses the printed decimal values exactly. The [interval solver](passive.py) independently bounds the answer. Neither recovers precision lost on export. Neither computes propagation time, switching energy or a waveform.

## Count a wire once per layout

Let a change be the diagonal load with a particular fill minus the corresponding bare load. A reversal needs strictly opposite signs. A zero transition means exactly one change was zero. A wire in several endpoint paths contributes once to their union. The first two numeric columns give the change in the sum of exported capacitor entries in fF. That sum is a separate diagnostic from an individual diagonal.

| Layout | Manual Δ sum | Strict Δ sum | Data wires | Reversals | Resolved by intervals | Zero transitions |
|---|---:|---:|---:|---:|---:|---:|
| [Direct, Neural](carry/manual-carrytile/) | −69.56164 | −42.26516 | 452 | 54 | 52 | 46 |
| [Neural, Direct](carry/manual-carryfliptile/) | −70.95427 | −43.18663 | 459 | 46 | 45 | 43 |
| [Neural, Skip 8](carry/manual-carryrace/) | −74.39118 | −42.42458 | 474 | 58 | 55 | 46 |
| [Skip 8, Neural](carry/manual-carryfliprace/) | −73.10862 | −44.30071 | 466 | 49 | 49 | 54 |
| [Direct, Skip 8](carry/manual-carrybase/) | −70.78233 | −45.57238 | 475 | 44 | 39 | 38 |
| [Skip 8, Direct](carry/manual-carryflipbase/) | −67.55002 | −37.41808 | 475 | 52 | 52 | 30 |
| **All** | | | **2,801** | **303** | **292** | **257** |
| Excluding the reduced perimeter | | | 2,326 | 251 | 240 | 227 |

All six reversal predictions and all twelve predictions about simultaneous lower totals and higher local loads held for these exports. The interval method left 57 manual and 204 strict signs undecided. These overlap on 47 wires, leaving 214 pairs with at least one undecided sign. The exact calculation resolved all of them. No determinate interval sign disagreed. Reference wires had 77 reversals out of 1,038. Clock wires had 11 out of 164. Those counts represent distinct overlapping populations.

| Manual change | Strict lower | Strict equal | Strict higher |
|---|---:|---:|---:|
| Lower | 1,788 | 214 | **220** |
| Equal | 14 | 91 | 0 |
| Higher | **83** | 29 | 362 |

## Two inputs with different winners

With A zero and carry falling, the [direct port simulation](../../asic/carrytile/records/direct/results.json) identified the endpoints below. The other two operand families selected the same endpoints. The period is Direct minus Neural at the typical corner, in ps. A negative value favors Direct. A count such as 11/115 means that 11 of 115 wires reversed load direction.

| Placement | Q (hex) | Direct and Neural bits | Period gap | Shared | Direct only | Neural only | Union |
|---|---|---|---:|---:|---:|---:|---:|
| Original | 7FFFFFFF | 30, 31 | −818.985 | 11/115 | 4/34 | 3/36 | 18/185 |
| Exchanged | 7FFFFFFF | 29, 31 | −67.629 | 7/115 | 5/35 | 4/35 | 16/185 |
| Original | FFFFFFFF | 31, 30 | −571.063 | 11/115 | 4/35 | 3/36 | 18/186 |
| Exchanged | FFFFFFFF | 31, 30 | +247.511 | 7/115 | 5/36 | 4/35 | 16/186 |

All four unions contain reversals, as predicted. Interval bounds resolve all the reversals in these unions. The two operands reuse most wires. Counting them as independent trials would inflate the evidence. The sign census does not explain the change of timing winner.

## How large are these effects?

This **exploratory** calculation was added after inspecting the sign counts. For each reversal, take the smaller absolute change under the two proposals. Its median is 0.000516 fF and its maximum is 0.04045 fF. Retain a reversal only when both sides meet the stated magnitude. For the interval column, the whole interval on each side must meet the threshold and exclude zero.

| Minimum on each side (fF) | Exact | Intervals alone | Exact excluding the reduced perimeter |
|---:|---:|---:|---:|
| 0 | 303 | 292 | 251 |
| 0.00001 | 289 | 283 | 237 |
| 0.0001 | 225 | 224 | 185 |
| 0.001 | 117 | 117 | 92 |
| 0.01 | 17 | 17 | 13 |
| 0.1 | 0 | 0 | 0 |

At 0.001 fF the four common-input unions retain 8, 6, 8 and 6 reversals in table order. At 0.01 fF they retain none. These cutoffs are descriptive. They do not encode a measured noise floor, model accuracy or a minimum delay consequence.

## Reproduce the result

The first command uses Python's standard library and the compressed tables in this checkout. It checks all twelve record digests, recomputes the two signed changes without reading their labels and counts the thresholds with rational arithmetic. Add `--json` to see exact fractions and every input. The next commands rebuild the publication table and exercise changed correspondence, endpoint, threshold and enclosure controls. Give `--csv` a fresh path.

~~~sh
python3 -IB asic/carrytile/read_loads.py
python3 -B -m manufacturing.loading.tile_compare --csv wires.csv
python3 -B -m unittest -v manufacturing.loading.test_tile_compare manufacturing.loading.test_compare_fills
~~~

For an independent solve, an online checkout can retrieve twelve portable graphs by immutable Git commit. The second command also reconstructs the path membership from the signed timing inputs. These larger checks use the [pinned library inputs](../../characterization/library.py). For a new full extraction, see the [three-stream protocol](../panels/extraction.md).

~~~sh
python3 -B characterization/library.py --fetch
python3 -B -m manufacturing.loading.networks --tiles --fetch --solve
python3 -B -m manufacturing.loading.tile_compare --fetch
~~~

Each raw record is independently addressable through `carry/<policy>-<layout>/receipt.json`. The second build's graph has its own `network-receipt.json`. The [first set of load runs](https://github.com/nazeeh111/Silicon-Verdict/commit/bda42a34245f87ec85dc1d8830ca1e456d85c27e) and [reconstructed networks](https://github.com/nazeeh111/Silicon-Verdict/commit/54650a172047980df2881aa69a5e55f75982cea8) retain distinct provenance. No board or silicon observation enters this result.
