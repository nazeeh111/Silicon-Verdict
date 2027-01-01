# Which placement should I run next?

**Open [the viewer](docs/margins/index.html) in a browser.** No installation or internet connection is needed. The example starts with two designs that can each lose under different wire delays. Remove the last report and the viewer identifies what to run next. Return to the first stop and try the precision that would let one option qualify.

[Short tour](bench/filter/stress/view/README.md) · [Results](bench/filter/stress/outcomes.md) · [Method](bench/filter/stress/README.md) · [Bring your own RTL](bench/filter/stress/usage.md)

## Check a claim

From this extracted directory, use Python 3.12 or newer.

~~~sh
python3 -IB kit.py verify
python3 -IB kit.py full
python3 -IB kit.py inspect decision.json
~~~

The first command verifies the file inventory, original selection prefixes, complementary results, and controls. The second also checks the archived logic and path calculations. It can take several minutes. The third checks a file saved in the viewer. This archive includes all 37 timing menus. Some project-wide background links refer to the [complete repository](https://github.com/nazeeh111/Silicon-Verdict).

## Compare trusted source files

Install Yosys, yosys-config, Icarus Verilog, vvp and nextpnr-ice40. This tool executes code on your computer. Only use inputs you trust. It never contacts a device. Keep your work folder private.

~~~sh
python3 -IB kit.py demo work/flags
python3 -IB kit.py solve work/mine Reference.sv Proposal.sv Alternative.sv
~~~

Use the first command to try a complete example, or the second with your own files. All inputs must implement the same combinational module. The first is the reference. Give each run its own new directory. Read the decision and open `selection.html` in that directory. Check a saved local decision with `python3 -IB kit.py inspect decision.json --input work/mine/selection.json`.

To pause after two jobs, append `--steps 2`. Check or continue with `python3 -IB kit.py check work/mine` and `python3 -IB kit.py select work/mine`. Record the printed plan digest separately and pass `--expect DIGEST` to subsequent commands to detect a different run. The optional `python3 -IB kit.py audit work/mine` completes all deferred jobs and writes `audit.html`. A selected design and a proof of impossibility are both valid terminal conclusions. A planned pause returns status 2. A hold returns status 1. If a valid queue completes but the viewer cannot represent its result the launcher returns 3. Keep the receipts and inspect the indicated failure.

**Scope.** Every timing is a modeled period of the iCE40 harness. Delay variation is a declared stress test. The selected order of implementations and the number of reports cannot establish physical yield, energy, silicon speed or wall-clock savings. No programmed board or physical chip was measured.

The portable kit includes derived timing records and project sources under the terms in [LICENSE](LICENSE) and [NOTICE](NOTICE). EDA tools and device support libraries are external. The file inventory detects changes relative to an intact copy. Verify the distribution against the published SHA-256 before use.
