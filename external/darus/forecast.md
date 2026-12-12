# Forecast before parsing the evaluation frequencies

The [fixed plan](https://github.com/nazeeh111/Silicon-Verdict/commit/985ecd17c6a44384afa769ac1003f208085fc2a8) preceded the [development job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49016478529). Its [original outputs](https://github.com/nazeeh111/Silicon-Verdict/tree/e78012c0e4f5371e8cca30e262389d18a4e1990c) and [receipt](data/fit-receipt.json) are fixed.

All ten files matched their published MD5 values and each contained 680,000 distinct setting labels. All 359 requested rows in DUT 03 had nonempty status flags. The prespecified filter retained none of that device's readings. No replacement was used. This left four donors, 01, 02, 04 and 05, for all 354 targets. All five central and auxiliary frequencies were available for each of DUTs 06–10. The [table](data/forecasts.csv) holds 1,770 predictions per rule. The [lock](data/lock.json) has SHA-256 `dc15d0295c8882f211c8621e83d4d883f47f6a0376224555e2deb2facbe8b757`. The local replay regenerated the forecast bytes from the [eligible training data and anchors](data/fit.csv).

As described in the protocol, the full original public files were transferred to the runner to verify checksums. Evaluation frequencies were outside the fitting and display filter. No scores or hardware claims accompany this historical prediction file.

Source for the measured-frequency extract and all derived tables in this directory is [Tim Strobel, DaRUS V1, 2026](https://doi.org/10.18419/DARUS-5866), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The project selected a subset, converted setting labels to integers, masked unavailable values and fitted the stated model. No endorsement is implied.
