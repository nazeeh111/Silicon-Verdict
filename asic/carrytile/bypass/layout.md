# Routing experiment for per-lane inversion

## Question and controls

The two new inversion selectors have [passed the mapped state proof](records/maps/proof.json). The earlier D-series numbers come from routed timing models. No device has been operated. This separate experiment asks whether the new control can be routed on one tile and how much the instrument itself changes the predicted ranking.

Hold the Direct and Neural source graphs fixed. Cross their two lane orders with two version E variants for four independently hardened 1×1 blocks. The tagged variant retains the broadcast bypass. The matched variant uses existing setting bits 4 and 5 to select the two bypass polarities. Both use the E status nibble and the same supplementary 32 checker trials. A functional setting of 9F with a falling launch distinguishes the variants. D-series kits, previously mapped netlists and other placements cannot fill a missing cell of this comparison.

Use the [pinned IHP SG13CMOS5L flow](../../../.github/workflows/recurrence.yaml) and the inherited clock period of 125 ns. Request 82% initial placement density for every arm. A lower target can be ineffective when the feasible minimum is higher. Retain warnings and congestion adjustments. Record the actual implementation and evidence even if the target cannot be honored. Keep the same official project name and pin map. Identify each layout by full source, netlist, GDS and extraction hashes.

## Predictions made before routing

1. Predict completion of all four macro builds, all ten prechecks and the version E gate test. Require 576 trials, 16,704 byte comparisons and 18 guard checks on each. Require the all-state proof at 142 register inputs and 24 output bits, the common delay path through stage 112, both isolation gates and the same 16 tap indices on every routed netlist.
2. Predict no new fanout, capacitance, transition, annotation, routing, setup or hold failure. Count any missing or violating arm as a failure of the complete prediction. A precheck result has the scope of its deck. Report a black-box LVS match as such. An integrated shuttle decision would need the accepted power, fill, boundary checks, new parasitics and the submission authority.
3. At the typical library corner predict that Direct has the smaller worst arithmetic period by more than 50 ps in the original order and Neural has the smaller period by more than 50 ps in the exchanged order, in each version E variant. This extrapolates the previously reported D-series order reversal to new placements. The period for one implementation is the maximum required across its 32 data endpoints and both launch polarities using the common arithmetic enable. Use a strict 50 ps margin. Keep smaller gaps and ties visible. Report the same comparisons for the fast and slow corners without changing the test.
4. The engineering control checks the computed launch and capture directions under each fixed selector. At minimum report the original uninverted control in both versions. Where possible, also query all four polarity settings with separate case analyses under the same parasitics. Distinguish a timing engine's worst path from a sensitized measurement. A global timing pass alone cannot answer these comparisons.

Retain the first design result of every arm. Repeating an interrupted runner is permitted only at identical project and tool inputs, with the earlier record retained. Changing placement target, design, floorplan, tool or supply creates a separate experiment. Do not select among successful runs. Neither an observed ranking nor a small cell cost identifies a causal role for the XOR gates alone. Placement and routing may change throughout the chip.

## What is authorized

This experiment uses the existing manually dispatched public GitHub workflow for layout and checks. All four projects remain on **HOLD**. No fabrication service, shuttle registration, purchase or lab operation is part of this workflow.
