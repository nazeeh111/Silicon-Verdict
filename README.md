# Silicon Verdict

**Which equivalent circuit would you fabricate, and what would you lose if you picked the wrong one?**

Silicon Verdict is an open arithmetic and DSP benchmark, an iCEBreaker prototype and a paired IHP test macro. It freezes predictions before evaluating a later stage. It keeps model estimates, simulated interfaces, programmed boards and manufactured chips in separate evidence records.

**Pre-silicon pilot.** No chip has been submitted or fabricated. No board has been tested. The public challenge accepts entries for reproducible evaluation. Physical selection depends on signoff, funding, equipment and explicit approval.

[Enter SV Open 01](benchmark/README.md) · [Read the paper](output/pdf/silicon-verdict.pdf) · [Inspect the evidence](data/) · [Replicate a result](docs/replicate.md)

## What changed the choice?

For the two-tap filter `(3a + 5b) mod 256`, Split had a shallower generic gate graph than Direct. With fixed iCE40 pins the routed estimate favored Direct by 0.477 ns. [All seeds](data/train.csv) and [pairwise deltas](data/pairs.csv) are public.

| Pilot comparison | Strict order | Ties | Reversals |
|---|---:|---:|---:|
| Unit-delay simulation vs mapped depth | 81 | 87 | 23 |
| Unit-delay simulation vs FPGA routing estimate | 128 | 40 | 49 |
| Mapped depth vs FPGA routing estimate | 103 | 65 | 39 |

The eight tasks share seven recipes. The 168 pairs overlap. The reference sample and the deliberate disagreement search have [different denominators](data/summary.json). These comparisons cannot establish how often fabrication reverses a ranking.

The first residual model chose the wrong circuit on one of two withheld functions. Its mean excess period was **12.32%**, while direct synthesis chose the best median both times. See the [prediction commit](https://github.com/nazeeh111/Silicon-Verdict/commit/931d224384d97a0623743351ab230df3c34ac538), [scored decisions](data/regret.csv) and [second test protocol](docs/transfer.md). The first freeze was local, and publication came later.

## Reproduce

Clone this repository and open [docs/index.html](docs/index.html) in a browser for an offline explorer. The first four commands use only Python 3.12+ and checked-in data.

```sh
python3 scripts/report.py
python3 fpga/build.py --verify
python3 benchmark/entry.py benchmark/example/entry.json
python3 characterization/compare.py
```

The first command writes results in `build/report/`. The second checks the bitstream, timing summaries and 19 simulated UART replies. The example enumerates 65,536 input pairs. The last command audits 112 mapped proofs and 672 modeled timing cases.

For a fresh tool run, use OSS CAD Suite 2026-10-25 on PATH. On Linux x86-64 the pinned download helper is `bash scripts/ci-toolchain.sh`. The complete public [clean build workflow](.github/workflows/reproduce.yml) records the commands.

```sh
python3 test/verify.py --full
python3 scripts/screen.py train
python3 scripts/choice.py
python3 scripts/screen.py test
python3 scripts/report.py --data build/screen/data
python3 fpga/build.py
```

The first command checks 65,556 trials, a deliberate counter fault, a bounded protocol proof and a generic gate simulation. Replays reproduce a disclosed holdout. Use new designs and a new recorded freeze for a prospective experiment.

## The experiment

| Component | Inspect or run |
|---|---|
| Candidate generator | [Recipes and provenance](cases/provenance.md) · [Generator](scripts/designs.py) · [Model interchange](benchmark/propose.py) |
| Experiment design | [Pilot protocol](docs/study.md) · [Prior work](docs/literature.md) · [Inference](docs/inference.md) |
| ASIC | [RTL](src/project.v) · [Pins and transaction](docs/info.md) · [IHP mapping](data/asic/map.json) · [Physical design study](characterization/physical.md) |
| Hardware prototype | [FPGA demonstration](fpga/README.md) · [Build record](fpga/evidence/summary.json) |
| Measurement | [MicroPython firmware](firmware/sv_board.py) · [Raw traces and replay](bench/README.md) · [Separate phase experiment](bench/phase.md) |
| Model correction | [Interval-aware fitting and unseen-design evaluation](docs/learning.md) |
| Execution | [Fabrication and Virginia Tech facilities](characterization/access-and-cost.md) · [IHP workflow](.github/workflows/gds.yaml) |
| Paper | [LaTeX and source package](paper/README.md) |

Two independent launch and capture banks per recipe allow paired observations. Repeating the source does not force the same mapped topology. The experimental placement study exchanges the locations of the same realized banks. It does not replace foundry checks.

## Contribute

Send one small graph and forecast by [pull request](benchmark/README.md), or report an independent [replication](docs/replicate.md). Submissions are data only. The [standings](benchmark/standings.csv) have no sample entries. A second build by the maintainers does not count as independent adoption.

[Apache-2.0](LICENSE) · [Third-party provenance](NOTICE) · [Contributing](CONTRIBUTING.md)
