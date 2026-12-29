# An exploratory boundary check for the two residual Metal2 failures

The [first 27a results](process-results.md) stand unchanged. Only the two Neural-first layouts with residual M2.j markers enter this follow-up. The question is how far from the boundary the fill can stay in a finite geometric search. No electrical result enters the selection. A positive result cannot change the original failure or authorize integration.

## Search fixed before this run

Use the exact failed Metal2 proposals as the starting points. Keep the 5 nm grid, all drawn geometry, every other layer's fill, the 202.080 by 154.980 µm boundary and the 10,961,425,440 nm² target. Allow 1 to 5 µm rectangular islands and maintain at least 420 nm Euclidean separation from wires and other islands within each layout. These limits use the existing manual interpretation. The setback to the edge is a separate variable.

For each layout, run the [unchanged line solver](../../../../manufacturing/panels/perimeter/strip.cpp) from the same starting point at setbacks of 420, 210 and 105 nm. Each search performs four cycles over two axes. Keep all pass counts and terminal rectangles. Test all 64 setbacks in descending 5 nm steps from 420 to 105 nm.

1. Start with the existing set. For each setback, clip the three final sets to that boundary. Drop rectangles with either remaining side below 1 µm.
2. In descending order of original setback, merge each clipped set with the current one by [bipartite maximum weight selection](../../../../manufacturing/density/combine.py). Keep the previous placement on equal area. Carry the best set forward because a smaller setback permits it.
3. Verify the actual rectangles after each step of the boundary scan. Keep the **largest tested setback** reaching the target or the final incumbent on failure. Continue the scan after the first success to retain all outcomes. The procedure gives no global optimality or impossibility guarantee.

## Checks and consequences

Recover the original GDS bytes by removing the insertions. Check both fill and drawing purpose controls. On the selected geometries and the unchanged four passing proposals, test all 36 ordered pairs including self, eight abutting directions and four reflections of the second layout. Report any sub-420 nm fill-to-fill or fill-to-wire gap and the additional separation needed along that direction. This narrow Metal2 check says nothing about unknown wiring at the carrier boundary. Setbacks below 420 nm need a separate clearance argument even when every comparison passes.

Record all choices before considering new standalone rule checks, device comparisons or extraction. No timing transfers to the modified streams. Authorization remains **HOLD**.
