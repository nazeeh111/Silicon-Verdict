# Does the closest branch comparison survive a tighter grid and a different load?

## What was known at selection

We read the original run summaries and the [swapped slow-view controls](https://github.com/nazeeh111/Silicon-Verdict/tree/d909f3f58a7f7f2db02d7f8a824b1bc6a3800032/audit/transient/reports) and [modular traces](https://github.com/nazeeh111/Silicon-Verdict/tree/e3b8b66ffdc641d4f68f2e9d583c49d1ea092852/audit/transient/reports). In the slow model, falling carry, 31 low propagate bits, swapped placement, Direct minus Neural was −2.639 ps with the original inputs and −1.050 ps with the modular inputs. The modular result came from interpolating two crossings in the same 2 ps sampling interval. The raw sample differences span −2 to +2 ps. We selected this close case after seeing it. No refined solver or load runs in this plan have been made. This is an exploratory sensitivity test on one fixed circuit.

The [first study](../plan.md) fixed Direct bit 29 and Neural bit 31 using the typical view. Their physical indices here are 61 and 31. The slow-view static path selection instead uses Direct bit 29 and Neural bit 30, indices 61 and 30. Its reported +13.756 ps gap lies inside the original ±50 ps comparison band. Static timing includes other circuit segments and an endpoint setup requirement. To separate endpoint choice from load changes we will show both pairs in every trace. We will not treat an opposite sign across the two methods as a demonstrated timing reversal.

## Locked circuit and numerical settings

Keep the entire [original electrical boundary](../plan.md), including the slow library, 1.08 V, 125 °C, ideal 50 ps full-swing branch transition centered at 1 ns and the full 25 ns record. Keep all six endpoint voltages. Use the original (A, Q) = (00000000, 7FFFFFFF) and modular (E10F0F0F, 9EF0F0F0) in hexadecimal. Hold the other sources fixed. Do not swap layouts, bits, corners or operands after seeing any result.

Run a full crossing of two inputs, three load scales and two solver settings, giving twelve transients. Multiply all omitted receiver pin capacitances and grounded couplings from kept to excluded nets by 0.8, 1.0 or 1.2. These are the existing [boundary perturbations](../../reduce.py) applied uniformly. Keep intrinsic gate models, resistance, ground capacitance from extraction and couplings between kept nets identical. The scale is an intervention on the approximation at the cut. It is neither a process corner nor a distribution of manufacturing variation. Reconstruct and hash the nominal 2 ps input for each operand before changing any numerical settings. Verify the two modified capacitor families element by element and report their totals.

| Name | Maximum and requested step | Relative tolerance | Voltage tolerance | Absolute tolerance |
|---|---:|---:|---:|---:|
| one | 1 ps | 0.0000125 | 1e−7 V | 1e−14 A |
| half | 0.5 ps | 0.000003125 | 1e−7 V | 1e−14 A |

Use the same pinned solver, device files, analytic RC and inverter checks. Verify the launch shape, both 500 ps plateaus, monotone time, finite samples, bounds on sample spacing, direction sequence and every crossing with two readers. Archive voltages, full solver messages and the deck identifiers. Preserve failures and any required restarts, including failed initialization. Each job may execute the two input settings concurrently. A resource interruption permits an identical request to be repeated with a longer execution budget.

## Decision rule fixed before execution

Within each trace, subtract the last Neural half-supply crossing time from the last Direct crossing time. Use the two saved timestamps bracketing each crossing before interpolation. If these intervals are [a,b] and [c,d], report [a−d,b−c] rounded outwards. A shared sample or shared boundary leaves zero possible. These are sample intervals, with no coverage claim for solver error or manufactured timing. Also report the interpolated differences and the change from the one to the half setting. Treat each pair independently.

Call the sign resolved on the tested grids only if both interpolated gaps have the same nonzero sign, the half-step sample interval lies strictly on that side of zero, every relevant trace has a single crossing in the expected direction, and the magnitude at the half setting exceeds twice the absolute gap change plus 5 fs for rounding. Otherwise report unresolved. Do not apply the earlier 5 ps test for a change in one endpoint to the sign of a two-endpoint difference.

For each pair and input, call the order sensitive to these three load settings only when at least two resolved signs disagree. Call it stable on this menu only if all three resolve to the same sign. Report incomplete or unresolved comparisons explicitly. Show all six individual delays and their sample intervals, the matched modular minus original differences and changes in Direct minus Neural. Do not replace an inconclusive result by adding a further grid. This test estimates no absolute clock limit, capture probability, yield or physical ranking.
