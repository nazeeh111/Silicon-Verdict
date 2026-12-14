# How much room is there for fill in the new two-tile blocks?

Use the exact base, exchange and masked-product GDS archives. The first two full rule inventories each show global Metal2, Metal3, Metal4 and TopMetal1 density markers. The base Metal2 area and both geometric upper bounds are known. This is a follow-up engineering check. It has no role in choosing the original layouts or replacing their forecasts.

1. Read Metal2 directly from each binary stream and sweep its union along x. Independently decompose the union with KLayout in a fresh build. Both readers must agree on the drawing, raw rectangle inventory and integer area. Compute the [two conditional bounds](../density/plan.md) using the respective rectangle and spacing assumptions. An upper bound above 35% is inconclusive.
2. Preserve every source byte. Apply the [two-direction rectangular placer](../density/placement.md) to each separate copy. Start with the more restrictive dimensions. Report the first admissible policy per layer and any fallback, including shortfalls. Do not combine a permissive placement with a stricter upper bound. Recover all rectangles from the inserted stream and verify their areas and hashes.
3. Run the unmodified IHP deck including density and antenna and compare hierarchical LVS against the original schematic and both deliberate mutations. Require the actual runner status and marker inventory. Keep every marker. A full test also checks that removing the insertion produces the original bytes.

A diagnostic stream stays separate even if these checks pass. The actual carrier, accepted fill policy, inter-block loading, post-fill extraction, timing and submission decision remain open. No entry here authorizes submission, spending or testing.
