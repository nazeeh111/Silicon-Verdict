# Do the four old-versus-new forecasts predict stored values?

This is a selected, prospective circuit-model check. The [eight digital comparisons](../stored/) are known, as is the older guarded analysis. During replay of the repaired guarded experiment we have seen wide and central outcomes, including a split between copies. We also know that the new 2×2 outline changed the SDF forecasts. No voltage results for the four inputs below have been examined. Use the two original Johnson 1×2 layouts, with their original drawings and nominal routing parasitics. Do not substitute the larger layout.

## Targets

Take every stored-selector trial with a nonempty **joint** interval after the 25 ps radius and zero additional data reserve. The reserve of 250 ps produced an empty population. The old-value test is a sufficient digital condition. A simulated failure at the published midpoint is informative even when both digital views agree. Do not search for a better midpoint. Use the exact half-sum of the interval endpoints in femtoseconds, separately by layout, contrast and corner.

| Function | Alternative | A,B → A,B | Observed bit | Expect new in | Expect old in |
|---|---|---|---:|---|---|
| 3A + 5B | Ripple | 43,76 → 43,77 | 7 | Direct | Ripple |
| 3A + 5B | Graph | 59,16 → 57,16 | 7 | Direct | Graph |
| A − B | Prefix | 128,0 → 128,4 | 7 | Prefix | Direct |
| A − B | Graph | 0,16 → 0,0 | 4 | Direct | Graph |

A cell is one comparison at one of FF, TT or SS, in the [earlier voltage and temperature pairings](../aperture/plan.md). Score all 12 cells and all 48 readout bits in lane order, direct copies first. Count all four comparisons requiring agreement at all three corners. Also count cells with a split within either pair. The fixed baselines are all new, all old and the exact reverse of the proposed order, on the same 12 cells. A split cannot count as successful separation. No resampling of devices or claims about process variation. If data are absent withhold aggregate scores. If a control fails retain the cell in each denominator and award no credit. Publish the forecast and all deck digests before requesting any solves. Never condition which experiment to run next on a favorable result.

## Electrical scope

For each case use the least sequential predecessor closure of the four target registers, the two active XOR references, the active echo bit when A changes and all 16 physical Johnson monitor bits. Include all input and clock networks in this closure, the distributed nominal RC, coupling within the closure, grounded cut couplings and Liberty pin loads at cut sinks. This leaves out simultaneous switching from the rest of the circuit, the carrier, package, variable supply and inserted metal. These restrictions limit interpretation of either result.

Use the [corrected command sequence](../aperture/prime.md), with 1 ns final prime high and exactly two probe rises and two falls after the command at 65 ns. Verify the external deck separately. Retain every register clock and Q, all four D traces and the macro clock. The first rising edge is at 73 ns. Hold each probe high for half its period. Ports use 50 ps ramps. Test four conditions for each cell. Run 8 ns positive controls both with default initialization and with the all-high Q starting hint. Run the midpoint with 8 ps maximum step and relative tolerance 0.0001 and again at 4 ps and 0.00002. Preserve the existing tolerances and ngspice configuration. If the simulator cannot complete, retain the failure separately. A retry must preserve input and solver settings and document the infrastructure failure.

Require the [timing, static state and convergence checks](../aperture/continuity.md) on the actual retained register list. Apply the stricter recorded-waveform audit to **all four** records as the primary criterion, including the external clock sequence. Require a definite old Q before launch, one directed arithmetic D transition, all active references and nontarget states correct, correct high/low widths, no premature or repeated Q changes, and stability for the last 1 ns. Initialize checks at 72.5 ns and end at least 5 ns after the second active edge. At 8 ns require all four new bits, agreement under the DC hint, unchanged signs of the two matched arrival differences and movement no larger than 5 ps per lane. Require identical classifications between the two central numerical variants. Report any signed changes and crossing differences separately. Reparse raw voltages independently. Missing reports, mismatched rows, altered commands or incompatible digests fail replay.

A pass supports the stated bit in these numerical models only. A pass cannot validate a full timing window, frequency, layout eligibility, die-level performance, or a physical measurement.
