# Better arrival estimates, unchanged register decisions

On the four specified input changes, the central simulation agrees with all 48 forecast bits. Both copies of each design agree at all three corners. A scale fitted to earlier electrical trials cuts the mean absolute crossing error by 116.84 ps. It does **not** improve any bit decision on these cases. All evidence here comes from reduced-circuit simulations on the two-tile Johnson layouts.

[Predeclared readout](plan.md) · [Frozen decks](frozen.json) · [Supplementary forecast](feedback.md) · [Assignments](runs.json) · [All outcomes](results.json) · [Raw reconstruction](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49454395973) · [Four-tile transfer](../spacing/plan.md)

## What the registers did

A four-bit string lists two copies of Direct followed by two copies of the alternative. Each row has one predicted and observed string at FF, TT and SS. Bit positions count from zero. Each cell has two initialization controls and two numerical settings. No missing trials or failed controls were dropped.

| Function | Alternative | A,B before → after | Bit | Forecast | Readout at each corner |
|---|---|---|---:|---|---|
| 3A + 5B | Ripple | 43,76 → 43,77 | 7 | 0011 | 0011 |
| 3A + 5B | Graph | 59,16 → 57,16 | 7 | 1100 | 1100 |
| A − B | Prefix | 128,0 → 128,4 | 7 | 1100 | 1100 |
| A − B | Graph | 0,16 → 0,0 | 4 | 0011 | 0011 |

The entire panel was chosen by a static interval rule. Every bit has the intended direction at both numerical settings. The greatest reported movement between settings was 1.779 ps. The all-new and all-old controls each match 24 of 48 bits and no full vectors. Reversing the direction matches none. Every arrival rule tested, including the uncorrected baseline with or without its setup requirement, matches all 12 vectors. A ceiling effect therefore limits what can be learned about selection.

## The separate arrival forecast

The [earlier study](../aperture/README.md) supplied 24 central crossings. For spacing T, D time relative to the capture clock R, and maximum arrival estimate A, take the median of (T + R) / A. The frozen corner factors were 0.925496, 0.926406 and 0.928009. The pooled estimate was 0.927389. The supplemental estimator was fixed after scheduling and before waveform inspection. Each test stimulus differs from calibration. The filter also uses a different physical layout. Keep inference conditional on this particular selection, placement and model family.

| Predictor | Central MAE (ps) | Fine MAE (ps) | Closer than baseline, central | Closer, fine |
|---|---:|---:|---:|---:|
| Unadjusted | 137.391 | 138.287 | — | — |
| Per corner | 20.547 | 21.002 | 48 / 48 | 48 / 48 |
| Pooled | 21.010 | 21.515 | 48 / 48 | 48 / 48 |

The binary readout forecast and all required deck digests are in the [earlier lock](https://github.com/nazeeh111/Silicon-Verdict/commit/e4706bedf11506fdd33f3caf89f9be3a95f982b6). The additional [feedback lock](https://github.com/nazeeh111/Silicon-Verdict/commit/82d6ff556e08c3a98e31be802c31719ad194dcf3) cannot revise the pulse. No new chip, FPGA or post-fill timing data enters these results.

## Reproduce

Run from the repository root with Python 3.12 or later. The offline command checks the exact result file from summaries and the independent per-trace diagnostics. The final command downloads 24 hash-identified Git objects, checks the complete file inventories, parses the raw voltages twice and recomputes every result. With the evidence bundle already loaded, replace `--fetch` by `--raw`.

~~~sh
python3 -m bench.lineage.capture.assess
python3 -m unittest bench.lineage.capture.test_protocol bench.lineage.capture.test_assess -v
python3 -m bench.lineage.capture.assess --fetch
~~~

Expected SHA-256 of results.json is `c613745457d93131787cf524e086c81e5c5082eb7439fda49bc033b26044f79e`. The reduced net omits some neighbor switching, power variation, the carrier and added metal. These results provide no physical guard band or maximum clock frequency.
