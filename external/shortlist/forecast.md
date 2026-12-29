# Frozen choices before extracting held target responses

[Plan](https://github.com/nazeeh111/Silicon-Verdict/commit/e2c5f5154428b77d6db3142807b19b65913a526c) · [Locked source](https://github.com/nazeeh111/Silicon-Verdict/commit/00c22a801d76d8ed1b407cf7c650e81159c3c54d) · [Collection run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52513687586) · [Receipt](records/collection.json) · [Menu definitions](records/menus.csv) · [Predictions](records/predictions.csv) · [All choices](records/choices.csv)

**The residual rule changes 180 of 340 two-setting choices in the reference panel and 181 of 340 in the disagreement panel.** A different choice need not incur a different cost. For instance, if the shared member of two pairs is actually best, both pairs win. The primary comparison remains the mean of residual-pair loss minus Ridge-pair loss on the reference panel. A negative sign favors the residual rule. We make no directional claim at this stage.

## What the learner saw

For the development files, 01, 02, 04 and 05 each supplied 1,364 usable responses. All 1,364 requests for device 03 were flagged. Its rows are retained without those response values. Each of devices 06 through 10 supplied only the four calibration responses to the selector. No target responses from these devices are in the [fit table](records/fit.csv). The 6,840 rows contain 5,476 usable readings. We keep all 136 menus, and every issued decision for the five held devices. The 544 selected settings per held device are disjoint from calibration and both earlier studies.

The collection job checked all ten file identities and every grid label. It printed the attributed numerical table, a SHA-256 checksum and the [choice commitment](records/issue.json). The [run record](records/collect-run.json) identifies the source. The tracked extract was recovered from consecutively numbered records in that public log, retaining the CSV header and LF line endings. Both the table and the collection receipt reproduce the published digests. A local issue regenerated the menu, choice, prediction and issue files exactly.

| Quantity | SHA-256 |
|---|---|
| Collection receipt | `791a4895b42e8fed64a36d3a9904a85a692f58ddc7d8b5b6ee95fca911d70731` |
| Original fit table | `54b129fdf151a0ed09f880b1ece49da44a8efd843cfe06e159c0e9c912233b82` |
| Choice file | `c36cee21e83f3f1f935f13986123850c543d4b84c1fa48a40802261b0178cef6` |
| Forecast summary | `ff029daaf1f986ca16fb60ce4b5ffd0d08093c910d4d3b26766170b1c509a865` |

From the repository root, run `python3 -B -m external.shortlist.experiment issue` to verify the public predictions offline. A separate assessment must reproduce the recorded receipt from the original collection notice, all development and calibration responses, and the issued files before it may select the five target tables. Physical prediction, benchmark admission and fabrication status do not change.

**Source and license.** Tim Strobel (2026), [DaRUS V1, 22 nm FDSOI ring oscillator characterization](https://doi.org/10.18419/DARUS-5866), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The numerical extracts and derived tables here are distributed under that license. We selected settings, encoded coordinates in hundredths, masked flags, omitted jitter and derived choices and scores. No endorsement is implied. This is a historical reanalysis of external hardware, with familiar devices and newly selected labels. The raw recordings were already public.
