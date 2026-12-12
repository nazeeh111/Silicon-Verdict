# Does the correction change which board is chosen?

[Original measurement report](https://github.com/targeted/fpga-reg-power/tree/77b3bfb326b52d0519eed9092876e3aeb6ea2b88) · [Protocol](power-plan.md) · [Computed aggregates](power.json)

**Evidence boundary.** This is a historical reanalysis of another project's physical FPGA measurements. The same nominal experiment used different development boards, chain sizes and regulator paths. The published ranking was visible before the analysis. It is neither a blind test nor a measurement of Silicon Verdict. No observation here is used to choose its circuits or fit its silicon predictor.

We asked which board of a pair would draw less incremental USB power per instantiated register at 100 MHz. The workbook contains voltage and current with the chain active, idle power and register counts. We used both the 10 and 25 MHz observations as available inputs. One board had only 25 MHz data. The upstream author describes the clock limitation and extrapolates a 100 MHz number in a summary table. We [excluded that row](https://github.com/nazeeh111/Silicon-Verdict/commit/b46369cc225b415d193fcbf8ca2b4919973fd02a). An extrapolated value cannot be its own test label.

For every pair, train only on boards outside both represented supplier blocks. There are 23 complete boards, 253 unordered pairs and 26 distinct training exclusions. Fittings are shared within an exclusion. The predictors are specified in the [original analysis plan](https://github.com/nazeeh111/Silicon-Verdict/commit/9da61d7f98d48459f13d3120d2ca4557950d3bb2). Extra power is the measured value of the chosen board less the lower of the two measured values. Both error columns are in µW per register.

| Prediction | Reversed orders | Mean absolute error | Mean extra power |
|---|---:|---:|---:|
| 10 × 10 MHz | 23 | 36.798 | 1.0031 |
| 4 × 25 MHz | 14 | 12.208 | 0.2961 |
| Mean of the two | 17 | 23.838 | 0.4097 |
| 25 MHz scaling plus a common fitted offset | 14 | 15.818 | 0.2961 |
| Ridge residual correction | 8 | 6.877 | 0.1384 |

The common offset changed numerical errors without changing any choices. The ridge model's mean excess was 0.1577 µW per register below the 25 MHz baseline on these pairs. Giving equal weight to the 26 block pairs yielded means of 0.0990 and 0.1798 µW per register respectively. Dropping evaluation pairs touching one block at a time left signed differences between −0.2100 and −0.0595. These are descriptive contrasts on an overlapping historical sample.

Under the hypothetical perturbations in the plan, three target pairs have overlapping intervals. Of the 250 remaining pairs, the baseline reversed 11 orders and ridge reversed five. This is not instrument calibration. At 100 MHz, 1 µW per register corresponds to 0.01 pJ per nominal register-cycle. This normalization still includes board-level and shared overheads. No switched capacitance or device energy is identified.

## Reproduce from the external source

```sh
python3 external/power.py --fetch
python3 external/check_power.py build/external/power_data.ods
```

For an existing download use `python3 external/power.py --file PATH` followed by `python3 external/check_power.py PATH`. Both scripts require the exact SHA-256 of the [pinned ODS](https://github.com/targeted/fpga-reg-power/blob/77b3bfb326b52d0519eed9092876e3aeb6ea2b88/docs/power_data.ods). No macros, expressions or external scripts are executed. The original workbook remains upstream.

The first calculation reads raw cells, checks the stored results and solves a centered two-variable regression. The second parses stored formula results using a separate XML reader and solves a three-variable normal equation in unscaled coordinates, with 50-place decimal precision and an explicit intercept. It reproduced all primary reversal counts and all five mean absolute and excess-power errors to the reported six decimal places.
