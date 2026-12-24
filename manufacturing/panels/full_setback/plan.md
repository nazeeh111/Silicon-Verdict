# Can the last one-tile layout also keep a full perimeter?

## Starting observation

We selected `carryflipbase` after the [fixed strip search](../tile_edge/). With a 420 nm setback its best merged Metal2 coverage was 10,928.107575 µm². The threshold is 10,961.425440 µm². At a 400 nm setback it passed the geometric test and separate checks. We have read the previous trials, edge cases and island counts. No new placement in the search below has been evaluated. This is directed engineering on an observed shortfall.

## Locked target

Use the [earlier six-layout controls](../tile_edge/records/report.json). Keep every routed shape and the complete three other fill layers. Change only the separate diagnostic stream's Metal2 fill. Use rectangles with each side 1 to 5 µm on a 5 nm grid. Require 420 nm Euclidean separation to other islands and to drawn Metal2, and at least 420 nm to the layout boundary **on every side**. No clipping the layout, boundary exceptions, fragmentary shapes, width-rule changes or area credited beyond that extent. Use integer nm², including exactly 5,212,009,100 nm² drawn in the 202,080 by 154,980 nm block. Require total coverage of at least 35%. No rounding up a near miss.

The manual interpretation remains conditional. The [stricter class](../tile-repair.md) has a separate impossibility result. None of this resolves the technology rule discrepancy.

## Search and selection

Reconstruct the 420 nm merged endpoint and verify its hash. Try replacing groups of neighboring islands together. Start with configurations split by an axis-aligned cut and optional perpendicular cuts in each part, allowing up to four rectangles. Include smaller counts. Compare with the earlier one-line and two-island moves. Also test Euclidean diagonal separation, and allow alternative searches and starting points while developing the method. Check the inner solver against exhaustive small grids before relying on it. This is an adaptive search. Log which variants ran, starting hashes, best areas including unsuccessful attempts, accepted moves and deterministic reproduction instructions. Do not claim an optimum outside any exactly solved subproblem.

Use area as the objective. Keep the incumbent on an equal-area tie. Select the first frozen geometry reaching the target, or report the best failed attempt if the search is exhausted. Freeze the choice and its solver before invoking the carrier tools. Do not choose among electrical results.

## Independent checks

1. Rebuild from the archived GDS and earlier sweep inputs. Verify integer bounds, area, spacing, layer-purpose codes and reversibility of the insertion independently. Cross-check on a different operating system. Test violations of boundary distance, diagonal separation, size, grid and preservation of the source.
2. Recheck the six-layout neighbor model for a new geometry, including reflections and self pairs. A bare conductor on a hypothetical abutting boundary must also stay at least 420 nm from the new Metal2 islands. This says nothing about intrusions into the block.
3. For a selected copy run the pinned process checks, including maximal, density and antenna rules, device correspondence, both faulty controls and separate extraction of the bare, fill and drawing-purpose variants. Compare to the earlier bare controls and preserve any errors. Do not relabel old timing or capacitance data as measurements of the altered geometry.

Every outcome is a separate diagnostic with **HOLD** status. Do not alter an original submission archive, place an order, allocate space, submit for manufacture or state that a measured chip exists.
