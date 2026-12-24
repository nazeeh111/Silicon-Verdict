# Inference environment log

[Run 51627290961](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51627290961) at [310f78e5](https://github.com/nazeeh111/Silicon-Verdict/commit/310f78e5c56004a2319b73b6e486e33c4de25f98) passed the five independent tests and checked all 38 shard digests. Importing `safetensors.torch` then raised `ModuleNotFoundError` for `packaging` on the fresh Python 3.12.16 runner. No policy ran and no proposals were archived. The repair pins `packaging==25.0` and verifies the imports before fetching the large files.

[The first valid run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51627748576) and [the independent build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51628002760) both used [8205a479](https://github.com/nazeeh111/Silicon-Verdict/commit/8205a479f5c0ebfa7218c547a0a338db6c728ac8), Python 3.12.16, PyTorch 2.9.1+cpu, NumPy 2.5.5, safetensors 0.6.2 and one thread. One runner reported AMD EPYC 7763 and one Intel Xeon 6975P-C. The first complete archive is [750a62d5](https://github.com/nazeeh111/Silicon-Verdict/tree/750a62d5125c9d0fedd2973f61b63a6928740362). The second is [642cca9e](https://github.com/nazeeh111/Silicon-Verdict/tree/642cca9e9c44803117e0f39e698751cc065cc0b2). Both include all 128 search results. The second is a new clean run by this project. It is not third-party replication.

## What repeated

| Method | Tasks solved, by product count | States scored | Programs returned | Experts visited | First program differed |
| --- | --- | ---: | ---: | ---: | ---: |
| Trained routing | 0, 8, 8, 8 | 2,200 | 94 | 38 | 6 of 24 |
| Base | 0, 8, 8, 8 | 2,268 | 94 | 0 | 8 of 24 |
| Shifted routing | 0, 8, 8, 8 | 2,240 | 90 | 35 | 10 of 24 |
| Compatibility | 8, 8, 8, 8 | 1,952 | 192 | 0 | 8 of 32 |

On paired successes in the first run, the trained search returned a cheaper first program on 6 of 24 tasks against the base, 4 against shifted routing and 24 against compatibility. All remaining paired costs tied. The last comparison omits the eight tasks that only compatibility solved. Cost counts signed ANDs at 10 and XORs at 17. These are search weights.

A common seed, deterministic PyTorch kernels and identical package versions did not guarantee identical instruction lists. Across the runs the ordered costs agreed. For the first programs, four differences reduce to independent instruction order or commutative operands. A further twenty reduce to a permutation of same-phase terms or the operands of an AND. Eight compatibility differences remain under these tests. The evidence cannot isolate the effect of CPU model.

## Replay without downloading weights

```sh
python3 -B -m benchmark.sparse.issue
python3 -B -m benchmark.sparse.lock
python3 -B -m benchmark.sparse.population
python3 -B -m unittest benchmark.sparse.test_program benchmark.sparse.test_issue
```

Use `python3 -B -m benchmark.sparse.issue --raw --fetch` for comparison against both public Git evidence trees. For a fresh CPU run use the existing manual **Independent clean build** stage `process-sparse-issue`. The [runner](infer.sh) fetches and verifies all shards on the disposable worker. Only two JSON files leave it. For a separate local run use Linux x86-64, Python 3.12 and an empty virtual environment. Clone the [source](https://github.com/nazeeh111/Trace-RTL-1B/tree/20b727fbd486f38e4f83fda099e807757b1dd951) into `build/sparse/upstream` at the commit in [the manifest](upstream/release.json) and run `bash benchmark/sparse/infer.sh`. Allow disk space for dependencies and 1,027,378,688 bytes of expert tensors. Separate runs require separate output directories. Compare results with both archived files and retain any discrepancy.
