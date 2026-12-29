# Checks with other researchers’ measurements

**[Choosing two operating points to test](shortlist/)** uses new settings on external ring oscillators. The residual rule helped once, hurt nine times and tied Ridge 330 times on the reference panel. Omitting one of the 17 supply levels reversed the comparison. [Published choices](shortlist/forecast.md) · [Exact replay](shortlist/check.py).

**[Choosing four calibration settings](anchors/)** uses separate operating levels and current measurements on the same ten external oscillators as the earlier frequency study. Across 2,040 paired choices, training on decision loss led to higher test cost than training on prediction error. A single pair accounts for every change between those two policies.

A [separate SKY130A study](skygrid/) uses external software reports. It evaluates fixed two-attempt strategy choices on a different design. Those results are excluded from the measurement studies on this page.

**[A held-out measurement on 25 other FPGAs](thermal/README.md)** checks whether a correction trained on a separate 25 boards can predict the slower of two repeated positions at 55 °C. Mean decision loss fell by about 0.97 ppm. Three of four other target temperatures moved in the opposite direction. All four configurations come from a published experiment, separate from our hardware.

**These are external records.** None of these projects measured a Silicon Verdict design. The results do not enter a project forecast, the competition, or the learner for paired die measurements. They illustrate how to test a decision rule and how a readout can mislead it.

**[Ordering ten external oscillators](darus/README.md)** uses the V1 files of Tim Strobel's [DaRUS data](https://doi.org/10.18419/DARUS-5866), CC BY 4.0. Five devices were reserved for held-out ordering after calibration. The 3,400 primary comparisons share those five devices. The simplest central forecast was sensitive to one particular pair.

**[USB power on other FPGA boards](power.md)** is a separate historical check. It replays 253 pair decisions with complete supplier groups held out. Reproducing the raw calculation needs a pinned external spreadsheet. The two earlier studies below use included data.

Run `python3 external/calibration.py` from the repository root. It uses the standard library, checksums the two included numerical recordings and reproduces [the results](results.json) from the [published analysis plan](https://github.com/nazeeh111/Silicon-Verdict/commit/56f25b214239db5050af358cf7af7d1a07469e07). Run `python3 external/calibration.py --verify-source` with GitHub CLI to verify three original ASICONE files by immutable revision and digest. For an existing download use `--source DIRECTORY`. Neither option executes upstream software.

## JNW-TEMP chamber sweep

[Tiny Tapeout SKY 25a project 258](https://tinytapeout.com/chips/ttsky25a/tt_um_jnw_wulffern) includes two student temperature sensors. [Carsten Wulff and the JNW-TEMP contributors](https://github.com/wulffern/jnw-tt-2025/tree/821dde1e07d8d2c4fd8d62f4a36d777d13c148b4/meas) provide the [chamber trace](jnw/2026-08-03_chamber_trace.csv) and [summary](jnw/2026-08-03_chamber_summary.csv). Both files are unmodified, distributed under the [upstream Apache 2.0 license](https://github.com/wulffern/jnw-tt-2025/blob/821dde1e07d8d2c4fd8d62f4a36d777d13c148b4/LICENSE) with [license text here](../LICENSE). All 14 requested temperatures occur in the 7,403 active rows. The trace also contains two chamber-off rows. We use the published dwell summaries as the units of analysis. This does not independently establish the dwell reduction or absolute thermometry.

We fit rate to reported reference temperature at 5, 20, 35, 50 and 70 °C setpoints. Each model selects the channel minimizing leave-one-training-condition-out mean absolute error. Nine other temperatures test the predictions. Rates are normalized within each training fold. The reference readings differ slightly from the setpoints.

| Calibration | GR06 | GR07 | Equal-weight mean of both predictions | Selected sensor | Excess over the better sensor per condition |
|---|---:|---:|---:|---|---:|
| Affine | 0.647 | 0.775 | 0.562 | GR07 | 0.247 |
| Quadratic | 0.145 | 0.665 | 0.377 | GR06 | 0.003 |

All errors are mean absolute differences in °C. For the selected affine calibration, omitting one of the nine test conditions yields a range of 0.743–0.849 °C. For the selected quadratic calibration it yields 0.137–0.158 °C. This describes one published sweep. The affine selector chose GR07 despite GR06 performing better on the withheld conditions. A selector’s own calibration can reverse the decision. Repeated readings cannot replace independent devices, and temperature accuracy does not establish arithmetic timing.

## ASICONE readback

[Ckristian Duran and contributors’ IHP SG13G2 measurements](https://github.com/ckdur/asicone_sg13g2/tree/4e61b8615d57dcd5026343e0f022a0949b020b3a/report/data/ro_20261029) include the UART record and simulation outputs. [Numerical observations](pad-counts.json) retain one-second pad counts and the selected model predictions. The repository does not bundle upstream scripts or the original log. See their [source license](https://github.com/ckdur/asicone_sg13g2/blob/4e61b8615d57dcd5026343e0f022a0949b020b3a/LICENSE).

| Oscillator | Nominal extracted pad Hz | Recorded pad Hz alone | Joint median pad Hz, five gates | Alone divided by extracted |
|---|---:|---:|---:|---:|
| RO13 | 5,900,330 | 4,109,617 | 3,924,369 | 0.697 |
| RO101 | 866,591 | 4,225,899 | 4,236,301 | 4.876 |

The parser checks the 50 MHz gate arithmetic and the recorded factor of 32, including disabled outputs. All requested active blocks in this first sequence returned counts. The log includes a boot failure after the test marker, which we retain as a warning. The authors’ [measurement report](https://github.com/ckdur/asicone_sg13g2/blob/4e61b8615d57dcd5026343e0f022a0949b020b3a/report/07-ring-oscillator-measurement.md) discusses anomalous RO101 behavior. A pad-rate order change here cannot identify a fundamental oscillation mode, an implementation speedup or even the intended internal path. The measurements are at room temperature and simulations at 27 °C. Simultaneous activation changed the RO13 pad rate by −4.51% relative to its single dedicated gate. These five readings share the setup. Their spread is not a process distribution.

The useful operational lesson is to preserve off-state tests, independent edge counts, the raw record and any reset failure alongside a summary frequency. A suspicious monitor can invalidate an apparent result even when the arithmetic is exact.
