# Does the shape at the next gate explain a missed prediction?

## Why this follow-up exists

We selected Neural 29 after seeing the previous three-policy simulation. In the [conditional timing experiment](../plan.md), we predicted an advance exceeding 5 ps through the first gate. We have inspected the [ideal A1 clamp](https://github.com/nazeeh111/Silicon-Verdict/tree/9a81ee801db806c41d9361577072462cea5c7cb2/audit/transient/reports) and [fast new inputs](https://github.com/nazeeh111/Silicon-Verdict/tree/42a6582a7759b3c70cdcd3df358c263650b16f9e/audit/transient/reports). The clamp missed that prediction. In the byte background the fine-grid B1-to-Y interval changed by −1.356 ps, while the next NOR's input-to-output interval changed by −7.996 ps. Its falling input took 72.149 versus 85.586 ps from 80% to 20% of supply. Both fast cases changed by about −4.94 ps through that NOR. The current experiment is exploratory and uses the same gates. None of the simulations below has been executed.

## Controlled test

Retain all ten comparisons of the [published input list](../forecast.json) including both clamps, both natural backgrounds and all six additional pairs. Preserve the original library, temperature and supply for each comparison. Use the saved fine-grid voltage at the through input B of the second cell, `_1895_`, a two-input NOR, for each A1 state. Use the last falling 80%, 50% and 20% crossings by linear interpolation. Check that all three crossings are unique and in order. Define s as the 80% to 20% duration. Do not substitute another pin. Keep every failed or ambiguous case visible.

Simulate the same isolated IHP NOR with its other input grounded and its output loaded by the lumped capacitance used for the [conditional library prediction](../conditioned.py). Ground coupling at this boundary. This removes the surrounding drivers, dynamic coupling, wire resistance, clock and remaining logic. No assertion about silicon or the clock period follows.

For each of the ten pairs, use six isolated inputs. First, center both recorded shapes at 1.5 ns. Retain every printed sample within 500 ps of its original midpoint and hold the first and last retained samples constant outside the retained range. Use piecewise linear interpolation. Cross the shape donor i with the slew donor j, each drawn from low or high A1. Multiply the centered times by s(j)/s(i), preserving the voltage values. Reject a waveform that would not leave 500 ps on either side within the simulated record. Then test two full rail-to-rail falling linear ramps with the same two slews and the same midpoint. Set their full duration to 5s/3. This is a waveform intervention at a cell input. The altered shapes are artificial.

Use the same model files, calibrated solver, 3.2 ns record, 1 ps and 0.5 ps step ceilings, relative tolerances 0.0000125 and 0.000003125 respectively. Keep voltage and current tolerances at 1e−7 V and 1e−14 A. Check input slew, midpoint and end plateaus and every output threshold crossing. Save all 120 time series and logs. For each cell simulation compute its rising 50% output crossing minus its own falling 50% input crossing. Report sample brackets and refinement. No waveform is a separate chip.

## Decomposition and score

Let d(i,j) denote the isolated propagation interval with shape i and slew j. Use low (0) minus high (1) contrasts throughout. Compute

~~~text
shape = [(d00 − d10) + (d01 − d11)] / 2
slew  = [(d00 − d01) + (d10 − d11)] / 2
shape + slew = d00 − d11
~~~

Preserve the two conditional effects as well as the averages and the interaction d00 − d10 − d01 + d11. The identity is exact by construction and does not prove a mechanism in the original circuit. Report differences in femtoseconds before rounding.

Compare four estimates of the actual NOR interval change from the full simulated cut. Use zero, the difference of the two NOR cell-rise Liberty lookups at the measured slews and fixed lumped load, the difference of the two matched ramp runs and the difference d00 − d11. Do not fit a parameter or extrapolate a table. Compute signed and absolute errors and the mean absolute error on all common available pairs. Give coverage and individual errors. No confidence interval is justified for a single shared receiver.

Our exploratory prediction is that waveform replay will have smaller mean absolute error than matched ramps on the fine grid. Also check the prediction on the 1 ps grid. If either ranking differs, a required trace fails, a crossing is ambiguous or the error advantage is no larger than twice the grid change of the advantage plus 10 fs, report the conclusion as unresolved. The first conditional study and its registered pass or miss remain unchanged.
