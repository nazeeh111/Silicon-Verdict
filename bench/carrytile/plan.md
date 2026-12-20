# Does reading the arithmetic result establish that a launch and capture happened?

This study uses the six already-routed [one-tile designs](../../asic/carrytile/), their [interface](../../asic/carrytile/interface.md) and the 792 existing common-input trials per layout. The earlier tests left C1 on the bus for four edges and recorded two extra edges. The lab protocol under development will instead stop after exactly two rising edges. We know the RTL, the arithmetic and the old simulation results. The experiment below tests predictions of that known design in a new acquisition sequence. No new stopped histories have been inspected.

## Questions and predictions

1. If a reader sees only the low eight result bytes, how often can an omitted or short burst pass? Predict 70 of the 792 trials per layout for zero edges and the same 70 for one edge. Under arithmetic mode the all-zero A family retains Q when the final carry is zero. In bypass the endpoints that already equal the broadcast bit can also pass. Predict that both typical-corner examples in Table 5 of the paper belong to this ambiguous group.
2. Can a third rising edge escape a check of all result bytes and the done code? Predict agreement in all 792 trials. The counter should expose the third edge in all of them.
3. Is one universal byte sufficient to identify the five histories? Predict that the smallest fixed distinguishing set has size two. Test all 27 individual byte addresses and all 351 unordered pairs. Report every minimum pair and a counterexample for every single address. Predict that the extra-edge count at 19 and status at 1A suffice. These are functional predictions under the specific digital model only.
4. Predict exact bank equality across source RTL with delay-cell aliases, source instantiated with the public cell models and the archived routed netlist. Repeated and reversed reads made without additional rising edges should agree. Keep any disagreement and all missing settings.

## Fixed test

Use every family, low-one count, carry, bypass and inhibit choice in the existing [host order](../../firmware/carrytile.py). Hold reset low for three rising edges. Apply four A loads, four shared Q loads, the initial carry and two consecutive arms, in that order. Stop low and read all 27 addresses from hexadecimal 00 to 1A forward and backward. Include the eight reserved bytes. Then apply one of the following independent histories after a fresh reset and preload.

| History | Rising edges after arming | Expected state | Extra count |
|---|---|---|---:|
| Omitted | None | D1 | 0 |
| Short | One C1 | D2 | 0 |
| Complete | Two C1 | D4 | 0 |
| Long | Three C1 | D4 | 1 |
| Interrupted | One C1 followed by a clock at address 00 | D8 | 0 |

Use AD on the token bus for C1. Stop low and repeat both 27-byte scans. Check that bidirectional outputs and output enables stay zero. Require direct equality of repeated values, bank contents and control signals. Exercise a conservative simulation period of 125 ns for functional testing. Retain the complete stopped readouts in their original byte order, source hashes, build logs or digests and missing-history controls. Compare every value independently with integer arithmetic. Aggregate only within a layout before checking equality across layouts and models. Do not count duplicate models as independent samples.

A decoded status is no substitute for independent clock metrology. This protocol cannot qualify pulse width, high-frequency controller timing, carrier behavior, missing or additional analog edges, delay or energy. It confers no authority to power hardware or submit a layout. A physical trial still needs a reviewed integration, calibrated waveforms, confirmed device and equipment access, a separately published pretest prediction and explicit approval.
