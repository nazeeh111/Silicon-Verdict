# Can a rail measurement distinguish two lanes?

The [measurement contract](../../bench/README.md#optional-differential-rail-energy) compares a two-pulse transaction against one that reloads the original operands. Much of the clock and counter activity can be common to both. The experiment below asks how large a *modeled change in charged load* might remain after this subtraction. It does not measure energy on a device. No measured power claim, equipment setting or release decision follows.

## Fixed scope before scoring

Use the delivered-format engineering netlists and nominal SPEFs for the four two-tile study packages with repeat builds. SV1 is the primary layout. The others are sensitivity checks on known designs.

| Layout | Command for this analysis | Monitor |
|---|---|---|
| Reference | Single-lane 6 | Binary |
| Counter two | Single-lane 6 | Johnson |
| Dual | Single-lane 6 with the other mode disabled | Johnson |
| Toggle AREA 0 | Single-lane 6 with the other mode disabled | Johnson |

Use the exact [383-transition workload](../../manufacturing/predictions/workload.json) with SHA-256 `150c74f3d438824861d8437394bf37db71af945f874eb1e98760a2c0e1eb0074`. Retain all twelve DUT lanes 2 through 13, two copies per recipe, all four layouts and one active and one quiet transaction per vector and lane. The electrical and timing control exclusions remain in force. The two pulses in this analysis are slow functional stimuli, not a sweep. Never pool or count these layouts as devices.

For each transaction observe settled logic before the two clocks, then after each rise and fall. Keep command, address, enable, reset and UI fixed through both periods. For active, use A0, B0 then A1, B1. For quiet, program A0, B0 twice. The physical bench must later bracket recharge and verify that its window excludes programming and readout. Use the actual controller for verification. A high sensitivity to logic outside the datapath or the delivery planes argues against attributing supply energy to the candidate alone.

## Score

For net n, let N be the count of settled 0 to 1 changes over the four substeps. Form the ideal-source charging proxy `sum(N × C × V²)` with V = 1.2 V solely as the typical library convention. Capacitances are in pF, making the expression a pJ quantity. Report femtojoules for readability. This score includes both clock edges and register transitions. Include the Liberty scalar input loads once since these SPEFs explicitly exclude pin capacitance.

Primary convention adds each net's reported SPEF total to the input pin load. For sensitivity, use only explicitly grounded SPEF terms with the same pin loads. Real coupling depends on both neighbors and relative time. Neither convention is a guaranteed bound. Both omit analog slews, short-circuit and internal cell dissipation, glitches between settled snapshots, leakage, external package and board capacitances, rail losses, and recharge dynamics. A power estimate from a different time window is not comparable. Preserve the unit labels and model identity.

* Compute active, quiet and active minus quiet for each lane. Average over the same 383 transitions, reporting both copies separately. Compare against the steady clock network contribution and the switching in the combinational fan-in of that lane’s capture register, stopping at flip-flop outputs. That cone includes any integral input gating and buffers.
* For each Direct versus alternative comparison record the signs of the two matched mean differences. Withhold a common order when the signs disagree. Compare both capacitance conventions. Report negative per-vector contrasts as they occur. Do not select representative vectors after seeing the response.
* A pair of matched active-minus-quiet differences involves four windows. Under a worst-case independent bounded uncertainty u per window, both replica differences must have the same strict sign and absolute magnitude greater than 4u. Report the exclusive ceiling on u under the model. No precision is assumed achievable, and averaging does not remove bounded systematic error.
* Verify the settled values or transitions on all modeled nets against a separately compiled, uncut standard-cell model. Require agreement with the armed stimulus, exact capture outputs and the counter. A deliberately corrupted result must fail. Missing inputs or unresolved signals must fail closed.

This is a finite sensitivity analysis. The library corner and level conventions confer no approval to apply voltages, access instruments or energize a board.
