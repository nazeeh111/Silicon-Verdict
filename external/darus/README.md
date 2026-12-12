# A separate external process-variation test

Source: Tim Strobel (2026), [Ring Oscillator Characterization under Supply Voltage and Body Bias Variation in 22nm FDSOI Technology](https://doi.org/10.18419/DARUS-5866), DaRUS V1, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [published file inventory](https://darus.uni-stuttgart.de/dataset.xhtml?persistentId=doi:10.18419/DARUS-5866) lists ten devices and measurements of frequency, jitter and supply current. This project has no affiliation with the authors. Any extracted tables are our transformations of the attributed source.

These are historical measurements of unrelated devices. They are ineligible for the benchmark, the physical learner or any claim about the IHP test chip. A held-out analysis of these records can examine how a ranking behaves across conditions. It cannot be a prospective physical experiment.

## Data availability check

First check the publicly catalogued identifiers and MD5 values, then inspect the record structure of only DUT 01. Record strong digests, field names, units, missing configurations, limits and repeated measurements before fixing the comparison. Keep all other files out of schema selection. If a file is inaccessible, malformed or materially incomplete, report it explicitly. The third file is shorter by catalogue size. Do not infer a complete rectangular design from equal metadata or silently replace missing observations.

Run `python3 external/darus/source.py` to inspect the first file. It needs curl and local storage for that single public data file. It requests no account or key. Data under `build/darus/` are local inputs. The [analysis protocol](plan.md) fixes all comparisons.

## Held-out results

**The closest calibration reading made the fewest mistakes.** The fitted correction beat the central reading in the pooled table, but neither its advantage nor an improvement over the nearest-reading control survives as a general claim.

The [locked predictions](forecast.md) cover 354 settings and five held-out devices. Each setting yields ten overlapping pairs. The [scoring run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49016819225) verified the public prediction bytes before extracting the [evaluation responses](data/test.csv). The [preserved job output](https://github.com/nazeeh111/Silicon-Verdict/tree/b1cbb58487b6777b8eab72a860382330a2892e86) contains only the selected measurements and their inventory. No response from a Silicon Verdict device was used.

| Decision rule | Wrong strict orders / 3,400 | Mean excess period | Worst choice | Switches from central |
|---|---:|---:|---:|---:|
| Central reading | 110 | 0.027651% | 3.228% | 0 |
| Nearest calibration | 97 | 0.011799% | 2.309% | 147 |
| Additive response | 525 | 0.322647% | 11.209% | 633 |
| Fitted log correction | 102 | 0.015679% | 3.021% | 62 |

A device's frequency determines its period ordering in the opposite direction. For the chosen device, the relative cost is the larger frequency divided by its own frequency, minus one. The main panel includes 340 nonzero-bias settings, all ten pairs and no ties. There was one reading per device and setting. The separate zero-body-bias panel gave no order errors in 140 comparisons for any method.

### What the average hides

All 110 mistakes from the central reading involved DUT 07 versus DUT 09. The correction reduced mistakes on that pair to 83 but introduced 19 on DUT 06 versus DUT 10. The pooled difference was −0.011972 percentage points. Dropping either DUT 07 or DUT 09 moved the difference to **+0.006720 points**. These are five devices and ten pairs, with no established independence across dies or lots. Treat the analysis as descriptive.

With a 1% minimum relative gap filter, 2,806 contrasts remain. The central, nearest, additive and learned rules have 36, 10, 337 and 12 reversals respectively. This is sensitivity to a chosen discrepancy threshold. No instrument precision was inferred. [All per-pair decisions](data/decisions.csv), [sensitivity tables](data/report.json) and [input attribution](data/README.md) are available.

A separate [50-digit calculation](independent.py) re-enumerates the sample and uses a four-by-four donor-space solve. The original used five feature coordinates. Rounding the 7,080 log forecasts independently changed the last printed decimal in 155 values. All 14,160 decisions and every reported mean cost agreed. See the [receipt](data/decimal.json). This cross-check shares the extracted data. It does not authenticate the original instruments.

## Reproduce

From a checkout root, use Python 3.12 or later.

```sh
python3 external/darus/experiment.py verify
python3 external/darus/report.py
python3 external/darus/independent.py
python3 external/darus/test_experiment.py -v
```

To repeat selection from the original 6.8 million rows, use one clean checkout per data stage, or rename `build/darus/report` after the first. The local cache is outside Git. The downloader uses publisher IDs and checksums and requires about 0.75 GB of storage. The [predeclared protocol](plan.md) is the definition of the population, calibration rules and exclusions.

```sh
python3 external/darus/experiment.py fit
mv build/darus/report build/darus/fit-replay
python3 external/darus/experiment.py test
```

The [hosted workflow](../../.github/workflows/reproduce.yml) provides stages `process-fit` and `process-test`. Always compare the complete input SHA-256 inventory and the frozen files. Download failures or an unexpected source must stop that replay.
