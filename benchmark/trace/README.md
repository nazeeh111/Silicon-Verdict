# Trace-RTL carry graphs in Silicon Verdict

The [later sparse release](../sparse/execution.md) has its own arithmetic and [held-out logic study](../sparse/orbits/). The carry results here use the earlier prefix model.

[Explore the rankings](https://nazeeh111.github.io/Silicon-Verdict/carry/) · [Read the results](results.md) · [Check the frozen choices](forecast.md) · [See all 24 target runs](targets.json) · [Rebuild from the raw reports](preflight.py)

The fitted rule tied the baseline on all 12 reference decisions. The 32-bit neural proposal lost its earlier unique area lead in the new flow. All observations are computational.

The public [Trace-RTL-1B release](https://github.com/nazeeh111/Trace-RTL-1B/tree/4b6f5437986e57ada72abc386c2e08776866a7ef) includes an arithmetic pilot. Its [model card](https://github.com/nazeeh111/Trace-RTL-1B/blob/4b6f5437986e57ada72abc386c2e08776866a7ef/MODEL.md) describes five small networks, each with 17 features, 24 hidden units and two outputs. The network weights and biases total **2,410 parameters**. There are 36 additional ridge coefficients. No billion-parameter model or language tokenizer participates in this calculation.

[Original MIT notice](upstream/LICENSE) · [Source and weight hashes](upstream/inputs.json) · [Portable evaluator](model.py) · [Replay result](receipt.json)

## Check the Verilog and score offline

[Download the small kit](../../output/replication/silicon-verdict-carry.zip) or use this checkout. The [verification guide](bitproof.md) explains the independent decision diagram check, the 2,048 small-width examples and all 261 fault witnesses. The text of each program comes from the explorer download and is checked against the forecasts. The optional Icarus test checks the original and changed program on every witness. This covers the two-state combinational sources. The mapped and routed SAT checks are separate.

## Reconstruct the model choices

From the repository root, run these commands with Python 3.12 or newer. NumPy and network access are unnecessary for this replay.

```sh
python3 -B -m benchmark.trace.model
python3 -B -m unittest -v benchmark.trace.test_model
```

The evaluator loads only little-endian binary64 arrays after checking the entire NPZ and its expected names and shapes. It reproduces the ordered carry search, feature extraction, tanh ensemble, ridge prediction, deterministic tie handling and original RTL serialization. It compares decisions directly with both frozen job lists. The outputs match all 154 primary choices and 84 additional controls. Duplicate Verilog programs count once in each source ledger. The replay recovers 161 training, 145 test and 30 additional RTL hashes. These are checks of inference and program identity. The upstream training process, Nangate45 timing and external claims about improvement have not been rerun by this check.

The upstream guarded optimizer accepts a particular set of generated circuits under specified Nangate45 conditions. This study evaluates the **proposed graphs** in another flow. It does not relax the upstream optimizer's contract. A transfer to an extra operation or a previously unused width is our own extension. The [candidate study](../cutmap/plan.md) involving CPU cuts is separate, with different inputs and weights.

## Development fixtures

The manual `trace-pilot` stage of [the clean build](../../.github/workflows/reproduce.yml) uses three development cases. They are a 20-bit direct sum, a 68-bit conditional add/subtract with fixed prefix strides, and a 20-bit two-tap filter with a Codex-assisted sparse carry scheme. All three widths already occur in the training set. Exclude these fixtures from transfer estimates.

Run `bash benchmark/trace/run.sh pilot` on Linux with the repository's pinned OSS CAD tools and Docker. The host simulates both combinational RTL and a serial shift and capture fixture, proves arithmetic with a deliberate one-bit failure, and runs three independent placement seeds for an iCE40 UP5K timing estimate. The serial pins are a comparison fixture only. There is no bitstream upload or claim of a validated board.

The separate container uses the existing SV4 Yosys, OpenROAD, OpenRCX and OpenSTA tools and five-metal PDK. It places private launch and capture registers on each datapath. The two orientations mirror the data pins. Setup and hold use three corner libraries and one extracted RC model. Reports include antenna, routing markers, annotation coverage, path counts, cell area and negative controls. These are isolated registered blocks for comparison and have no approval for fabrication.
