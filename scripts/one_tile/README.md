# Silicon Verdict on one tile

Two 32-bit adders exchange positions. The timing estimates reverse their order. Change one operand bit, and the selected paths tell a different story. Both inputs can hide a missing capture if you check only the output words.

Open [the interactive experiment](docs/one-tile/index.html) in a browser, or read [the 16-page paper](output/pdf/silicon-verdict.pdf). Both work offline. The archive contains the paper's [LaTeX sources](paper/silicon-verdict-source.tar.gz), a [separate submission worksheet](paper/arxiv-fields.md), the six two-lane RTL variants, their functional FPGA images and the data behind the one-tile comparisons. It covers a subset of [the full project](https://github.com/nazeeh111/Silicon-Verdict).

**All results here are computational.** There are no board or chip measurements in this kit. The estimates come from specific layouts and models. No command below flashes a board, opens a serial port, orders hardware or submits a design.

## Start with the two inputs

First check the downloaded ZIP against the digest posted with the release. Extract the entire archive. From the directory containing this README, use Python 3.12 or newer with the standard library. Use `-IB` to ignore the caller's Python environment and keep the extraction free of bytecode.

~~~sh
python3 -IB run.py --example 253
python3 -IB run.py --example 261
python3 -IB run.py
~~~

Trial 253 starts with 31 low one bits and trial 261 with 32. A is zero and the carry falls. For each trial the two words agree across all five histories. Find the D4 status on the complete and long rows, then compare their extra counts. Even all 27 bytes cannot exclude an extra rising edge during a read after capture. A lab needs an independent clock record.

The full replay verifies the file digests, 1,188 input comparisons, routed pin records, the passive load comparison and 18 sets of stopped-bus simulation readouts. It checks all six Linux FPGA images and regenerates every source digest, including 229,478 bus cycles from 6,146 simulated sessions. The same settings run across multiple models do not count as independent measurements.

## Explore or rerun the circuits

Use `carrytile` for Direct and Neural, `carryrace` for Neural and Skip 8, or `carrybase` for Direct and Skip 8. Insert `flip` after `carry` to exchange their order. Each of the three commands also accepts `all`. Have the required tools on your search path. Generated build directories are temporary and are removed on return.

| Command | Local tools | Check |
|---|---|---|
| `node test/one-tile.cjs` | Node.js 22 or newer | Viewer data, route segments, path decoding and serial controls |
| `python3 -IB run.py --rtl carrytile` | Icarus Verilog and vvp | Compare the stopped scans of the functional RTL with all 427,680 retained bytes |
| `python3 -IB run.py --sessions carrytile` | Verilator and Icarus Verilog | Rebuild the four-edge serial controller test and exercise its fault controls |
| `python3 -IB run.py --rebuild carrytile` | Verilator, Icarus Verilog, Yosys, nextpnr-ice40 and IceStorm | Build an UP5K SG48 image, read it back in software and simulate the decoded UART logic |

The FPGA uses functional connections for ASIC delay cells. It holds the firing command for four rising edges, expects two surplus edges and reads 19 bytes. The separate ASIC two-edge scan expects zero surplus edges and reads all 27 addresses in both directions. Never exchange their transcripts. A host or tool change can change the FPGA bitstream while the tested replies still match. The rebuild reports both comparisons.

## Inspect an FPGA plan

These POSIX examples print simulated replies and write a new plan outside the kit. They access no equipment. The plan includes all expected replies and the published Linux image hash.

~~~sh
python3 -B -m fpga.carrytile.published demo carrytile
python3 -B -m fpga.carrytile.published plan carrytile ../example-plan.json --board rehearsal
~~~

The [command map and lane order](asic/carrytile/interface.md) explain the result bytes. The registered layout source digests are in [registered.json](asic/carrytile/registered.json). The original verification archives are linked from the [clock study](https://github.com/nazeeh111/Silicon-Verdict/tree/main/bench/carrytile). Use the [full build](https://github.com/nazeeh111/Silicon-Verdict/tree/main/asic/carrytile) to re-extract interconnect, run the cell library and repeat the symbolic proof. The standalone reader can verify the supplied observations without downloading the process kit. Physical use remains on hold. See the [board procedure](https://github.com/nazeeh111/Silicon-Verdict/tree/main/fpga/carrytile) and [independent replication call](https://github.com/nazeeh111/Silicon-Verdict/issues/1).
