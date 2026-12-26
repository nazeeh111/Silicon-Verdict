# Carrier tests at the three 14-loss limits

26 December 2026 UTC. The [branch policy](plan.md) and its [computed menu and losses](certificate.json) are known. The first independent run stopped when a CSV path was passed to an error-message helper expecting text. The corrected run used the unchanged coordinates and found agreement on all 288,100 menus, including all 12,096 winning triples. Earlier 560-position simulations have passed. No new carrier has been assembled or simulated for these three assignments.

## Fixed cases

Use every stored example with exactly 14 physical tile losses. For each, require the three-route policy to leave exactly one branch tuple and select its closest panel as specified. Use the complete withdrawn-site lists, including all interior square positions, from `certificate.json` SHA-256 `79dc53d77ebf25d5d8129ddc942ac088975bae954c78db1ed5d807d92f732ad7`. Also require that each of the two other branch tuples has no assignment left. Construct the following three different eight-block carriers with left and right roles in the original order.

| Case in the placement certificate | Chosen addresses | Wrong first selector |
|---|---|---|
| only_upper_route | 420, 484, 544, 608, 800, 864, 307, 371 | 421 |
| only_new_lower_route | 293, 357, 544, 608, 800, 864, 674, 738 | 294 |
| only_preferred | 420, 484, 544, 608, 800, 864, 690, 754 | 421 |

The last case retains the preferred branches but changes the two square addresses. None is the previously simulated preferred panel. Do not test an invented panel for `all_blocked`. Require zero placements across all branches on that specific 15-site loss.

## Construction, predictions and limits

Regenerate both selector templates with the same upstream sources, check the official placer and require exact survivor footprints. Keep the role order, power-control model, original RTL and routed modules, cell libraries, program, stimuli, observations and reference decoders fixed. Use the [earlier assembly](../assembly.json) to check that edits only affect address naming and selection. Change only the fixed diagnostic label in the monitor for the new first selector. Check all changed module names by undoing the substitution. Pin the generated configurations before the digital trials. Keep sources that are not ours out of this repository and its published logs.

For each of the three cases use each of the same three digital configurations as before, namely ideal, functional cells and routed logical netlists. Require the full 1,024-selector census and the 256-value tests of both controls. Predict 23,808 identical bytes for 384 reference trials, and 1,539,648 identical bytes for the 14,256 additional preload trials. Require SHA-256 values `a45d5685197a9920da2a9f0941c9252393428910feeacf1676a4eb93723b5997` and `aad3304e87b1b88811efd6a5992b715bb87b3b985c73f52d535894ba487e38ba` respectively. Recheck the arithmetic and scan structure with the separate readers.

Keep all seven fault injections per case and model. Each phase must independently reject its one-step selector error above. The three other original read errors and the scan address and reply errors must fail for the previous specific reasons. Keep unsuccessful attempts. Verify the complete receipts and byte streams from separate checkouts. Do not count identical copies as independent data.

This is a test of three fully specified mock-ups on one frozen drawing. The guarantee applies to geometry only. No delay, noise, timing, power, process, chip, reservation, submission or purchase conclusion follows. All configurations remain on **HOLD**.
