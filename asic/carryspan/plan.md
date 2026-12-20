# Can one smaller instrument cover the relevant paths?

This follow-up uses the [original four 32-bit circuits](../carryline/plan.md). It was designed after inspecting both large layouts and their timing and path results, and the first repair's electrical reports. There are no device data. This registration precedes generation, mapping and routing of the new instrument. Publish input hashes separately before running the hardener.

## Motivation

In the original eight-lane pair, all 180 adjacent tap differences were positive, yet 42 of the 48 method maxima by sign lay beyond the last reference. For all six rising-carry views, the largest reported path for bit 31 in every lane required that result bit to rise. Complementary operands force it to fall. A path-wise logic check also found no common robust complementary witness on the bypass at bit 31. An apparently well ordered sensor, a toggling endpoint and a bypass selector were individually insufficient.

## Fixed changes

Use one 1×2 IHP SG13CMOS5L block per assignment. Use Direct, Neural, Skip 8 and Stagger in that order, then reverse the order. This gives one copy of each per block and two implementations per program across blocks. It sacrifices same-block repeats. A slot change alone does not guarantee a particular physical displacement. Keep the published carry programs, 32-bit width, single ordinary 125 ns clock, programmable operand A and separate Q words, private and broadcast loading, next-edge capture and serial byte readout. Stage numbers are counted from the carry register outwards.

* Extend the data line through stage 140. Keep the dedicated buffer at stage 112. Record stages 104, 107, 110, 112, 115, 117, 119, 121, 123, 125, 127, 129, 131, 133, 136 and 140. This changes the spacing and the covered range.
* Use two explicit standard-cell AND gates after the fork buffer. Only the arithmetic gate may propagate the transition in normal operation. Only the copy gate may propagate it in bypass. Hold the selectors before launch. Keep the raw arithmetic and bypass values. A common delay cannot remove unequal branch loads or mux arcs.
* Start from the original constraints with a placement target of 64%. Use the original 45 µm clock buffer spacing, routing and timing margins, with no new timing exceptions. If either block fails its physical or electrical checks, rerun both with the original 72% placement target. The first pair stays in the record. Any further change needs a separate study. A macro check does not authorize fabrication or establish integration clearance.

## Inputs and policies

Keep the 32 original unconstrained A,Q draws as the reference. For the original 36 stress and example values of A, include both Q = A XOR FFFFFFFF and Q = A XOR 7FFFFFFF. Exercise the resulting 104 pairs under each carry polarity and both arithmetic and bypass. Also exercise 128 independent-word control trials in each assignment. Weight reference draws separately from diagnostic inputs.

For fixed A, toggling sum bit 31 by changing carry alone requires all 31 lower operand columns to propagate. There are two possible values of Q for this. If the requested result transition has the same sign as carry, use Q = A XOR 7FFFFFFF. Otherwise use Q = A XOR FFFFFFFF. Apply the rule using only the reported source and endpoint signs. This choice does not depend on a measured discrepancy.

Score the two same-input trials separately. Also compute the smaller set of broadcast trials from those two needed to cover all selected bit-31 paths in each layout, corner and polarity. Quote simultaneous coverage only if a single **common** Q works. A lane-specific choice has a different interpretation. Where the sign requests conflict, compare that separate diagnostic against both broadcasts. A Boolean witness requires every reported pin transition and stable side inputs. A logic certificate cannot prove a physical transition. Keep an empty support even if a different path to the same endpoint works.

## Predictions for the first eligible pair

1. **Density and cost.** Both initial layouts will pass the macro flow and precheck, have no reported fanout, setup, hold, slew, capacitance, antenna, route DRC or LVS failure, and preserve the 140-stage line, both isolated branches and the intended 206 bits of state. At current academic calculator rates, two blocks with three shared kits would cost €1,265 versus €1,585 for two 2×2 blocks with three kits. Eligibility, contiguous space and package contents remain unconfirmed.
2. **Observability.** For all 48 combinations of layout, corner, sign and lane, the bit-31 arithmetic path chosen by STA will have robust support for every A under the sign rule. Predict robust support in bypass for every A,Q at all 128 result positions, for each sign and view. Check the two populations of size 2³² and 2⁶⁴ symbolically, plus the actual registered panel. A pair of successive tests cannot count as one simultaneous launch.
3. **Calibration.** Predict strict static tap ordering for all 12 traces. Predict all 48 worst arithmetic periods by method and sign, over all 32 endpoints, will lie strictly between the earliest and latest tap, with both gaps larger than 50 ps. Check independent delay-file ordering with and without cancellation of shared arcs. Keep any conflict or unresolved sign.
4. **Choice.** Predict Skip 8 has the lowest worst required period, after maximizing over both polarities and all bits, at both typical views. Predict Neural requires more time than Skip 8 in all six views. Publish every paired contrast, any layout reversal, absolute selection loss, loss relative to the minimum and sensitivity to opposing 25 ps perturbations. Keep the threshold screen of 20–100 ns and compare with the nonmeasurement ceiling.

Report inadmissible attempts by reason. No physical release, sample, clock delivery, cost commitment or external validation follows. The new layout changes several factors together. A result can support a prediction about this instrument without assigning a causal effect to any single change.
