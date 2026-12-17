# What a calibrated edge can tell us at 16 GSa/s

**The guard calibration worked on the simulated input pad. It still could not distinguish two close timing corrections.** On all 24 short traces the estimated pad interval stayed within 14.5 ps of its command, for every sample phase and every allowed voltage label. The model uses prescribed input ramps. No real probe, digitizer, fixture, time base or chip was tested.

[Change a voltage reading](https://nazeeh111.github.io/Silicon-Verdict/edge/) · [Analysis plan committed before fitting](https://github.com/nazeeh111/Silicon-Verdict/blob/ba8babb8428da4a2af057d2431dd5fdb0b80776a/characterization/edgecal/plan.md) · [Full comparison table](records/comparisons.csv) · [Summary](records/summary.json) · [Guard calibration](records/calibration.json) · [Second calculation](records/certificate.json) · [Coupled simulations](../transport/)

## Which timing question can be answered?

The [original reader](../sampling/) kept only the last definitely low and first definitely high sample on a rising edge. At 16 GSa/s the 62.5 ps spacing alone prevented a 25 ps result. Here a reported intermediate voltage also constrains where the crossing could be. The extra information comes from an **assumption about the shape of the waveform**. Holding only the nominal sample rate constant does not make the two readers interchangeable.

The reanalysis uses already published ngspice waveforms. Calibrate separately for the input pad and the modeled internal terminal using only eight slow guard traces. Evaluate the remaining 24 short traces on each channel. They cover two layouts, two input words, three command intervals and two numerical settings. The 24 cases share designs, pulses and model assumptions. They are neither independent draws nor new laboratory observations.

| Rate | Pad within ±25 ps | Worst pad error bound | Terminal within ±25 ps | Worst terminal error bound |
|---|---:|---:|---:|---:|
| 16 GSa/s | **24/24** | 14.500 ps | 16/24 | 60.041 ps |
| 32 GSa/s | 24/24 | 14.000 ps | 16/24 | 57.853 ps |
| 64 GSa/s | 24/24 | 12.625 ps | 16/24 | 57.051 ps |

At the pad the target is the command. At the terminal the target is 1,532 ps in all short tests. Each bound covers every sampling phase and every voltage error in the declared set. Timing is in picoseconds below. Rows give the outer limits across eight cases per command at 16 GSa/s.

| Command | Pad envelope | Terminal envelope | Terminal cases within ±25 ps |
|---|---:|---:|---:|
| Plain, 1,532 | 1,517.500 – 1,546.500 | 1,471.959 – 1,503.064 | 0/8 |
| Fixed, 1,567 | 1,553.500 – 1,580.500 | 1,509.521 – 1,539.929 | 8/8 |
| Inverse, 1,574 | 1,559.500 – 1,588.000 | 1,516.958 – 1,546.926 | 8/8 |

The plain command misses the internal target even with perfect knowledge of the historical model trajectory. For the other commands, the fixed correction's interval includes zero error. It is impossible to certify that the inverse is closer from these enclosures. None of the four paired layout and input comparisons separates the two commands at any of the three rates. A decision about the captured arithmetic still needs a different test. The [five-probe comparison](../monitor/plan.md) concerns stored bits.

## How the shape enters the result

The [collector](collect.py) checks the original voltage-slice digests, requires strictly monotone traversals between 19% and 81% of rail and retains every integer percentage crossing as a rational number of femtoseconds. The 50% instant is the reference. For a reported voltage in the one-percentage-point bin $[j,j+1)$, true voltage can range from $j-1$ to $j+2$ percent under the stated one-percentage-point error allowance. The [calibration](calibration.py) stores the smallest and largest offset from the crossing for that range on the guard edges. It rounds outward to femtoseconds and expands each end by 2 ps.

If that offset lies in $[a,b]$, a reading at time $s$ places the 50% crossing in $[s-b,s-a]$. The [reader](reader.py) intersects these constraints within each edge, subtracts the first rise from the second and widens the period by 2 ps on each side. It receives no target or sample phase. We independently check whether the calibration covers the entire continuous test edge between the specified levels. The needed extra margin beyond the rounded guard envelope was zero on the pad and at most 0.088 ps on the terminal. Real hardware cannot assume these values.

## Two ways to verify the limits

1. [Enumerate phase cells](uncertainty.py). The possible reported bins of a sample change only at an integer percent crossing. Reduce these instants modulo the sample pitch. Evaluate each boundary and one point between successive boundaries. The phase shifts all samples by the same amount and cancels in the period. For each sample either a central label is mandatory or a plateau label can remove its constraint. Check that every allowed labeling has the same four-edge structure. After calibration coverage is confirmed, optimize the lower and upper endpoints separately. Each edge interval contains the true crossing and the extrema use independent label choices.
2. [Sweep mandatory sample intervals](certificate.py). The true voltage region $[21,79)$ forces a central label. For each rising edge split that region by the integer voltage and by sample index. Sweep the resulting phase intervals. A mandatory region must span at least one pitch. Each ambiguous region at its sides must span at most one. The code checks both directions, endpoint ties, plateau length and separation. It evaluated 15,144 rising-edge phase intervals and verified 288 complete extremal label sequences against the underlying crossings, including their feasibility and exact time bounds. The two programs were developed in the same project. Independent laboratory replication is open.

The [detailed archive](records/study.json.gz) contains both attaining sequences for every case. During development the checks disagreed about the *required* extra shape margin. The second calculation had subtracted the expansion twice on one side. Tests now perturb only one end at a time. The correction did not change the frozen margins, forecasts, waveforms or primary results.

## A conditional budget for a future lab

The [post hoc sensitivity calculation](sensitivity.py) changes the symmetric shape allowance $b$ on each edge, with the voltage labels and all phase cells fixed. Widening by one ps expands each extreme of the period by two ps. At 16 GSa/s the largest absolute pad error bound on these inputs is $8.5+2b+u$ ps, with $u$ the additional time-base allowance in ps, over the tested range of margins. With $u=2$ ps, $b=7.250$ ps just meets the 25 ps goal. At 7.251 ps the bound is 25.002 ps. Both values were [recomputed](records/sensitivity.json) across all 24 cases. This algebra describes the observed traces under the stated rules. It cannot convert an unmeasured setup into a calibrated experiment.

[Virginia Tech BRICC](https://bricc.ece.vt.edu/equipment_facilities.html) lists a 16 GSa/s peak rate. This supplies a numerical example only. A lab would have to establish its own bounds for amplitude, bandwidth, loading, environment, shape repeatability and correlated clock error, including the effects of its actual probe and instrument. Independent verification of the pulse count and absence of hidden crossings is essential. The [existing hardware protocol](../../bench/trace.py) retains the original conservative rule. A new physical reader would require a distinct registration and authorization.

## Reproduce

Python 3.12 or later suffices. From the repository root, the first run uses only the compact data. The single witness printed by the last command is one feasible adversarial labeling. It is distinct from the envelope across all phases.

```sh
python3 -B -m characterization.edgecal.collect
python3 -B -m unittest -v characterization.edgecal.test_uncertainty
python3 -B -m characterization.edgecal.study
python3 -B characterization/edgecal/certificate.py
python3 -B -m characterization.edgecal.sensitivity
python3 -B -m characterization.edgecal.reader characterization/edgecal/records/example.json
```

To re-extract from the 16 public evidence commits, run `python3 -B -m characterization.edgecal.collect --fetch`. Use `--raw` instead with the complete portable Git bundle. The [manual workflow](../../.github/workflows/waveform-replay.yml) offers `guard-calibration`. All outputs remain simulation evidence.
