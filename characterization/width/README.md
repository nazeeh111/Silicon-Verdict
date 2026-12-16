# A matched width check on the typical corner

The [first experiment](../words/) left two threshold brackets touching at 1,700 ps. After inspecting that result, we [froze this follow-up](https://github.com/nazeeh111/Silicon-Verdict/commit/eaa899379f14789252162f508ad5b9406ec3e897). It asks whether the same four lanes distinguish Binary from Skew on either side of that spacing, under two pulse shapes.

**At both new primary spacings, 1,670 and 1,730 ps, each shape produced the same result.** Both Binary copies captured 28 and both Skew copies captured 12. Every copy got the low two bits right. The two widths coincide at the previous 1,700 ps point, so that waveform counts once.

[Prediction and exclusions](plan.md) · [22 new circuit inputs](inputs.json) · [Receipts](records/receipts.json) · [Results](records/result.json)

## Separate the source from the delivered clock

Compare two external high times on both final pulses, 850 ps fixed and half of the requested period capped at 1,000 ps. At fixed rising-edge spacing this also changes low time. The largest difference in the **delivered** rising-edge interval across the matched non-guard levels was 11.750 ps. It occurred at 1,575 ps. This is a waveform response. The separate 10 ps admission test compares two solver settings at the **same** source condition.

| External spacing (ps) | Half policy high (ps) | Fixed high (ps) | Lanes 10–13 under either policy |
|---:|---:|---:|:---|
| 1,575 | 787.5 | 850 | 30, 12, 4, 30 |
| 1,640 | 820 | 850 | 28, 12, 12, 28 |
| 1,670 | 835 | 850 | 28, 12, 12, 28 |
| 1,700 | 850 | 850 | 28, 12, 12, 28 |
| 1,730 | 865 | 850 | 28, 12, 12, 28 |
| 1,760 | 880 | 850 | 28, 12, 12, 28 |
| 1,825 | 912.5 | 850 | 28, 28, 28, 28 |
| 5,000 guard | 1,000 | 850 | 28, 28, 28, 28 |

We reused three points and the earlier half-policy guard. Eleven new source conditions each ran at two numerical settings. The old guard has the earlier, coarser setting only. Both guards require every bit correct. Guards never enter the threshold brackets. Missing points, uncontrolled reads and nonmonotone lanes would withhold the interval.

## What the separation permits

The full-byte observations on each arm bracket both Binary lanes between 1,575 and 1,640 ps and both Skew lanes between 1,760 and 1,825 ps. Under a monotone pass threshold the Skew minus Binary difference lies between 120 and 250 ps for either neighboring pair. Allowing opposing 25 ps shifts **per separation** leaves an open interval from 1,665 to 1,735 ps. It is 70 ps wide. Independent error allowances on individual clock edges would require a different calculation.

The result concerns byte pass or failure only. It does not establish which wrong byte appears between samples. The interval is a sensitivity calculation within one historical hybrid transistor simulation. No physical timing accuracy, confidence level, yield or achieved clock rate follows.

## Rebuild

```sh
python3 -B -m characterization.width.audit
python3 -B -m characterization.width.audit --fetch
python3 -B -m unittest characterization.width.test_width
```

Use a full checkout. Omit `--fetch` for compact checks or replace it with `--raw` for an offline checkout with the relevant evidence branches. The [independent Linux restore](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49742273964) and macOS sample replay returned the same result digest, `2b7755fed95e391fa080771512f4fdc435285cf93565877d9f53e2e06d73e917`.
