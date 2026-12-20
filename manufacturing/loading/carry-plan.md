# Does a smaller capacitor total mean every path wire has a smaller load?

This is a diagnostic reanalysis of the [delayed carry fill experiment](../panels/delayed.md). The four bare, filler and drawing-purpose SPICE exports already exist. Their signed capacitor sums are known. The sum decreases under isolated fill on every layout. Previous [filter results](README.md) showed both signs at individual pins. Freeze the following question before reducing any of these four networks. No part of the analysis establishes signoff loading or a silicon effect.

## Population and predictions

Include carryspan, carryflipspan, carryspace and carryflipspace. Use the registered OpenSTA paths, ff, tt and ss, both signs, both controls, every Q lane, every bit and all 16 calibration taps. Include the source and destination clock nets. Preserve the endpoints and lane numbers. Keep the multiset of paths in a membership record. Count each distinct intercell net once within each named population and identify overlap. For the primary test pool **all result data paths** in a layout across directions, corners and controls. Exclude calibration-only and clock-only wires from that test. Report calibration and clock groups separately. Do not select paths by whether they change.

Predict that each of the four layouts contains at least one result wire with a positive and at least one with a negative reduced-load change under filler relative to bare. Require both directions independently in every layout. Also show zero changes. Use the [existing passive-network calculation](plan.md). A drawing-purpose control is deliberately unsuitable for fabrication.

## Calculation

Bind every directed hop at both ends to the powered schematic. Reject a missing pin or inconsistent net. Expand the placed cells and recover a one-to-one, port-preserving correspondence to the extracted transistor graph. Check dimensions, multiplicity, gate, bulk and source/drain connectivity and reject the gate, width and state-terminal correspondence mutations. Repeat on all three exports. If graph matching is ambiguous, withhold that layout and disclose the failure.

For one source wire at a time set an incremental voltage of one on the wire and zero on every other transistor-connected node. Enforce zero incremental charge on each capacitor-only node. Preserve the original decimal precision. Solve by integer interval iteration and check the bare and filler solutions against rational elimination. Include direct ground and disconnected components. Verify the control with the interval method. Never interpret a near-zero interval as an exact tie. Report exact arithmetic signs only on the rational comparison. Retain the full source and membership identities, the compact projected networks, all wire values, and the count and magnitude summaries.

This is a lumped small-signal diagnostic with fixed boundary conditions. The public model may omit physical paths through floating metal. A wire can belong to many paths and the trials are not independent. Do not add effective capacitances to an existing SPEF or translate a change into path delay, manufacturing yield, energy or an improvement claim.
