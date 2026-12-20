# Wire-level transfer study on the repeated carry layouts

These four layouts combine the isolated bypass branch and longer reference chain with two copies of each adder. The designs and all results of the [first four-layout analysis](carry-plan.md) are known. The two 64% layouts already have lower signed sums of extracted capacitors under fill. At this registration the 60% extraction jobs have been requested. No wire reductions for the new layouts have run. This is an engineering transfer test on related designs with a shared process and extraction model.

Use the exact first detached copies under `manufacturing/panels/<mode>` for carryjoint, carryflipjoint, carryjoint60 and carryflipjoint60. They follow the existing strict-then-manual selection rule. Keep the strict-only scan experiments separate. Include both the original signal placement and its reversed assignment. Retain the reversed 64% fanout exception as an exclusion in the electrical results.

## Question and forecast

Apply the same topology, coordinate, terminal, path membership, unit and network checks as [the earlier protocol](carry-plan.md). Reconstruct all three SPICE texts and independently recompute their signed sums. Match the terminal graph to the placed netlist including all antenna diodes. Test the gate, transistor-width and terminal-swap mutations. Use all 3,264 directed result and reference paths per layout, including both modes, both launch signs and all three timing corners. A wire counts once in each applicable population per layout. Report overlaps.

Predict both positive and negative changes on the result-wire population on **each** of the four layouts. Predict that each contains at least one positive change on a clock net and at least one on a calibration net. Show exact ties. Report the fraction of result wires with a positive change and the largest absolute difference for every layout even if a forecast fails. Do not infer the direction of a wire from the sum over the export.

The primary change is isolated fill minus bare with charge-conserving floating nodes, solved exactly over the decimal export. Retain the two alternative boundary conditions and the drawing-purpose positive control separately. No quantitative bridge to propagation delay, energy or fabricated silicon is assumed. All original layouts remain on hold.
