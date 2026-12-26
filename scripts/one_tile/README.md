# Silicon Verdict on one tile

Two 32-bit adders exchange positions. The timing estimates reverse their order. Change one operand bit, and the selected paths tell a different story. Both inputs can hide a missing capture if you check only the output words.

Open the [one-tile explorer](docs/one-tile/index.html), the [capture lab](docs/bit-lab/index.html), the [search and timing study](docs/sparse/index.html) or the [paper](output/pdf/silicon-verdict.pdf). Each works offline. The archive contains the paper's [LaTeX sources](paper/silicon-verdict-source.tar.gz), a [separate submission worksheet](paper/arxiv-fields.md), the six two-lane RTL variants, their functional FPGA images and the data behind the one-tile comparisons. It covers a subset of [the full project](https://github.com/nazeeh111/Silicon-Verdict).

**All results here are computational.** There are no board or chip measurements in this kit. The estimates come from specific layouts and models. No command below flashes a board, opens a serial port, orders hardware or submits a design.

## Start with the two inputs

First check the downloaded ZIP against the digest posted with the release. Extract the entire archive. From the directory containing this README, use Python 3.12 or newer with the standard library. Use `-IB` to ignore the caller's Python environment and keep the extraction free of bytecode.

~~~sh
python3 -IB run.py --example 253
python3 -IB run.py --example 261
python3 -IB run.py --capture
python3 -IB run.py
~~~

Trial 253 starts with 31 low one bits and trial 261 with 32. A is zero and the carry falls. For each trial the two words agree across all five histories. Find the D4 status on the complete and long rows, then compare their extra counts. Even all 27 bytes cannot exclude an extra rising edge during a read after capture. A lab needs an independent clock record.

The full replay verifies the file digests, 1,188 input comparisons, routed pin records, the passive load comparison and 18 sets of stopped-bus simulation readouts. It checks all six Linux FPGA images and regenerates every source digest, including 229,478 bus cycles from 6,146 simulated sessions. The same settings run across multiple models do not count as independent measurements.

## Reproduce the retained-bit and electrical comparisons

Use the [capture lab](docs/bit-lab/index.html) to hold one register bit at its old value and inspect the scan. Switch to Voltage traces and choose the 8.9 ps example. This displays two saved windows in a simulation of the same electrical branch. A change of pin can alter the comparison.

The `--capture` command reconstructs the 4,320 forced and released readbacks in each of six layouts, independently checks the changes at all 216 displayed D waveforms against their saved brackets, and regenerates the coverage table, voltage figures and receiver comparison. It reads the JavaScript data files as JSON. It uses the 30,672 fine-grid points around the crossings. The full raw [gate archive](https://github.com/nazeeh111/Silicon-Verdict/tree/a7438c99c3a6927eb41dede17ee30ed9ac0399b5/audit/carryline-reports) and [complete voltage records](https://github.com/nazeeh111/Silicon-Verdict/tree/714eca469d952ecd6cadf868fee3d5a42e4099de/characterization/transient/preload_exchange/) can be audited separately from the full project. The three starting-word rules share the same circuits.

Open **Gate replay** and choose **Match shorter** for the clamped byte example. Both traces fall from 80% to 20% in 72.149 ps. The output delays differ by 3.499 ps. Change to **Linear ramps** or **As recorded** to see which quantity changes. The reader verifies all 5,400 plotted points from 60 fine-grid runs against the retained timings. See the [paired errors](characterization/transient/preload_exchange/side_input/receiver/comparison.csv) and [complete receiver traces](https://github.com/nazeeh111/Silicon-Verdict/tree/94f5e61ec4b286fc1158a6039edc4627867bd999/audit/transient/reports). This test uses the input to one simulated gate from the same circuit that gives its target interval.

## Check a choice before and after routing

Open the [timing study](docs/sparse/index.html). Pick a task, exchange the pin assignment and compare the mapped choice with the fastest routed circuit. Each cell corner is a calculation on the same layout. The two clock configurations have different electrical checks. The changed configuration passes the declared screen on all 432 layouts.

The same `--capture` command recomputes the [search and timing tables](paper/search.tex) from the saved program lists, timing records and decision summaries. Compare [independent timing errors](benchmark/sparse/fanout/records/agreement.csv) with [one offset per circuit](benchmark/sparse/fanout/records/offsets.csv). At a 25 ps radius the first search has six tasks with no common order under independent errors and ten under shared offsets. All 32 allow a common winner. For proofs, exhaustive checks, model instructions and fresh physical design, see the [complete study](https://github.com/nazeeh111/Silicon-Verdict/tree/939807c8811e957e955f1d58d561df41428b9ce8/benchmark/sparse). Model weights are outside the kit.

## Explore or rerun the circuits

Use `carrytile` for Direct and Neural, `carryrace` for Neural and Skip 8, or `carrybase` for Direct and Skip 8. Insert `flip` after `carry` to exchange their order. Each of the three commands also accepts `all`. Have the required tools on your search path. Generated build directories are temporary and are removed on return.

| Command | Local tools | Check |
|---|---|---|
| `node test/sparse.cjs` | Node.js 22 or newer | Search costs, predicted choices and timing records from both clock configurations |
| `node test/bit-lab.cjs` | Node.js 22 or newer | Capture, waveform and receiver explorer data and exports |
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
