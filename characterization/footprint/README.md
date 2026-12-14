# Does more area buy a resolvable comparison?

**No additional decision cleared both models.** At the [recorded €160 premium](../access-and-cost.md), the four-tile layout offers two leads for further investigation. Neither is ready to use for a prediction. The results apply to these original AREA 0 blocks before fill. Placement and wiring changed together. This is a development analysis with no claim about fabricated devices.

[Comparison plan](plan.md) · [Frozen choices](https://github.com/nazeeh111/Silicon-Verdict/commit/408187b5edab64d92137d56969a71fbe4947d618) · [Linux replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49218424964) · [192 raw reports and receipts](https://github.com/nazeeh111/Silicon-Verdict/tree/ee7785934f4068fef55e4f366e2e0eab02389b73/audit) · [All scores](scores.csv) · [Decisions](decision.json)

## Which screen changes the answer?

Each row covers four comparisons. The first two allow a different stimulus per layout. The third uses one input change, observed bit and predicted ordering per comparison across both layouts. A pass requires a strictly positive margin after subtracting 50 ps for two hypothetical 25 ps errors.

| Selection | OpenSTA alone, pair only | OpenSTA with references | SDF with references | Both with references | Best joint margin before subtracting 50 ps |
|---|---:|---:|---:|---:|---:|
| Two tiles | 2 | 0 | 0 | 0 | −798.102 ps |
| Four tiles | 2 | 2 | 0 | 0 | −411.939 ps |
| Same trial on both | 2 | 0 | 0 | 0 | −798.102 ps |

For the four-tile weighted sum, holding A at zero and changing B from 16 to zero switches bit 6. Conditional OpenSTA gives 72.026 and 86.379 ps after taking the smaller of pair and reference gaps for each comparison. The delay-file envelopes give −453 and −411.939 ps. Even the signed pair gaps alone are negative in those envelopes. The search found **no supported nonnegative radius** under the joint rule, including zero. The four-tile OpenSTA-only limits for these trials are strictly below 36.013 and 43.1895 ps respectively. These limits say nothing about available instruments.

## What was counted?

Each comparison starts with 65,536 old words × 16 one-bit changes × 8 observed bits. The addition output changes in 1,836,032 cases and the weighted sum in 2,625,536. A directed path requires every unchanging gate input to stay at its certified level. The intersection across both copies of both circuits and both footprints leaves the following sets.

| Task | Challenger sample | Eligible combinations | Joint path classes |
|---|---|---:|---:|
| Add | Draw | 163,712 | 16 |
| Add | Search | 161,072 | 16 |
| Weighted sum | Draw | 72,707 | 27 |
| Weighted sum | Search | 72,475 | 27 |

The 469,966 combinations include repeated words and shared lanes. Ignoring references, 32,576 **four-tile only** addition cases in the search arm clear the SDF threshold. None clears it across both footprints. These counts describe all candidates. The table above describes only the frozen optima, including negative ones. OpenSTA was run on those selections only.

Every query starts a fresh process. The nominal 20 ns period less the 4 ns external input allowance and reported setup slack gives required lead at UI0. The constraints include 250 ps clock uncertainty. All 192 ordered pin and direction sequences matched. Sixteen independent testbench invocations each checked early and late capture, the arithmetic, counter, commands and internal pin values. All 16 deliberate wrong capture values failed. Repeated input choices are dependent. This single-edge endpoint gives no periodic clock rating.

## Reproduce

From the repository root, run these commands with Python 3.12. The first three need only the checkout.

```sh
python3 -m characterization.footprint.audit
python3 -m characterization.footprint.decision
python3 -m unittest characterization.footprint.test_decision -v
python3 -m characterization.footprint.audit --fetch
python3 characterization/library.py --fetch
python3 -m characterization.footprint.study --fetch
```

Use `--local-objects` instead of `--fetch` for the raw report audit in a complete offline clone. With the libraries and evidence already present, omit `--fetch` on the search. The [Linux workflow](../../.github/workflows/footprint.yml) rebuilds the search, simulates the unmodified netlists and regenerates the reports with the pinned OpenSTA writer. Compare the generated `build/footprint/records/replay.json` with [the archived file](replay.json). Any integration or filler change requires new extraction and a fresh decision. Fabrication remains on hold.
