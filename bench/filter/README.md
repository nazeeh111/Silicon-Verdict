# Four interchangeable filters, twelve routing jobs

[Protocol](protocol.md) · [Frozen decisions](orders.json) · [Published plan before routing](https://github.com/nazeeh111/Silicon-Verdict/commit/ed4184e0808629156d804e8e7c801400c5e76be4)

A routing job returns a period, even when the scheduler needs only a bound. For the greatest period over three fixed seeds, one slow route can disqualify a design. A design with promising routes must complete all three to be chosen. Test whether prioritizing likely slow placements or using calibrated rankings changes the number of jobs needed on unseen coefficients. No hardware was accessed. This is a timing-model experiment on an iCE40 UP5K, SG48. All examples are computational.

## Start with a decision

[Compare your own RTL](stress/usage.md) · [Explore path changes](https://nazeeh111.github.io/Silicon-Verdict/margins/) · [When no design wins](stress/outcomes.md)

An update to the placement study uses all relevant setup paths under a common change in wire delay and independent local variation. [The first 64 reports](stress/first.json) settled ten additional tasks, including two proofs that no one implementation could qualify. The subsequent [56 reports](stress/rest.json) confirmed every decision.

[Open your table or replay the six decisions](https://nazeeh111.github.io/Silicon-Verdict/race/) · [Use the offline page](desk/) · [Check calibration assumptions](guard/) · [Read the paper](../../output/pdf/comparison-proof.pdf) · [LaTeX](../../paper/decision/comparison-proof-source.tar.gz)

* [Check the six choices and their audit](assessment.md). A queue actually stopped at 36 of 72 placements. All 36 outstanding jobs were then executed to score the decisions.
* [Try your own job prices](assessment.md#reuse-on-a-different-problem). Enter the missing and completed cases as CSV and check the resulting proof with Python alone.
* [Compare the eight policies](study.md) on the earlier reference and challenge sets. All of those routes ran before counterfactual scoring.

To verify the six selections from their sealed reports and check strict separation without reading the deferred results, run `python3 -B bench/filter/strict.py` from the project root. For the corresponding tool runs, use [the two-stage reproducer](assessment.md#reproduce-the-simulation).

## Freeze

The initial screen used 22 coefficient pairs, each with Direct, Fold, Delta and Butterfly. It retained every mapped graph and HDL source. The correction uses only six development pairs and 72 nextpnr reports. For the twelve subsequent tasks, the file `orders.json` records the coefficient split, task and implementation features, fitted weights, seed and design orders. The challenge subset is selected only by proxy disagreement. The reference and challenge tasks must be reported separately. Assessment routes were absent at the time of freezing. The declaration belongs to this snapshot.

Each of the **88** mapped implementations passed a complete truth-table check on all 1,048,576 assignments and a separate 2,079-cycle serial check after filling the input register. The independent [C enumerator](reference.c) directly calculates the signed filter for every input. Its packed output matches the arithmetic specification used to check the mapped truth tables. The mapped proof also checks the shift, captured data bits, transmit parity, positive-edge clock and lack of extra state. It covers the logical primitives prior to routing. Device electrical behavior, operating limits, routed bitstream functionality and physical measurements remain unverified.

## Reproduce the forecast

Run with Python 3.12+ from the repository root. The first command needs no tool installation beyond Python. The second repeats the truth-table check with a C99 compiler.

~~~sh
python3 -B bench/filter/freeze.py
python3 -B bench/filter/freeze.py --reference
~~~

`mapped.json.z` and `train.json.z` are zlib streams of UTF-8 JSON. The mapped record holds the generated Verilog, the checked sequence length, the original mapped JSON digest and lossless logic connections numbered as in Yosys. A lookup table stores its truth function followed by I0, I1, I2, I3 and output. A carry stores its two inputs, carry input and output. A flip-flop stores clock, D and Q. String digits are constant inputs. For the training reports the only path substitution is the prefix through `share/yosys/ice40/` in source spans, replaced by `YOSYS/ice40/`. This removes workstation paths. The processor checks that the numeric decision, launch and capture cells are invariant. There are separate digests for the retained report and the original local bytes. Timings and blank areas in these records are model outputs and bookkeeping, never measured energy or silicon.

To recreate tool runs, start in a fresh checkout with Yosys 0.70+219 (5053d0e26), nextpnr-ice40 0.11.1-79 (22c5adf4), Icarus 14.0 development (s20260301-670-g2b8d42dc0) and their normal runtime data. The original development run used the Apple silicon distribution from OSS CAD Suite 2026-10-25. Restrict prospective training access to development records.

~~~sh
python3 -B bench/filter/map_all.py
python3 -B bench/filter/formal.py
python3 -B bench/filter/routes.py development
~~~

Jobs write to `build/filter` by default. Set `FILTER_WORK` to another empty private workspace for a new run. Keep each run separate. The original process used `freeze.py --seal` once in an empty assessment workspace. This writes missing receipts only. Use normal verification on the published archives. A new install may change generated source spans, unobserved placement details, runtimes and binary digests. Compare actual outputs before reporting reproduction. A different toolchain is a separate experiment. No bitstream, programming command or hardware authorization is supplied here.
