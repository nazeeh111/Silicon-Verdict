# How sensitive are the decisions to the wire model?

**No call changed in the eleven tested scenarios.** The original mapping and its clock variant each passed four tests. The other three mappings passed one test between them. The arithmetic comparison, the stable paths that implement it and the reference circuit all matter. The tested changes left the differences across implementations intact. Mapping, cell locations, routing and availability of shared paths can all change together.

[Protocol](https://github.com/nazeeh111/Silicon-Verdict/commit/098b5ab8d0b1ca69cc9d0f1dfea470978ae2c5d8) · [Nominal choices](../../asic/accumulator/) · [Timing run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49225335067) · [Complete repeat](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49227420504) · [Raw evidence](https://github.com/nazeeh111/Silicon-Verdict/tree/ac5ee94d91fbe050a0fe5eb648e5dd44769562e7/audit) · [All 220 rows](scores.csv)

## What changed

For each routed layout we kept the same gates, pin transitions, clock, control checks and three cell libraries. We edited the original nominal SPEF including the clock and control nets. Resistance and total capacitor multipliers independently take values 0.9, 1 and 1.1. Two additional cases at original resistance scale the grounded entries up 10% and mutual down 10%, then vice versa. Each case uses a common set of factors across the entire panel. Both copies of every coupling element change together. The baseline uses the original bytes. This study followed inspection of the five nominal outcomes.

For each test take the minimum of the six signed lead differences and twelve reference clearances. A positive difference favors the forecast. The reference clearance is the candidate lead less the worst lead of the reference outputs at that corner. **Both minima must exceed 50 ps**, corresponding to an assumed 25 ps error on each estimate. Here the pair difference always set the lower margin. Scores below are in ps, rounded to the printed femtosecond. Empty entries in the CSV mean that at least one required path was unavailable.

| Layout, clock spacing | Challenger vs Direct | Nominal | Minimum | Maximum | Outcome throughout |
|---|---|---:|---:|---:|---|
| AREA 0, 45 µm | Add, Skew | 199.345 | 187.111 | 211.751 | Pass |
| | Add, Select | 269.212 | 261.727 | 277.436 | Pass |
| | FIR, Select | 327.212 | 313.353 | 341.309 | Pass |
| | FIR, Split | 234.996 | 222.820 | 247.517 | Pass |
| AREA 1, 45 µm | Add, Select | 223.526 | 214.253 | 232.748 | Pass |
| AREA 2, 45 µm | Add, Skew | −568.568 | −578.211 | −559.841 | Conflicting signs |
| | Add, Select | 3.020 | 1.317 | 4.314 | Too close |
| AREA 3, 45 µm | Add, Select | −396.034 | −419.803 | −372.518 | Opposite, too close |
| AREA 0, 35 µm | Add, Skew | 133.242 | 128.489 | 138.716 | Pass |
| | Add, Select | 232.089 | 228.572 | 235.879 | Pass |
| | FIR, Select | 305.217 | 295.586 | 315.036 | Pass |
| | FIR, Split | 227.876 | 216.108 | 239.733 | Pass |

The chosen option is Skew or Select on addition and Direct on both FIR tests. Across every scenario, nine of twenty decisions passed and eight lacked joint witnesses. The three scored failures kept their classifications. None of the 720 individual non-nominal contrasts (12 decisions × 6 comparisons × 10 changes) reversed sign. These contrasts share layouts and inputs. We do not use them as independent draws.

**A wrong call can be expensive even when a reversal is uncertified.** On AREA 3, A changes from 62 to 63 while B stays at 1 and output bit 6 is observed. Select requires more lead than Direct in all six views. Its largest modeled excess over those views ranges from 372.518 to 419.803 ps across scenarios. The smallest lead difference favoring Direct ranges from 4.780 to 9.789 ps. Even after flipping the forecast it fails the margin test.

The largest absolute shifts from the nominal minimum were 0.806 ps when changing only resistance, 23.507 ps when changing both kinds of capacitance together and 4.508 ps when changing them in opposing directions. These are finite test cases. They provide no bound between samples and no model of actual manufacturing variation. The layouts precede extra metal fill. The separate [extraction experiments](../../manufacturing/extraction/) supplied no multiplier. No SDF simulation was repeated in this study.

## Replay

From the project root with Python 3.12 or later, the first two commands work offline. For a shallow checkout, the third retrieves the published data objects and the original wire descriptions. It reads data with Git without checking out or executing artifact files.

```sh
python3 -m unittest discover -s characterization/wires -t . -v
python3 -m characterization.wires.audit
python3 -m characterization.wires.audit --fetch
```

Use `--local-objects` instead of `--fetch` in a clone with the evidence branches. The deeper replay reconstructs 55 wire files with separate decimal arithmetic, checks the control reports for 165 library views and reads all 1,584 directed path reports. It verifies the pin names and edges, slack, reference ceilings, signed margins and both possible decisions. The checker shares the original STA command serializer to bind constraints. Register-only endpoint reports and minimum select reports are committed by digest. Their full regeneration requires the [timing workflow](../../.github/workflows/wires.yml) with `check=true`. It rebuilds the inputs, compares report hashes and verifies the new raw files.

The timing tool passed the declared checks, including the nominal integer scores. Positive register slacks in these views cannot establish the first physical failure, an approved extraction flow or the ability of an instrument to resolve the difference.
