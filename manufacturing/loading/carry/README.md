# A lower total can hide a higher load on one wire

All four isolated-fill exports have a lower sum of listed capacitor values than their originals. Yet the reduced load **increases on 955 of 4,571 distinct result wires** under the specified floating-node model. It decreases on 2,990 and ties on 626. The [registered prediction](../carry-plan.md) required both signs on each layout. Each layout meets it.

The evidence consists of extracted circuits and numerical network solves. The layouts contain repeated instances of the same four adders. Many wires share routes, clocks and calibration paths. These counts describe the four files and do not estimate the frequency of effects in a manufacturing population. The [repeated isolated carry layouts](../../../asic/carryjoint/) are a separate study.

## 1. Check the extractor response

The [extraction protocol](../../panels/extraction.md) puts isolated polygons on datatype 22. A deliberately unsuitable drawing-purpose control puts those same polygons on datatype 0. Compare three exports of the same layout in the same units. Each capacitor appears once in the sum, with its sign. Added and removed counts compare multisets of decimal capacitor values, preserving multiplicity.

| Layout and raw comparison | Bare (fF) | Fill (fF) | Drawing (fF) | Fill values added | Fill values removed |
|---|---:|---:|---:|---:|---:|
| [1×2 primary](../../panels/carryspan/response.json) | 30520.71989 | 30350.88276 | 39455.29632 | 17613 | 21432 |
| [1×2 exchange](../../panels/carryflipspan/response.json) | 30288.93651 | 30108.39394 | 39280.22526 | 17848 | 21869 |
| [2×2 primary](../../panels/carryspace/response.json) | 58822.09976 | 58613.24739 | 74612.24907 | 17428 | 22079 |
| [2×2 exchange](../../panels/carryflipspace/response.json) | 59637.59909 | 59417.21075 | 75267.28824 | 17877 | 22932 |

The drawing control produces a much larger change. This establishes sensitivity to layer purpose under these extraction settings. A sum over listed elements has no direct interpretation as switched load. The effect of floating metal in the manufactured stack remains unknown.

## 2. Resolve each result wire

For each driven wire, raise that node by one incremental volt and hold other transistor-connected nodes at zero. Constrain internal floating nodes to zero incremental charge. The resulting source charge gives a lumped effective capacitance. Subtract the bare value from the isolated-fill value. The two other boundary conditions, cutting or grounding the floating nodes, are retained as sensitivity checks. See the [mathematical definition](../plan.md).

| Layout | Path records | Result wires | Up | Down | Tie | Initially unresolved | Largest absolute change (fF) | Wire |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| [1×2 primary](carryspan/summary.json) | 1728 | 833 | 136 | 663 | 34 | 25 | 0.792355 | `net39` |
| [1×2 exchange](carryflipspan/summary.json) | 1728 | 812 | 157 | 610 | 45 | 23 | 1.324943 | `net38` |
| [2×2 primary](carryspace/summary.json) | 3264 | 1479 | 296 | 868 | 315 | 228 | 1.492387 | `carry` |
| [2×2 exchange](carryflipspace/summary.json) | 3264 | 1447 | 366 | 849 | 232 | 186 | 1.530020 | `net42` |

**462 intervals overlapped zero.** The initial calculation uses integer enclosures. Exact rational elimination with the exported decimal values resolves these remaining signs and checks all the others. The largest absolute changes are rounded to six decimal places. An exact tie is a property of the model and the exported precision. Real process variation is outside this calculation.

## 3. Check the controls and overlap

| Layout | Tap up | Tap down | Tap tie | Clock up | Clock down | Clock tie | Wire records |
|---|---:|---:|---:|---:|---:|---:|---|
| 1×2 primary | 7 | 166 | 0 | 2 | 24 | 0 | [Exact](carryspan/exact.csv.gz) · [Bounds](carryspan/signals.csv.gz) |
| 1×2 exchange | 8 | 165 | 0 | 1 | 25 | 0 | [Exact](carryflipspan/exact.csv.gz) · [Bounds](carryflipspan/signals.csv.gz) |
| 2×2 primary | 14 | 142 | 2 | 4 | 36 | 0 | [Exact](carryspace/exact.csv.gz) · [Bounds](carryspace/signals.csv.gz) |
| 2×2 exchange | 20 | 129 | 9 | 10 | 32 | 0 | [Exact](carryflipspace/exact.csv.gz) · [Bounds](carryflipspace/signals.csv.gz) |

The inventory uses both carry launch signs, both controls and three timing corners. A wire counts once per layout and population. On each layout 113 wires belong to both the result and calibration populations. No clock wire appears in either data or tap membership. Do not add the columns as independent samples. Do not add a lumped value from this experiment to the original SPEF or convert it into a predicted speed or energy change.

## Reproduce from the repository root

```sh
python3 -B -m unittest manufacturing.loading.test_carry manufacturing.loading.test_passive
python3 -B -m manufacturing.loading.networks
python3 -B -m asic.carryspan.crosscheck
```

The default checks use the compact records. Each `receipt.json` binds the compressed wire tables to its original report hashes. Each `network-receipt.json` identifies the full transistor correspondence, path membership, node mapping and passive networks. To fetch those public objects and solve them again, run the same commands as the [Linux replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50631760417).

```sh
python3 -B -m manufacturing.loading.networks --fetch --solve
python3 -B -m asic.carryspan.crosscheck --fetch
```

For the earlier [standalone rule and comparison results](../../panels/delayed-results.md), inspect the unmodified and detached streams separately. No diagnostic stream is authorized for submission.
