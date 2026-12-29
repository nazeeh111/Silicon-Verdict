# Two settings to verify on an external oscillator

**The residual rule increased average excess cost.** In the reference comparison the residual rule changed 180 of 340 two-setting shortlists relative to Ridge. Only ten changes affected the cost. One helped and nine hurt. Average excess was **381.763 parts per million (ppm)** for the residual rule and **194.545 ppm** for Ridge. Removing supply label 78 reverses this comparison. There is no evidence here of an improvement on Silicon Verdict hardware.

[Plan](plan.md) · [Published choices before assessment](https://github.com/nazeeh111/Silicon-Verdict/commit/2479a8840b397db4e863eeab90b997a01fa1a3e9) · [Collection](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52513687586) · [Assessment](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52522355956) · [Independent reader](check.py) · [All scores](records/scores.json)

## What decision was tested?

A laboratory can verify two of four possible settings at one supply level on the same oscillator. How much would it lose by omitting the best one? Each device gets four preliminary calibration readings reused across all its choices. A method can ignore readings it does not need. We assume that the better of the two selected settings would be correctly recognized during verification. The result is a lower bound on what an imperfect readout would cost for that selection.

The data are historical measurements of ten **external 22 nm FDSOI ring oscillators** from [Tim Strobel's DaRUS V1 archive](https://doi.org/10.18419/DARUS-5866). The experiment changes operating points within an existing circuit. It has no AI-designed circuit, manufactured Silicon Verdict chip or FPGA measurement. The arrays were publicly available, and the devices were familiar from two earlier analyses. We excluded all 590 previously selected labels. All new choices and forecast bytes were published before this analysis extracted held-device target responses.

For each setting, let $f$ denote the recorded frequency and $I$ the measured supply current. At a common supply we prefer a smaller $C=|I|/f^2$. This is proportional to a supply energy-delay product under steady measurement conditions. The record does not allocate current to individual components or include body-bias power. We do not estimate absolute energy or recommend bias settings. For a pair $P$ from a four-setting menu $A$, the displayed excess in ppm is

$$
10^6\left(\frac{\min_{j\in P} C_j}{\min_{j\in A} C_j}-1\right).
$$

The implementation rounds each ratio excess to the nearest part per billion before averaging. A miss means the selected pair omits every exact minimum. All choices include two different members. The [recorded table](records/losses.csv) also reports the cost of selecting a single setting and, separately, the period cost if each shortlist were verified for speed instead.

## Two panels and eight two-setting rules

Each panel contains 68 four-setting menus across 17 supply levels, each scored on the same five held devices, 06–10. The reference menus were selected without using any measured values. The disagreement menus deliberately put similar development costs together and favor differences among the four usable donors. They test a harder selection regime separately. Neither panel estimates population frequencies.

| Pair rule | Reference misses | Reference mean (ppm) | Reference worst (ppm) | Disagreement misses | Disagreement mean (ppm) |
|---|---:|---:|---:|---:|---:|
| Ridge | 3 | 194.545 | 45,793.620 | 64 | 1,167.066 |
| Residual | 11 | 381.763 | 38,241.578 | 85 | 1,634.466 |
| Nearest | 3 | 705.924 | 146,031.473 | 70 | 1,230.534 |
| Median | 13 | 2,394.220 | 200,976.687 | 84 | 1,779.816 |
| Center | 19 | 6,435.675 | 374,276.408 | 145 | 13,800.733 |
| Training | 16 | 1,145.720 | 146,031.473 | 115 | 2,112.307 |
| Robust | 16 | 1,145.720 | 146,031.473 | 115 | 2,079.648 |
| Fast | 137 | 44,343.173 | 411,187.057 | 155 | 23,682.175 |

Center and Median use the mean and median normalized donor cost of each setting. Fast ranks by mean normalized period. Nearest uses the device closest on the calibration readings. Training and Robust minimize training mean and worst excess, respectively. Ridge predicts the four normalized costs from calibration, using linear regression with a fixed penalty. Each of the four donor devices is omitted in turn to estimate a complete vector of prediction errors. The residual rule adds each vector to the Ridge prediction and keeps the original prediction as another scenario. It chooses the pair minimizing the largest predicted shortfall across those scenarios.

The scenarios preserve the way errors move together within a menu. They do not enclose future discrepancies. Ridge had lower mean excess than the uncalibrated Center on both panels, but higher mean excess for device 06 in both. On the reference panel the number of strict pairwise order reversals against recorded cost was 185 of 2,040 for Center and 108 for Ridge. On the disagreement panel these counts were 825 and 536. Both orders were tie-free for these comparisons. Speed is a different objective. Fast retained the fastest reference setting in every menu and still missed the lowest proxy cost 137 times.

## Where the primary result comes from

Positive changes mean that the residual rule cost more than Ridge. The four bias pairs and common supply for each menu are encoded in hundredths in [menus.csv](records/menus.csv). Menu numbers are zero based. Three of the nine harmful changes occur in menu 49. The one improvement is in menu 33. The largest improvement was **45,793.620 ppm** on device 07, larger than the worst individual harm of **38,241.578 ppm** on device 10. The other eight harms more than offset the benefit.

| Device | Different pairs | Better | Worse | Mean change (ppm) | Mean change if device omitted (ppm) |
|---|---:|---:|---:|---:|---:|
| 06 | 36 | 0 | 1 | +137.096 | +199.748 |
| 07 | 37 | 1 | 4 | −363.132 | +324.805 |
| 08 | 35 | 0 | 0 | 0.000 | +234.022 |
| 09 | 34 | 0 | 3 | +599.749 | +84.085 |
| 10 | 38 | 0 | 1 | +562.376 | +93.428 |

The primary mean difference is **+187.218 ppm**. Omitting any one held device keeps its sign. Omitting one supply label instead gives means from **−32.439 to +342.024 ppm**. Label 78 gives the sole negative omission. This is an influence check, with no device, setting or supply removed from the reported headline. The disagreement result is **+467.400 ppm**, with 26 improvements, 267 ties and 47 harms. One cannot use the 340 rows as independent replicates. These are finite comparisons on shared devices. There is no instrument uncertainty model or population confidence interval in the original test.

**Exploratory omission after review.** Menu 49 alone contributes 74,034,546 parts per billion when the changes for its five devices are added. This exceeds the net increase of 63,654,045 parts per billion across all 340 decisions. Omitting just those five rows changes the mean to **−30.987 ppm**. No other single-menu omission changes its sign. This observation was made after seeing the outcomes.

## Replay and provenance

Use Python 3.12 or later at the repository root. A standard-library run needs the [development rows](records/fit.csv), [held rows](records/test.csv) and published files in this directory. Use the last command in a full Git checkout to check the sequence of commits.

```sh
python3 -B -m external.shortlist.experiment seal
python3 -B -m external.shortlist.experiment issue
python3 -B -m external.shortlist.experiment score
python3 -IB external/shortlist/check.py
python3 -B -m unittest -v external.shortlist.test_shortlist external.shortlist.test_records
python3 -IB external/shortlist/check.py --history
```

The original fit solves a linear system in donor space. The [independent reader](check.py) solves the normal equations in feature space with integer determinants. It reselects the 136 menus, checks all 3,400 point-prediction vectors, reproduces 9,520 one- and two-setting choices, and compares each of their proxy and period losses. It recomputes reversals and omissions directly. The two representations use exact rational arithmetic after the published normalization.

The [development receipt](records/collect-run.json) binds the numerical CSV and issued forecast to the original public run. Device 03 was flagged on all 1,364 requested labels. It remains in the extract with blank responses. Four devices supplied 5,456 usable development readings. The five held devices provided twenty calibration readings. The [assessment job](records/assess-run.json) rehashed all ten source files, reproduced the fit extract, and checked the independently supplied collection digest against the earlier public issue before selecting 2,720 complete held readings. The CSV files were recovered from ordered, zero-based log lines with LF endings. The public run digests match the retained bytes. Replaying these data cannot create another holdout.

To repeat acquisition against the source, use separate clean checkouts for collection and assessment under the [sealed workflow](../../.github/workflows/darus.yml). Use phases `collect` and `assess`, passing the [original collection digest](forecast.md) to the latter. Both require network access and storage for roughly 0.75 GB of original files. A new job has a new run identity. Compare the numerical extracts and the choice and score digests. Never overwrite an original receipt.

**Attribution.** Tim Strobel (2026), [Ring Oscillator Characterization under Supply Voltage and Body Bias Variation in 22nm FDSOI Technology](https://doi.org/10.18419/DARUS-5866), DaRUS V1, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The numerical extracts and derived tables are distributed under that license. We selected labels, encoded coordinates in hundredths, masked flags, omitted jitter and computed predictions and costs. No endorsement is implied.
