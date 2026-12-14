# Can the limiting paths actually switch?

Only **one of four revised banks**, addition, clears the static control requirement and has a stable-side witness for every limiting path. It has **zero of nine** same-input successes on the two copies at the three corners. A single bank-level static pass is a poor basis for designing a physical test here.

We applied the [registered test](../exercise.md) to the four complete layouts in [the controller study](../monitor/). For twelve candidates at each of three corners, both solvers tested transitions on the same signed worst pin chain over all ordered 16-bit input pairs. Each copy can have a distinct witness until the final joint test. No limiting endpoint tie required expansion. Single-bit enumeration and uncut gate tests check the positive stable cases. The zero-delay gates also have to reject a deliberately inverted direction.

| Layout and counter | Direction /36 | Settled /36 | Stable /36 | Both copies separately /18 | Same transition /18 | Stable on workload /36 |
|---|---:|---:|---:|---:|---:|---:|
| Add, FIR35 binary | 24 | 23 | 18 | 9 | 2 | 15 |
| Add, FIR35 Johnson | 24 | 21 | 18 | 9 | 0 | 17 |
| Sub, FIR57 binary | 21 | 18 | 12 | 6 | 0 | 0 |
| Sub, FIR57 Johnson | 20 | 20 | 15 | 6 | 3 | 0 |

Settled requires equal side values at both ends. Stable also excludes an intermediate unknown under the conservative gate propagation rule. In the revised chips, 18/18 Add, 15/18 Sub and 0/18 for each filter pass the latter test. Of three static recipe comparisons, only Add against textbook passes when distinct input pairs are allowed. The joint test counts two copies of one recipe at one corner. It says nothing about a common trial across *four* lanes. The [common-period experiment](../period/) searches for a shared input on other paths. Neither negative result proves a circuit physically unmeasurable.

## Replay

```sh
python3 -m bench.lineage.observe
python3 -m bench.lineage.observe --fetch
```

The first command checks the frozen [gate and solver records](https://github.com/nazeeh111/Silicon-Verdict/tree/dd608f68390207c7d07ea236d6c637e6e3a1e423) and device summaries offline. The second binds them to the original public layouts, timing reports and independent evidence trees. Use `--raw` if those objects are already in Git. These checks validate reports. For a fresh solver run use [the pinned toolchain](../../../.github/workflows/monitor-exercise.yml) and compare against [the run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49267056404).
