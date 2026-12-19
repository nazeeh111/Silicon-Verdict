# Predictions before routing the 24 new tasks

The [protocol](protocol.md), [roster](roster.json), [999 input records](screening.json) and [all predictions](predictions.json) define this transfer benchmark. The decisions below are frozen before obtaining any routed IHP outcome for these 24 tasks. They concern modeled performance. There are no board observations, foundry results or measured power estimates.

The mapped and fitted selectors already agree on **all twelve reference tasks**. They cannot differ in reference-arm selection loss if the experiment completes. They diverge only for stress task sub-51 and remainder task addsub-39. Preserve this outcome. Changing the task distribution, metric or selection rule to get a less similar comparison would spoil the prospective test.

## Calibration

The 14 prior tasks yielded 159 distinct programs and 318 orientations. Of these, 292 passed the registered engineering checks. Twenty-six had antenna flags. All supplied complete numerical reports. The fit follows the numerical protocol and retains the flags. This is a diagnostic transfer experiment with a partly flagged calibration set. The [antenna follow-up](diode.md) cannot revise any choice. See also the [hold repair](repair.md) and [runtime change](runtime.md).

Leave-one-width-out validation selected a ridge penalty of $1/4096$. Out-of-fold choice regret averaged 0.01495% at that penalty versus 0.59057% for the uncorrected product. These are values used to choose the penalty. They cannot establish a prospective gain. The fitted corrections apply to mapped area, period, depth and inverse FPGA frequency in that order. [Two independent calculations](recount.py) agree on all folds and decisions. Both calculations use the same evidence.

There were 233 of 613 distinct pairs with opposing strict preferences in the reference sample, 147 of 364 in the stress group and 103 of 321 in the remaining group. A pair may have more than one disagreement. The table counts it once. Mapped uses ideal-wire cell area times worst required setup period. Fitted adds the learned correction in relative cost units. The neural proposal is always available. Its graph and the choices for all 19 policies are in the prediction file.

| Task | Arm | Opposing pairs | Mapped | Fitted |
|---|---|---:|---|---|
| add-17 | reference | 16 / 36 | stagger | stagger |
| add-33 | reference | 20 / 55 | random | random |
| addsub-23 | reference | 19 / 45 | skip8 | skip8 |
| addsub-55 | reference | 28 / 66 | skip8 | skip8 |
| cin-21 | reference | 15 / 45 | skip8 | skip8 |
| cin-37 | reference | 18 / 55 | skip8 | skip8 |
| fir3-18 | reference | 23 / 45 | default | default |
| fir3-26 | reference | 14 / 45 | default | default |
| fir5-14 | reference | 22 / 45 | default | default |
| fir5-38 | reference | 16 / 55 | default | default |
| sub-35 | reference | 20 / 55 | skip8 | skip8 |
| sub-67 | reference | 22 / 66 | skip8 | skip8 |
| add-65 | stress | 27 / 66 | skip8 | skip8 |
| addsub-71 | stress | 25 / 66 | ks | ks |
| cin-69 | stress | 25 / 66 | skip8 | skip8 |
| fir3-34 | stress | 22 / 45 | default | default |
| fir5-30 | stress | 23 / 55 | default | default |
| sub-51 | stress | 25 / 66 | skip8 | ks |
| add-49 | remainder | 23 / 66 | random | random |
| addsub-39 | remainder | 14 / 55 | skip8 | ks |
| cin-53 | remainder | 20 / 55 | skip8 | skip8 |
| fir3-10 | remainder | 11 / 55 | default | default |
| fir5-22 | remainder | 16 / 45 | default | default |
| sub-19 | remainder | 19 / 45 | stagger | stagger |

## Historical question

On [cin-32](https://github.com/nazeeh111/Silicon-Verdict/tree/4c7a98eb699a14d0936fbfbd6f5f5ea494ae0e3f), the upstream neural winner used 8,237.376 µm² versus 8,242.8192 µm² for direct synthesis in both orientations. Its 0.06604% saving did not yield the required lead. Three distinct programs used less area. Linear used 8,182.944 µm² and both the source depth construction and skip2 used 8,197.4592 µm². All 22 layouts passed the registered checks. The worst same-layout area–period product was 66,928.66 µm²·ns for neural versus 37,830.67 for skip8. Neural incurred 76.92% regret under that objective. This selected transfer case cannot estimate the prevalence of model success in arbitrary circuits.

## Check the prediction commitment

The decompressed [input file](inputs.json.z) uses zlib and has SHA-256 `57de171f36b0000bbcaca9ce5aedbee982b7b4628905a84954c90cecdb5e926b`. The canonical prediction file has SHA-256 `de6b6fe4767a60c4037536956075e2250ba77784140b7f9361f137ec60a1292c`. The full verification needs the source repository's main lineage. Fetches acquire the individual archived reports. Omit the last command for a compact offline replay.

```sh
python3 -B -m benchmark.trace.issue
python3 -B -m benchmark.trace.seal
python3 -B -m benchmark.trace.preflight --fetch
```
