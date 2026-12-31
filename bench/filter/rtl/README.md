# Compare your own RTL

Give the tool two to 32 **trusted**, self-contained Verilog implementations of one combinational function. The first file defines the reference. It checks equivalence, builds the same serial wrapper around each design and requests one FPGA placement at a time. The default score is the worst estimated period over seeds 17, 53 and 97 on an iCE40 UP5K SG48. Lower is better. The first decision must be optimal for every completion of the unknown values. There is no automatic device operation.

[See the three completed comparisons](results.md) · [Recheck the 17 original reports without the toolchain](results.md#verify-without-the-eda-tools)

## First run

From the repository root, with Python 3.12 or later, Yosys with `yosys-config`, Icarus Verilog, `vvp` and `nextpnr-ice40` on your path, run

~~~sh
python3 -IB bench/filter/rtl/run.py solve build/my-first-run \
  bench/filter/rtl/cases/clamp/Extended.sv \
  bench/filter/rtl/cases/clamp/Signs.sv \
  bench/filter/rtl/cases/clamp/Biased.sv
~~~

Each file should declare `module top` or the common module named by `--top`. To change the seed list, add e.g. `--seeds 3,7,11,19` at preparation. The tool matches names, directions, widths, signedness and packed index ranges. Sorted port names assign the low bits first. File stems are design names. Use plain identifiers, without spaces in file stems. Spaces in folder names are fine. Give each experiment a fresh directory. The toolchain executes HDL on your computer. Use only code you trust. The reader does not sandbox it.

* **Compare** checks all source variants before mapping. A difference on a small input cone produces a replayed example in `<design>/counterexample.json` with signed inputs and outputs. Check `test_sources.py` for a planted error that affects only one input out of 524,288. With a = −223, b = 213 and subtraction selected, both results clamp to −256. The incorrect flag is the only difference.
* **Prepare separately** by replacing `solve` with `prepare`. It writes `freeze.json` before any timing jobs. Copy its printed digest to a separate durable record. Run `python3 -IB bench/filter/rtl/run.py select build/my-first-run` when ready. To pause after one extra placement add `--steps 1`. A planned pause returns status 2. Running the same command again checks earlier evidence before continuing.
* **Inspect the result** with `python3 -IB bench/filter/rtl/run.py check build/my-first-run`. For a completed selection, open `select.csv` in the [offline planner](../desk/) and set the allowed excess to zero. Periods are exact fractions in ps. Unknown cases are blank. A choice guarantees the stated objective only. This does not establish an arithmetic specification independently of the reference, performance at speed, yield, energy, or optimality over any other seed.
* **Read a pause offline** with `python3 -IB bench/filter/rtl/run.py check build/my-first-run --expect DIGEST`. Substitute the retained SHA-256 of `freeze.json`. The command replays the available reports and identifies the next request without invoking the toolchain. Pass the same optional `--expect` to `select` and `audit`. After selection, `python3 -IB bench/filter/rtl/readback.py build/my-first-run --expect DIGEST` checks the timing decision independently. Add `--audit` to that reader after the audit. Keep stage digests separately as well. The freeze binds the inputs only.
* **Audit later** with `python3 -IB bench/filter/rtl/run.py audit build/my-first-run`. Retain the first seal before doing so. This requests the complement, checks the chosen maximum against the full panel and writes separate receipts. Preserve failed attempts for diagnosis. Do not replace an unavailable result with an invented period. A missing or damaged report blocks continuation. Keep work directories private because they contain input sources and tool paths.

The command line checks up to 128 input and 128 output bits and supports 1–64 positive integer seeds. Use simple single-module combinational logic and plain identifiers. Unknown bits, asynchronous or unsupported state, unexpected primitives, missing paths, proof errors and solver timeouts require review. A preparation failure returns status 1. Inspect the last named log. Keep the originals and start a fresh run after changing inputs or a failed tool attempt. File digests detect drift relative to a retained baseline. They cannot authenticate a hostile operator or a replaced archive.

## What the logic verification covers

The [three-task plan](plan.md) was [committed before writing the test inputs](https://github.com/nazeeh111/Silicon-Verdict/commit/2efc5ee8739690f1302bab2b64fd5f1ac371b4a0). The [source receipt](truth.json) covers 524,288 signed clamp inputs, 1,048,576 complex multiply inputs and 65,536 flag words. All three implementations of each task agreed with an independent integer definition on every input. To repeat this comparison run `python3 -IB bench/filter/rtl/truth.py build/source-words` with a new output path.

The comparison circuit, or miter, raises one bit on disagreement. Source comparison checks every output bit, including flags. Mapped comparison independently reconstructs four tests from each netlist. It checks the launch shift, the combinational result, the next captured word, and the next parity from the stored word. Each flip-flop starts in an arbitrary Boolean state. The model uses LUT addressing with I0 least significant, majority for carry, and rising-edge D flip-flops with synchronous set, reset and enable where present. It rejects unrecognized cells. The installed Yosys iCE40 cell models also run in a separate Icarus serial test. Logic is checked before placement.

For each mismatch output, `proof.py` enumerates every assignment of its reachable input bits using parallel bit vectors through the AND/inverter graph. This is exact up to its limit of 22 bits per cone. A wider cone requires Yosys SAT success. There is no random fallback. The nine study designs fit the enumerated path for all 45 outputs. Their serial simulations each checked 1,024 parity cycles after filling the pipeline. An independent reproduction should rerun elaboration as well as checking stored graphs.

~~~sh
python3 -IB bench/filter/rtl/held.py check
python3 -IB bench/filter/rtl/held.py prepare build/new-maps
python3 -IB bench/filter/rtl/test_sources.py -v
~~~

The first command uses the archive and standard library alone. The second rebuilds portable maps and checks the recorded conditions. The third exercises incorrect RTL with the actual frontend. [Frozen configuration and hashes](frozen.json) include tool identifiers. [Portable obligations](obligations.json.z) contain the mapped logic and text AIGER graphs in zlib-compressed JSON. Installation comments are omitted. Verification depends on the correctness of the HDL interpretation, graph construction and cell semantics. No part verifies the function of a programmed bitstream or physical chip.

## Preparation log

The first parser run rejected a reserved Verilog identifier. It was renamed. A first mapped run exposed synchronous set and reset cells on the clamp. The checker was extended to model their control inputs explicitly. A direct SAT proof attempt on the complex miter did not finish within its limit. The exact bit-vector method above completed. A serial reference using `always @*` on the flag task had undefined outputs on its first all-zero sample because the testbench initialized its input register to zero before entering the event loop. Starting that bench register unknown and shifting in all initial zeros generated the required event. The initialized and corrected benches were compared on the same map. All three tasks were prepared again before any routing. The checked inputs and functions stayed fixed after the parser repair.
