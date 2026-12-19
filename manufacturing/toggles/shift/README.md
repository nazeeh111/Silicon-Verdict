# A 5 nm change in floating fill

Move the same Metal2 rectangles one grid step west or east, with all routes and devices fixed. The area is unchanged. This is a fresh geometric perturbation of two known layouts under a [frozen protocol](plan.md). The [four isolated decks, raw SPICE and correctness checks](inputs.md) support comparison under a 1 µm policy. No integration approval, physical measurement, activity-dependent delay, absolute energy or manufacturing recommendation follows.

## Which input changes the choice?

The input is a pair of bytes with $w=A+256B$. The mask 53,257 is fixed. All 65,536 launches per assignment change at least one data signal. A lower full quadratic score wins at that input. In practice the fill would be fixed for a whole workload. West minimizes both the average under uniform weighting and the maximum per-word excess in each assignment. It does not win at every input.

| Test over all words | Mixed | Swapped |
|---|---:|---:|
| West wins | 63,774 | 63,482 |
| East wins | 1,762 | 2,054 |
| Tied full scores | 0 | 0 |
| Wrong with incident loads | 1,325 | 1,862 |
| Wrong with only the reduced diagonal | 1,319 | 1,864 |
| Wrong with floating potentials clamped | 25 | 26 |
| Wrong with the lower bound | 5 | 2 |
| Wrong with the upper bound | 2 | 1 |
| Wrong with the midpoint | 2 | 0 |
| Wrong with the earlier 7/16 fit | 2 | 1 |

The two midpoint errors in Mixed are words 4,113 and 17,946. The 7/16 blend makes the same two errors plus word 19,029 in Swapped. A midpoint that matched every decision on the first held-out words is therefore an imperfect extrapolation. The forecasts of a diagonal reversal and at most one midpoint error in a thousand both held on each new assignment.

| Proof stage | Mixed | Swapped |
|---|---:|---:|
| Separate star bounds | 58,912 | 57,465 |
| Cancel identical components | 64,246 | 63,754 |
| Independent residuals after four steps | 65,531 | 65,520 |
| Paired residuals at initialization | 65,516 | 65,520 |
| After one update | 65,533 | 65,532 |
| After two updates | 65,533 | 65,535 |
| After four updates | 65,536 | 65,536 |
| Exact difference on changed components | 65,536 | 65,536 |

Both four-step counts exceed the registered 95% threshold. No false sign was observed. Three updates were outside the plan. Of 265 and 294 coupled components respectively, 219 and 238 cancel exactly. These 131,072 input comparisons concern just two overlapping circuit assignments.

## Sensitivity

Under independent multiplicative perturbations of every printed capacitor, 61,495 and 60,578 words retain strict winners at 10 ppm. Only 19,690 and 3,919 do at 100 ppm. None do at 1,000 ppm. Uniform aggregate choices have limiting radii of approximately 76.41 and 51.68 ppm. The [shared-error follow-up](../shared/plan.md) changes the set of possible errors. No distribution has been estimated from chips.

The independent gate bench resets and addresses each register separately. It checks all 16 readback slots at each of 13 Mixed and 11 Swapped witnesses and compares all monitored pins before and after. A separate dense rational solve sums every capacitor at the minimizing potentials. The smallest radii are unique, at Mixed 17,946 (about 2.26 ppb) and Swapped 3,286 (about 1.25 ppb). These are margins inside a printed model.

| Input | Summary and costs | Score intervals | Paired coefficients evaluated at each word | Independent reads |
|---|---|---|---|---|
| Mixed | [JSON](mixed/result.json) | [CSV](mixed/words.csv.gz) | [Binary](mixed/paired.bin.gz) | [Witnesses](mixed/witness.json) |
| Swapped | [JSON](swapped/result.json) | [CSV](swapped/words.csv.gz) | [Binary](swapped/paired.bin.gz) | [Witnesses](swapped/witness.json) |

Rows are ordered by word. Binary records contain eleven pairs of signed little-endian 64-bit integers in the order given by the paired columns of each summary. CSV and binary units are $1/(5\times10^{13})$ fF. The CSV certificates field uses W and E for strict winners and 0 for abstention. Reported total and maximum costs use the original integer scale. Divide total excess by 65,536 as well for a mean. All arrays contain model outputs.

## Check

Run from the repository root with Python 3.12 or later. The independent reader uses integer arithmetic on the saved endpoints. The witness check below uses the saved traces.

~~~sh
python3 -Bu -m manufacturing.toggles.shift.recount
python3 -B -m unittest manufacturing.toggles.shift.test_recount
for mode in mixed swapped; do
  python3 -Bu -m manufacturing.toggles.shift.witness "$mode"
done
~~~

The manual [complete replay](../../../.github/workflows/toggle-training.yml) also obtains the pinned libraries, rebuilds the projected graphs, regenerates every interval with a C++17 compiler, compares exact outputs and re-runs the independent Icarus bench. To repeat locally, first use [the input instructions](inputs.md), then run each study with a clean output directory.

~~~sh
for mode in mixed swapped; do
  python3 -Bu -m manufacturing.toggles.shift.study "$mode" --out build/toggles/new-shift
  python3 -Bu -m manufacturing.toggles.shift.recount --mode "$mode" --folder build/toggles/new-shift
  python3 -Bu -m manufacturing.toggles.shift.witness "$mode" --simulate
done
~~~
