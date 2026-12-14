# Would the input change in time?

This study concerns one transition in the [two-tile DSP circuit](../../asic/recurrence/plan.md). It has **no measured devices**. With A = 205 and initial Q = 2, the recurrence Q ← 21A + 25Q modulo 256 produces 3 then 28. The test follows the effect of the first change of bit 0 on the next value of bit 1. The four lanes share inputs. Copies, model views, settings and repeated traces provide no independent samples of manufacturing variation.

[Protocol](protocol.md) · [Sensitivity](slew.md) · [Initialization](initialization.md) · [First adjustment](settling.md) · [Load adjustment](preflight.md) · [Capture rules](capture-plan.md) · [Results and run identities](records/wide.json)

## Propagation and capture answer different questions

The original route favors Binary on the worst held register path. The directed static calculation favors Skew at the selected bit. A transistor transient can check both the time the data input changes and the value the register actually stores. A setup violation alone tells us neither. We keep calculated setup requirements, D propagation and sampled Q in different columns.

The propagation model preserves 197 cell instances, 1,188 MOS calls, all eight required state bits and distributed SPEF wiring. The closure includes every predecessor through the registers, with no forced internal logic values. Omitted receivers contribute Liberty pin loads. Coupling to an omitted conductor is treated as a capacitor to AC ground. A separate 63-cell circuit checks all four monitor bits after one, two and three widely separated updates. These circuits use ideal supplies and inputs at macro terminals. They omit neighboring switching, die-level power delivery, random variation, the package and controller. The [flat layout study](../../manufacturing/flat/) uses a different extractor and never enters these models.

### A failed load can look like an arithmetic error

The [first panel](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49229945129) stopped on a solver warning. The follow-up accepts a single documented dynamic GMIN failure only with successful true GMIN startup and complete samples. The [second panel](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49230575883) stopped on an actual input check. Its 14 completed fast and typical traces match the repeats. There is no slow result from that run.

A [reproduction](records/ss/assessment.json) with voltage logging showed that at the slow corner the intended ones in lanes 10, 11, 12 and 13 were **0, 0, 1, 0** before launch. The first load was already wrong. Lane 11 crossed half supply about 106 ps before its local clock but still missed. Extending the wait before launch alone produced exactly the same stored bits. Giving each command its own 8 ns preparation interval at the simulated macro inputs produced 1, 1, 1, 1. The [sampled display traces](records/preload.json) are for plotting only. The full analysis always uses the complete archived grids.

| Wide pulse preparation | Fast | Typical | Slow |
|---|---:|---:|---:|
| Initial | 7/7 | 7/7 | 1/7 |
| Later launch only | 7/7 | 7/7 | 1/7 |
| Longer lead on every command | 7/7 | 7/7 | 7/7 |

The numerator counts checks qualified for analysis. The single slow passes in the first two rows are the separate monitor trials. Every cell has a baseline, tighter solver, alternate initial guess, two load settings, a second clock slew and the monitor. The six arithmetic conditions in a cell are dependent. Across the 64 transient records including the trial there were 30 explicitly logged DC fallback sequences. The separate six inverter/RC checks require a larger load to slow both polarities. The 1 kΩ and 100 fF control crossed half supply at 569.364 ps, including the input delay.

### Propagation after the revised preparation

The interval is from the first local clock rise **at the receiving register** to D crossing half supply. Positive differences favor Skew. The two comparisons are lanes 10 minus 11 and 13 minus 12. Numbers below are ps. The first two columns use the original 50 ps full-swing ramp. The minimum takes both pairs and every arithmetic sensitivity, including a 250 ps clock ramp.

| Model view | First pair | Second pair | Minimum difference | Largest shift after solver refinement |
|---|---:|---:|---:|---:|
| Fast | 143.549 | 165.690 | 140.052 | 0.956 |
| Typical | 216.385 | 244.798 | 211.379 | 0.720 |
| Slow | 348.379 | 378.912 | 340.862 | 0.552 |

Changing the DC starting hint did not change any of the twelve baseline intervals at the recorded 1 fs precision. At the matched 250 ps input ramp all twelve times lie in the corresponding SDF propagation ranges. Remove each end's own setup term and the 250 ps uncertainty from its period before comparing. A separate directed OpenSTA **period** includes those terms. No probability or statistical coverage follows from agreement among models of the same design.

### Second edge

The [registered sweep](capture-plan.md) enlarges the circuit to 36 state bits, 458 cells and 3,296 transistor calls. It retains the echo, both XORs and monitor. It reads Q twice after each pair and requires stable references. The original slow preparation [fails the wide guard](records/ss/ss-boundaries.json) and all seven shorter trials. All 32 target observations are unqualified. A revised sweep has its own identity. A boundary, if resolved, applies to that bit, pulse shape, load and corner only. The reported integrated rail covers the retained circuit and a specified time window. It is unsuitable for assigning energy to an implementation or comparing periods with different observation windows.

## Reproduce

Run the first two commands from the repository root without a simulator or network. The third fetches the pinned public objects and libraries, regenerates the decks and checks all original samples and the failed panel. Use `--raw` in an existing full checkout with the pinned library cache.

```sh
python3 -m characterization.transient.wide
python3 -m unittest characterization.transient.test_capture characterization.transient.test_preparation
python3 -m characterization.transient.wide --fetch
```

To regenerate simulations on Linux x86-64 follow [the clean job](../../.github/workflows/reproduce.yml) and [the simulator build](build.sh). Each job uses a fresh build tree. Run the inverter pilot first, then `python3 -m characterization.transient.settle ss --patient --fetch` for a revised wide panel or `python3 -m characterization.transient.capture ss --patient --fetch` for the corresponding capture sweep. Replace `ss` with `ff` or `tt` for the other corners. Omitting `--patient` keeps the earlier procedure. The terminal guard and unqualified results are expected evidence. Changing the read time or threshold to turn them into passes violates the study rules.
