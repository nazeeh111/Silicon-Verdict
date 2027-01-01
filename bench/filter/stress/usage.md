# Run the uncertainty-aware queue on your own RTL

Put trusted, self-contained Verilog implementations of the same combinational module in separate files. The first is your reference. With Python 3.12+, Yosys, yosys-config, Icarus Verilog, vvp and nextpnr-ice40 on your path, run this from the repository root.

~~~sh
python3 -IB bench/filter/stress/timing.py solve build/first \
  bench/filter/rtl/cases/mask/Loop.sv \
  bench/filter/rtl/cases/mask/Tree.sv \
  bench/filter/rtl/cases/mask/Packed.sv
~~~

The default asks for a choice with **zero excess period** over the best design at every common wire-delay multiplier from 0.8 to 1.2, with each wire also allowed its own deviation of up to 1% of that scaled value. It takes the worst period across fixed placements at seeds 17, 53 and 97. This is an iCE40 timing model. It cannot guarantee performance on a board or manufactured chip.

For your own module, replace the three source paths. Use at least two, up to 32. Name the top module `top` or add `--top NAME`. Use `--seeds 5,19,43` to change the ordered list. See the [RTL contract](../rtl/README.md) for the proof limits. Synthesis scripts execute user code. Keep sources, logs and work folders private. Neither a clean transcript nor equivalence to your chosen reference establishes that the reference implements an intended specification.

## Choose the question first

* For an example allowing 2.01% excess, add `--excess 201/10000` at preparation. A tolerance is a fractional increase in the largest period. Equality qualifies.
* To change the shared range or the additional local uncertainty, use `--min-scale 9/10 --max-scale 11/10 --local 1/200` for ±10% common and ±0.5% local. Use the primary range only as a sensitivity test unless your own evidence supports it. A different assumption needs a new study. Pin independent choices of device, conditions, seeds and tolerance before comparing any timing.
* To check the design before routing, replace `solve` with `prepare`. Keep the SHA-256 printed for `routes/plan.json` independently. The plan commits to your mapping and settings. A later timing seal is a separate commitment.
* For one more placement at a time use `--steps 1` on `solve`, `select` or `audit`. A planned pause or a verified open prefix returns 2. A hold returns 1. A sealed result or successful preparation returns 0. Always read the conclusion. **A valid impossibility proof is a completed computation.**
* Use a fresh work directory for each new question. A changed requested record, missing trigger, unsupported arc, invalid freeze or failed tool call blocks further work. Preserve the folder. Do not replace a failed job with a guessed delay or issue another seed to take its place.

## Inspect, resume or audit

~~~sh
python3 -IB bench/filter/stress/timing.py check build/first
python3 -IB bench/filter/stress/timing.py select build/first
python3 -IB bench/filter/stress/timing.py audit build/first
~~~

Append `--expect DIGEST` to any of these commands to verify the retained plan digest before processing a job. The first command is read-only and needs only Python. The second continues an open selection or verifies an already sealed one. Archive the selection digest and the entire private directory before the third command. Audit issues only the unopened placements. It preserves the original decision and checks it against all outcomes. The unchanged files `routes/select.json` and `routes/audit.json` record different stages. The minimum evidence shown is for the stated stage and conclusion. Actual reports obtained during the search may cost more.

A **certified** result gives the worst relative excess allowed by the evidence and the limiting comparison. Keep every report in the indicated proof. Each retained seed fixes an entire placement graph. An **impossible** result gives one separating comparison for each design. No completion of the missing reports can make any one design satisfy the declared requirement. The completed audit can then identify the smallest guaranteed excess at the current uncertainty.

[Mathematical scope and independent checks](README.md) · [Registered group experiment](live.md) · [Priority and grid rules](details.md)
