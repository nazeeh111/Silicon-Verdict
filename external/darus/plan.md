# Held-out reanalysis of device ordering

**Prior access.** This is a historical, open-data exercise on [Tim Strobel's ten-device dataset, version 1](https://doi.org/10.18419/DARUS-5866), released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It is excluded from SV1–3, the competition and all project hardware records. The [first-file check](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49015887815) showed one row of DUT 01 and column names. The [label inventory](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49016093484) showed 17 supply levels and two bias axes, 200 levels each, for 680,000 unique settings. The third file is smaller by catalog size. This plan is written before extracting training data or accessing DUTs 02–10. The public availability of all outcomes precludes calling this a new physical experiment.

## Question

Do five calibration readings on an unfamiliar oscillator help choose the faster device in a pair at another recorded setting? Can the error in a one-point prediction be learned from **other** devices? The endpoint is the ordering of the recorded frequency column. The experiment is about devices, not different architectures. No supply, bias, instrument unit, clock limit, energy or independence of dies is inferred from the file labels.

## Split and coverage

Use DUTs 01–05 only for fitting. DUTs 06–10 are held out except for five calibration readings per device. File IDs are stable pseudonyms for this analysis. The split is by the catalog order, without an assumption of random assignment. Do not reassign or replace an incomplete device. Fit the rules, publish their table of predictions and digests and verify against that table before exposing held-out response columns to the scorer. Whole source files are necessarily fetched even for calibration. The fitting stage parses only the setting labels of non-anchor held-out rows. It reports the coverage and file digests. The holdout is a separation in analysis, not a blind acquisition.

Canonicalize the columns (vdd, vbbn, vbbp) by multiplying their decimal values by 100, rounding to the nearest integer and requiring a discrepancy of at most 0.000001 in the scaled value. No duplicate setting within a file is allowed. Use five anchors in these integer label coordinates

| Label | vdd | vbbn | vbbp |
|---|---:|---:|---:|
| A | 80 | 0 | 0 |
| B | 80 | −100 | 0 |
| C | 80 | 0 | 100 |
| D | 72 | 0 | 0 |
| E | 88 | 0 | 0 |

For each integer supply 72 to 88 draw 20 configurations without replacement from `−199 ≤ vbbn ≤ 0` and `0 ≤ vbbp ≤ 199`, removing anchors and all points where both biases are zero. Sort by the raw SHA-256 of `sv-darus-1|supply|vbbn|vbbp`, base-ten integers without whitespace or padding. These 340 settings are the primary sample. The other 14 zero-bias supplies form a separate check. Keep these denominators fixed. Inspect all ten unordered held-out pairs. Thus 3,400 primary and 140 secondary cells are attempted. A frequency must be finite and strictly positive with status `[]`. Preserve missing and invalid labels. No rerolls or outlier clipping.

## Frozen rules

Let `z_i(t)` denote log frequency at setting t. Write `b_i, c_i, d_i, e_i` for the four noncentral anchor values less the value at A. Compare the following scores. Higher ranks first.

* **Central** uses `z_i(A)`. A shared mean shift learned from donors cannot change this ordering.
* **Nearest** uses the closest available member of the five fixed anchors in squared Euclidean distance after scaling each axis by its catalog span (16, 199, 199), ties in ABCDE order. Require all five anchors for the matched analysis.
* **Additive** uses `z_i(A) + (−vbbn/100) b_i + (vbbp/100) c_i + |vdd−80|/8 · h_i` where h is d below 80 and e otherwise. This explicit response surface is a conventional alternative with the same five readings.
* **Learned** starts at `z_i(A)`. At each target t, use fitting devices with all five anchors and an eligible response at t. Require at least four. Regress `z_i(t)−z_i(A)` on `[z_i(A), b_i, c_i, d_i, e_i]`. Standardize using the training population mean and population standard deviation, treating a constant column as zero. Fit an unpenalized intercept and minimize summed squared errors plus the squared norm of the slopes. Add the predicted residual to the central value. Round log scores to 12 decimal places at the forecast boundary for all rules. The calibration data are measurements, so this externally trained rule does not predict from RTL alone.

## Decision loss and limitations

For each cell, pick the larger predicted log frequency, breaking a forecast tie by smaller device ID. Report prediction ties and recorded ties separately. For a strict order, count a reversal only if the predicted and recorded signs are opposite. Decision regret is the excess period relative to the faster device, `max(f_i,f_j)/f_chosen−1`. Frequency units cancel. Keep zero-loss ties. The primary contrast is learned minus central mean regret over the **same complete cells**. Report all four rules, counts by pair, strictly resolved reversals, switches and worst losses. Show both mean over cells and an equal-weighted mean over pairs. Report leave-one-held-device-out sensitivity by dropping the four pairs containing that device, retaining the same training data. A separate decimal calculation should check the regression and selection, including near-ties. Flag any disagreement without silently changing the locked result.

Individual readings are not confidence intervals. As diagnostics only, drop cases whose recorded frequency gap relative to the smaller value is at most 0.1% or 1% and rescore the retained choices. These thresholds are not instrument-error estimates. The small held-out device set, shared measurements, single readings, systematic file order and unknown lot dependencies prohibit treating the 3,400 contrasts as independent replications or extrapolating to a manufacturing population.
