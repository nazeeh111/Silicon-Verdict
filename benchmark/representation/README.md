# Will a correction change a decision?

The [preparation plan](plan.md) and [first freeze](https://github.com/nazeeh111/Silicon-Verdict/commit/bc22d2a19210d035d9024809973443dbc499282b) describe the 32 new filters, five programs per filter and two samples. The [preparation run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49788563171) produced [483 archived records](https://github.com/nazeeh111/Silicon-Verdict/tree/d118b3bb130ce83f20fdcfbecb63fe28774db3a5/audit/representation/records). All FPGA numbers are routing estimates for iCE40. All IHP numbers are software estimates. No board or chip was measured.

## Decision recorded before any ASIC placement

The [issued predictions](records/forecast.json) already resolve one part of the question. The estimator trained on 480 older implementations picks **the same program as Ideal on all 32 functions**. A strict improvement on a complete cohort is therefore impossible, regardless of the routed periods. The two rules must have exactly equal paired loss on any common set of eligible functions, including any complete-case diagnostic. This does not establish equality of the delay predictions themselves. We keep the estimator, primary endpoint and all choices fixed.

| Choice under both rules | Signed | Split | Direct | Binary | Fold |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference sample | 6 | 3 | 0 | 1 | 14 |
| Stress sample | 5 | 1 | 1 | 0 | 1 |

Whether any of those choices is good and how often the order changes across serializations still requires the actual routed panel. All four serializations must have separate proof records. Each orientation must pass the extraction, geometry, endpoint, proof and timing checks. Each failed stage stays identifiable. Never fill a missing result from an equivalent program or another seed.

## Reproduce the two freezes

From a clean checkout with Git and Python 3.12, run the following from the repository root. Only the last line fetches an additional public Git object. For offline use with the full bundle, substitute `--raw` for `--fetch`.

```sh
python3 benchmark/representation/lock.py
python3 benchmark/representation/route_lock.py
python3 benchmark/representation/frame.py --exhaustive
python3 benchmark/representation/test_frame.py -v
python3 benchmark/representation/test_scoreboard.py -v
python3 benchmark/representation/fixture.py verify
python3 benchmark/representation/evidence.py map --fetch
```

The [second lock](routing-inputs.json) binds the original choice table, the job registration, map, receipt and scoring code. The score counts paired decisions on tasks. Changing a single electrical flag can withhold an entire cohort. The tests cover that case, the strict 50 ps separation boundary, adverse transfer to the right and ties. The embedded metadata retain an explicit fabrication hold.
