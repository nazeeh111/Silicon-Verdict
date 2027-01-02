# A carry decision with and without the majority cell

**On the prespecified balanced workloads, the standard majority cell makes the counter unnecessary.** For the nominal circuit it costs less than either alternative on every individual input class in the three-gap experiment. The result for a slow model depends on the mix of launch slots.

[Forecast](https://github.com/nazeeh111/Silicon-Verdict/commit/4cb1fa267a4e6836a1cb953a3bf27c71ca19a872) · [Protocol](protocol.md) · [Preview replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/53232264455) · [Reference run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/53231213688) · [240 simulated traces summarized](reference.jsonl) · [Scores](results.json) · [Information limits](limits.json)

## What was tested blind

Choose the carry bit of A + B + U×V. The first two circuits use a factorization with either a three-input AND (Sum) or a compound AND-OR gate (Product). Majority uses one AND for the partial product followed by a three-input majority cell. The circuits use identical logic before and after the change in modeling fidelity. Their standard-cell areas are 25.024, 26.2752 and 16.2656 square micrometers respectively, excluding wiring, drivers and receivers. The comparison concerns the carry only.

The new forecast was locked before reading the reference transients. A cheap, electrically simulated preview allowed incomplete pulses and retained individual controls. The independently configured reference added junction geometry, finite drivers, actual inverter receivers, longer ramps, line resistance and capacitive coupling. All 240 deck hashes were fixed before reference simulation. Both pathways use ngspice and the same SKY130 model family. Their configurations are separate. This is not independent laboratory replication.

Each label UVXY records two fixed partial-product inputs and the late-slot flags for rising A and falling B. Every three inputs have identical waveform histograms across the two eight-trial workloads. Even and odd refer to the parity of the four bits.

| Gap | Workload | Sum | Product | Majority |
|---|---|---:|---:|---:|
| 720 ps | Even | 29.934 | 39.035 | 15.349 |
| 720 ps | Odd | 33.470 | 34.403 | 15.681 |
| 180 ps | Even | 26.527 | 35.571 | 14.833 |
| 180 ps | Odd | 20.680 | 25.091 | 9.746 |
| 90 ps | Even | 21.216 | 29.031 | 11.320 |
| 90 ps | Odd | 16.065 | 19.284 | 7.378 |

Mean isolated core supply energy in fJ per complete cycle, nominal 1.8 V, 25 °C, finer Gear run, piecewise-linear integration. Scoring uses both numerical settings and both integrations as matched scenarios. The 240 decks comprise three model points, ten distinct launch pairs, four controls and two numerical solvers. Each deck runs three candidates.

The preview chose Sum when only two alternatives were offered and Majority when all three were offered, with no extra information requested. All six primary decisions had zero regret under the tested nominal scenarios. **The full-swing baseline also got six of six.** Transferring the old signed difference got all three applicable two-choice cases. The settled-endpoint model tied all circuits. Its registered lexical tie break happened to succeed on all three menus and fail on all three pairs. There is no evidence of improved selection over the full-swing rule on this panel.

At the slow point with a 90 ps gap the pair reverses in favor of Product. The preview's worst loss reaches 0.133 fJ on the core. The three-way decision remains valid on both balanced workloads at the slow, nominal and fast points, on the core rail and with the input and receiver rails included. The 30 eligible column occurrences projected from the existing workload also led to 36 within-budget decisions at nominal conditions. Their slot labels were assigned, and some columns have few examples. These are diagnostic cases only.

## What could we have skipped?

The following analysis was developed **after** scoring. It considers any frequencies of the 16 input classes, with independent return cycles. At nominal settings and gaps of 90, 180 and 720 ps, Majority beats both alternatives for every class. The smallest core margin is 0.898 fJ. Workload counts are unnecessary on that grid. Including the slow model removes this unconditional result.

Now permit any one of the tested gaps, model points, numerical methods and energy boundaries to apply throughout a workload. Only one aspect of the workload is disclosed. At least one trial matches a tag pattern. The budget is 0.05 fJ of mean regret, just as in the frozen study. We ask how many total trials this one occurrence can protect.

| Maximum number of specified bits | Longest guaranteed workload | An optimal pattern |
|---:|---:|---|
| 1 | 5 | A early |
| 2 | 43 | A early, B late |
| 3 | 43 | A early, B late |
| 4 | 94 | Both controls high, A early, B late |

A pattern is a conjunction of fixed tag bits, with the remaining bits free. These results concern equal-weight trials in the simulated model set. With core energy alone the two-bit limit is 60.

### A sharp check, including the next trial

Fix one scenario and one competitor. Write h for the largest Majority-minus-competitor energy among the sixteen tags, and l for its largest value on tags satisfying the pattern. When m or more of N trials match, the worst possible difference is

```text
[m × l + (N − m) × h] / N.
```

The bound is attained by repeating maximizing tags, since the remaining trials are unrestricted. Take the maximum across matched scenarios, competitors and zero. The optimal lower bound on the required hit count follows by rearranging this inequality and rounding up. Every pattern's maximum length with one occurrence is the smallest length limit of any of its individual matching tags. This also explains why the best two-bit pattern is unique. At length 43 the complete list of sufficient tags is 0001, 0101, 1001 and 1101. These are exactly the cases where A launches early and B late.

In the full tested set, one such occurrence among 43 trials limits worst mean regret to 0.0476131 fJ. At 44 trials, take one 0001 and 43 copies of 1010. At the slow point, 90 ps, Gear, native integral and total supply boundary, Majority loses 0.0520127 fJ per trial against Product. At the nominal point the same table instead requires Majority. No fixed design can meet the budget across those two conditions, even if all counts are disclosed. [Tests](test_transfer.py) independently check this example and the limiting labels.

**Only the three named gaps enter this certificate.** It is invalid to infer the same conclusion for every intervening arrival time from those samples.

## Reproduce

At the repository root use

```sh
python3 -B -m characterization.pairing.transfer.scoring
python3 -B -m characterization.pairing.transfer.limits
python3 -B -m unittest -v characterization.pairing.transfer.test_transfer
bash characterization/pairing/transfer/reproduce.sh
```

The first three commands use only Python and the checked-in artifacts. The shell command also verifies upstream inputs, the transistor truth tables, the independent reference wiring, the frozen predictions and the RTL using Yosys. Add `--preview` to run the lower-fidelity calculation, or `--reference` to simulate all 240 reference decks with ngspice 47.

```sh
python3 -B -m characterization.pairing.transfer.scoring --new build/ui/activity/reference
```

The reader checks the complete deck inventory, rails, integration agreement and identities before scoring. Each line of [the reference archive](reference.jsonl) contains a deck digest, grid digest, time sample count, rail integrals in attojoules and peak signal excursions in parts per million of supply. Each rail lists raw-grid integration then ngspice integration. The archived records preserve the reported quantities. Replay the generator for full waveforms. The experiment includes no observed device parameters, on-chip power delivery, thermal feedback or claim of physical performance.
