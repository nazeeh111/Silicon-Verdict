# Can the original one-tile copy reclaim its edge?

The original [two-island search](../pairing.md) reached 34.666639% at a 420 nm perimeter and 35.033751% at 210 nm on Metal2. This adaptive follow-up keeps both originals, the other metal layers and every existing conductor fixed. It explores an isolated diagnostic copy under the conditional manual interpretation of 1 to 5 µm sides, 420 nm Euclidean clearance between actual shapes and a 5 nm grid. The larger minimum in the technology parameters remains unresolved. Retain the 420 nm result even on failure. This cannot be used to declare a foundry waiver or approve a design.

## Decomposition

One grid unit is 5 nm. An island of integer width $w$ and height $h$ contains $(w-199)(h-199)$ possible lower left origins of a 200 by 200 minimum square. Those origins form a contiguous rectangle. Conversely, the union of a rectangular set of allowed origins of size $r$ by $s$ is an island of size $r+199$ by $s+199$, subject to the side limit. A forbidden square origin lies inside the fixed metal expanded by the minimum square and the strictly excluded part of the 84-unit Euclidean clearance disk. Horizontal or vertical touches at clearance equality are legal in this exercise.

A preliminary decomposition found many connected regions of eligible origins. A single component can contain hundreds of occupied islands. Solving each independently might place conflicting rectangles across different regions. Use a conditional optimization with all nonselected islands retained as obstacles.

Select the row of elementary cells with lower y-coordinate $L$. Remove all islands with bottom at or below $L$ and top strictly above it. Their replacements must cover this row. Every pair of replacements must have a full 84-step horizontal gap. Fixed rectangles lie above or below, so each can only clip possible vertical extents from one side. Include every original metal obstruction, even one crossing the row.

At each column $i$, store the number of consecutive available origin columns ending there for each vertical position. A monotone stack finds maximal runs of heights at a fixed minimum width. Keep runs that can contain the chosen row after the 199-step extension. Cap the dimensions at 1,000. A suffix maximum gives the best height for every eligible width $r$ of origins. A rectangle occupying origins $i-r+1$ through $i$ has left edge $i-r+1$ and right edge $i+200$. The last permitted origin column of a preceding rectangle is $i-r-283$. Compare each candidate plus the corresponding earlier prefix optimum against the previous prefix optimum. This dynamic program optimizes the row condition. The multirow sweep itself is a heuristic.

## Search and independent checks

During development we examined the 420 nm input and early sweep gains. The search is an engineering refinement. It has no blinded scientific endpoint. Test the row solution against exhaustive enumeration of all legal tiny rectangles and a separately written interval scheduler on 200 deterministic random layouts. Compare with a seeded rectangle too. Keep the exact shape and clearance constraints at full scale.

Start a separate sweep at each archived boundary condition. Use four passes, horizontal then vertical, offsets 100, 147, 194 and 41 steps at a 200-step pitch. Reverse alternate passes with opposite directions on the two axes. Accept only strictly larger area. Check both completed assignments by a separate integer verifier.

Clip the 210 nm solution on each side at every grid setback from 210 through 420 nm, dropping rectangles smaller than the minimum. The clipped shapes remain subsets of valid originals. Combine each resulting pool with the 420 nm solution by maximum weight bipartite independent set. The optimum is exact **within the two retained pools**. Retain every area and placement hash. Select the largest tested setback meeting 35%, even if it stays at 210 nm. A failure of the 420 nm sweep does not establish impossibility. No change to earlier results is allowed.

Insert only the new polygons on a separate copy. Recover the original GDS by deleting the added records. Run full standalone rules including density and antenna, device comparison with two negative controls, and Magic extraction on the bare, selected and drawing-purpose control streams under the pinned 27a carrier PDK. Retain any violation. No post-fill delay, timing closure, integrated density, unrelated neighbor clearance, wafer variation, package behavior or operational qualification follows from this protocol.
