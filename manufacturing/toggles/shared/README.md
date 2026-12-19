# When do matched extraction errors cancel?

Two equal-area translations of the same fill gave different answers under two explicit uncertainty models. When errors can move each layout separately, **no input** retained a guaranteed order at 1,000 ppm. When matching projected edges share their error, **65,471 of 65,536** Mixed and **65,445 of 65,536** Swapped inputs retained their orders. In the shared model a reversal at one percent is possible in both assignments. Both predictions in the [advance plan](https://github.com/nazeeh111/Silicon-Verdict/blob/7f9c132751e972d8dc242534197c00a62b1f95ff/manufacturing/toggles/shared/plan.md) held.

The same perturbation acts on both weights with a matching endpoint pair. This includes a vertex's aggregate shunt to the clamped set. Missing weights stay zero. Each edge may have a different error. These are deliberately different stress sets on fixed [extracted models](../shift/), with no estimate of actual error correlations. The results give neither process yields nor energy measurements.

## All input decisions

Each row concerns 65,536 fixed launches per assignment. **Stable** proves that no allowed perturbation changes the strict order. **Reversible** establishes at least one change to the opposite strict order inside the box. **Open** includes any inconclusive bound. A different witness may be used at each input. The separate column counts guaranteed orders with layout-specific errors. Each radius is a fractional bound on every nonzero weight.

| Radius (ppm) | Mixed stable | Reversible | Open | Separate | Swapped stable | Reversible | Open | Separate |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.001 | 65,536 | 0 | 0 | 65,536 | 65,536 | 0 | 0 | 65,536 |
| 0.01 | 65,536 | 0 | 0 | 65,533 | 65,536 | 0 | 0 | 65,531 |
| 0.1 | 65,536 | 0 | 0 | 65,497 | 65,536 | 0 | 0 | 65,486 |
| 1 | 65,536 | 0 | 0 | 65,151 | 65,536 | 0 | 0 | 65,063 |
| 10 | 65,536 | 0 | 0 | 61,495 | 65,535 | 1 | 0 | 60,578 |
| 100 | 65,533 | 3 | 0 | 19,690 | 65,527 | 9 | 0 | 3,919 |
| 1,000 | 65,471 | 65 | 0 | 0 | 65,445 | 91 | 0 | 0 |
| 10,000 | 64,851 | 667 | 18 | 0 | 64,620 | 891 | 25 | 0 |

Choose a single layout for an equally weighted workload and hold all errors constant across transactions. **West** retains the lower total score through the full shared one-percent box on each assignment. The corresponding independent limiting radii are about 76.41 and 51.68 ppm. Summing gradients by edge before taking absolute values is essential. Simply adding input-specific worst cases would allow a new layout perturbation at each transaction.

## Check two reversals

The nominal loser minus winner margin at Mixed word 1 goes from +0.0032014768 to −0.0145489648 fF under the specified one-percent sign pattern. Swapped word 29 goes from +0.0199407544 to −0.0012400861 fF. The dense rational reader solves every original floating node at the perturbed weights. It also checks the smallest independent radius and the first stable launch. These scores use signed voltage changes in a simultaneous-step model. There is no conversion to joules or seconds.

| Assignment | Endpoints | Provenance | Results | All statuses | Direct witnesses |
|---|---|---|---|---|---|
| Mixed | [bounds](mixed-bounds.bin.gz) | [inputs](mixed-response.json) | [counts](mixed-report.json) | [binary](mixed-status.bin.gz) | [controls](mixed-direct.json) |
| Swapped | [bounds](swapped-bounds.bin.gz) | [inputs](swapped-response.json) | [counts](swapped-report.json) | [binary](swapped-status.bin.gz) | [controls](swapped-direct.json) |

Decompress with gzip. For each word in order, the bounds file begins with eight signed little-endian 64-bit integers in units of $10^{-13}$ fF. They enclose west minus east, the absolute gradient sum $D$ and the two remaining floating terms $T_W,T_E$, in that order, lower endpoint first. The tail gives one signed pair of 128-bit totals per retained edge, ordered by the endpoint tuples from [edges.py](edges.py). The status file gives eight bytes per word in ascending radius order. Zero means open, one stable and two reversible. Hashes cover the uncompressed bytes.

The generator checks the sum of the edge difference polynomials against the independent nominal comparison coefficient by coefficient. It discards 842 of 971 Mixed components and 812 of 922 Swapped components that respond identically to every allowed perturbation. The remaining responses have 3,798 and 3,782 edge keys. Rational coefficients are rounded outwards. The native evaluator validates order and absolute sums before accumulation. The reader cross-checks every margin against the previous construction and independently scales the inequalities by integer reciprocals. A change to any recorded decision, count or input digest fails replay.

## Reproduce

Run the following offline with Python 3.12 or later at the repository root. The tests also use a little-endian C++17 compiler with signed 128-bit integers. The two readers test each input at eight scales, plus the two whole workloads. The isolated witness checks below use saved traces.

~~~sh
python3 -Bu manufacturing/toggles/shared/check.py
python3 -Bu -m manufacturing.toggles.shared.decision
python3 -B -m unittest -v manufacturing.toggles.shared.test_shared
for mode in mixed swapped; do
  python3 -Bu -m manufacturing.toggles.shared.resolve "$mode"
done
~~~

For a fresh build, obtain the [four source graphs and simulation inputs](../shift/inputs.md) and the pinned Icarus installation as in the [manual workflow](../../../.github/workflows/toggle-training.yml). Run at the project root. The simulation step rechecks every monitored launch bit with a separate bench for the direct witnesses. The native build compares the complete byte streams.

~~~sh
python3 -Bu -m manufacturing.toggles.shift.gateproof --fetch
python3 -Bu -m manufacturing.toggles.shared.compute --out build/toggles/fresh-shared
for mode in mixed swapped; do
  python3 -Bu -m manufacturing.toggles.shared.resolve "$mode" --simulate
done
~~~
