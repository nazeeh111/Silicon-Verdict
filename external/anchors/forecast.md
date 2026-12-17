# Predictions before evaluation

[Plan and code](https://github.com/nazeeh111/Silicon-Verdict/commit/91c8263723a746ac1a8f5cb766e4b0820ca828a9) · [Collection run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49979014597) · [Input receipts](records/collect-receipt.json) · [Training costs](records/objectives.csv) · [Issued choices](records/choices.csv)

**Only one device pair can change the primary result.** The calibration rules Decision and Fit disagree at 14 settings. Each time Decision chooses 07 and Fit chooses 09. The remaining 2,026 choices match. Removing either device makes the primary methods tie on every remaining pair, whatever the target readings turn out to be. Those same devices accounted for all 110 central-reading mistakes on another set of settings in the [earlier frequency study](../darus/). This is a limitation known before evaluation. We keep the allocated sample, objective and rules unchanged.

The [first run](records/collect-run.json) checked all ten complete file identities. Device 03 flagged all 231 requested development rows. It contributes zero usable responses and remains in [the table](records/fit.csv). Devices 01, 02, 04 and 05 supplied 924 eligible readings. All 135 requested calibration rows on devices 06 through 10 were usable. The subsequent 1,020 target rows on these five devices do not appear here.

| Objective | Chosen indices in the registered grid | Number of minimizers |
|---|---|---:|
| Minimum decision loss | 5, 12, 13, 22 | 1 |
| Minimum spread error | 5, 12, 13, 24 | 1 |
| Minimum squared distance | 4, 13, 15, 22 | 1 |

Each main policy needs four readings per evaluation device, and all policies together use seven distinct indices. The measurement archive contains every setting. We extracted 27 calibration rows per evaluation device to make the comparisons checkable. No time or money was actually saved. The [forecast ledger](records/issue.json) contains the complete choice digest. A second 90-digit calculation verified all 2,600 training alternatives and all 12,240 rule-by-pair choices from the released tables. Run `python3 -m external.anchors.independent --issue-only` at this revision.

**Attribution.** Selected and transformed excerpts from Tim Strobel, [Ring Oscillator Characterization under Supply Voltage and Body Bias Variation in 22nm FDSOI Technology, DaRUS V1](https://doi.org/10.18419/DARUS-5866) (2026), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Table labels use hundredths. Masked currents and frequencies are empty. All ten devices are external to Silicon Verdict. These rows do not establish circuit performance or authorize fabrication.
