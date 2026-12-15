# Can a correction learned on other boards replace a temperature measurement?

A 25 °C reading from the same board carries most of the information in this experiment. A correction from 25 other devices helped on average at the primary 55 °C endpoint. It made 232 previously correct choices wrong and increased mean loss at three of the four diagnostic temperatures. This is a retrospective test of a fixed rule on previously published **external FPGA measurements**. All five targets are reported. The data do not measure our proposed chip, an arithmetic implementation, or the effect of AI on manufactured performance.

## Timeline

1. We [fixed the experiment](https://github.com/nazeeh111/Silicon-Verdict/commit/4b13250930a29659152ce2ed6a66729f7dbf9eea) and checked the [shape of each dataset](frame.json) without reading counter selections. The four configurations share 50 Artix-7 boards. The placement metadata do not align with the measured columns in all cases. Only the measured axis enters the decision.
2. We [specified the exact calculation](https://github.com/nazeeh111/Silicon-Verdict/commit/172455cc94f4feff55f8eaec1e7110f703624113) and ran an [issuance job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49415754891) that read 116,513,600 eligible counter values. We [published the forecasts](https://github.com/nazeeh111/Silicon-Verdict/commit/c8e53f0dedbffb1005970252c63d4bcd95122c60) as twenty signed-choice digests.
3. A [separate assessment](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49419656492) rebuilt the identical commitment before reading 83,224,000 held-out outcomes. No zero or maximum uint32 value was found in either group. We retain [the anonymous totals](assessment.json) with board as the resampling unit. Publication of the underlying dataset predates this split. It was possible for others to see those measurements.

## Matched decision

Two disjoint pairs of oscillator positions make a quartet. Score each pair by its slower member, using the median of 101 readings at a common gate interval. The goal is to select the larger minimum count. The loss for choosing incorrectly is the excess period relative to the better pair. The [protocol](plan.md) and [numerical conventions](details.md) give the ordering, weights and comparisons. For each receiver, the four configuration means receive equal weight regardless of the number of quartets. Each receiver receives one vote. The counts below refer to choices. The regrets are weighted means. Units of ppm equal 10,000 times a percent.

| Information used to predict 55 °C | Wrong of 41,200 | Strict reversals / strict comparisons | Mean excess period, ppm |
|---|---:|---:|---:|
| Always choose A | 20,334 | 20,334 / 41,180 | 4,840.205 |
| Donor target median at each position | 14,695 | 14,677 / 41,155 | 2,640.924 |
| Local 25 °C | 839 | 835 / 41,174 | 9.963 |
| Local 25 °C × median donor ratio | 795 | 795 / 41,180 | 8.993 |
| Extra information from local 45 °C | 447 | 443 / 41,166 | 3.050 |

The correction changes 514 decisions, fixing 276 and breaking 232. The remaining six changes concern equal outcomes. Of the 25 receivers, 17 improve and eight worsen. The scaled minus local mean is −0.969 ppm, with a paired receiver bootstrap range of −1.575 to −0.372 ppm. Omitting each receiver in turn gives −1.067 to −0.847 ppm. The LEFT-UPPER configuration goes in the other direction. The local 45 °C control has smaller loss on all 25 receivers and requires another measurement condition.

| Target, °C | Wrong local / scaled | Local ppm | Scaled ppm | Paired difference, ppm | 95% resampling range, ppm |
|---:|---:|---:|---:|---:|---:|
| 5 | 575 / 561 | 4.872 | 4.791 | −0.081 | −0.666 to +0.495 |
| 15 | 440 / 462 | 2.950 | 3.076 | +0.127 | −0.157 to +0.425 |
| 35 | 446 / 451 | 2.766 | 3.138 | +0.372 | +0.103 to +0.637 |
| 45 | 611 / 617 | 5.226 | 5.501 | +0.275 | −0.223 to +0.800 |
| **55** | **839 / 795** | **9.963** | **8.993** | **−0.969** | **−1.575 to −0.372** |

The differences above are computed before display rounding. These ranges keep the donor set and configurations fixed. They do not cover training selection, metrology error, thermal gradients or simultaneous inference across temperatures. A count ratio on these boards cannot establish the time resolution of a new circuit. The 41,200 choices per target reuse the same 25 test devices. The optimizer learns per-position temperature response on a fixed design. A test of transfer to unseen arithmetic functions and chips is still required.

## Reproduction

Use Python 3.12 or later. The offline commands validate the complete commitments, all grouped counts, means, leave-one-out limits and 20,000 whole-board bootstrap draws. Pass `--raw` to read the three immutable workflow trees as well or `--fetch` to retrieve them.

~~~sh
python3 -m external.thermal.receipt
python3 -m unittest external.thermal.test_thermal -v
~~~

For a full replay, use NumPy 2.2.6 and h5py 3.14.0. The synthetic exercise uses artificial records with the same dimensions and a known 25% error. The next commands download about 344 MB of [published files](catalog.json), validate the complete inputs and recompute the locked estimates and assessment. Without `--save` they print hashes without publishing or storing any individual observations. Compare each against the file of the same name.

~~~sh
python3 -m external.thermal.fixture
python3 -m external.thermal.issue --fetch
python3 -m external.thermal.analysis
shasum -a 256 external/thermal/issue.json external/thermal/assessment.json
~~~

Source credited to R. Hesselbarth, F. Wilde, C. Gu and N. Hanley, [HOST 2018, pp. 126–133](https://doi.org/10.1109/HST.2018.8383900), and the [Fraunhofer AISEC release](https://github.com/Fraunhofer-AISEC/fpga-ro-data/tree/f7ce26a1dcfef59c052a095cb33474853236dee6/2018_fpga_ro_frequency). The authors supplied their own measurements. They have no role in running this experiment. The platform does not redistribute their raw files or board identifiers.

The [second reader](independent.py) uses the full matrix of integer cross-products to find each calibration ratio by rank. It reconstructs all twenty commitment digests and 500 anonymous layout and temperature records from the four source files. Its offline mode checks all 525 method, board and temperature averages, changes and omission limits directly from the released totals.

~~~sh
python3 -m external.thermal.independent
python3 -m external.thermal.independent --fetch
~~~
