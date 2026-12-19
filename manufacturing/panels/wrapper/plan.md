# What does a whole die add to an isolated density test?

The [standalone calculation](../carrier/) concerns the original Metal2 plus the two carrier square sizes. A final die can have additional routes and completely different density windows. Use two external layouts as a separate engineering reference. Neither contains a Silicon Verdict project. No measured hardware performance, production qualification or approval follows.

We inspected the upstream descriptions and know that the older project reports a passing density check. The following extraction is a descriptive audit. Keep incompatible process generations separate.

| Input | Identity | Geometry |
|---|---|---|
| Historical release | [TT2609](https://github.com/TinyTapeout/tinytapeout-ihp-26b-foundry-submission/tree/7051f47c67e9f31c6e9412aa0c93537aace6b71d/release/v.1.0.0) from [26b](https://github.com/TinyTapeout/tinytapeout-ihp-26b-foundry-submission/blob/7051f47c67e9f31c6e9412aa0c93537aace6b71d/doc/Specification.md) | SG13G2, nominal 3.60 × 5.00 mm |
| Current assembly example | [27a build 50244284152](https://github.com/TinyTapeout/tinytapeout-ihp-27a/actions/runs/50244284152) at [8e9bd6d](https://github.com/TinyTapeout/tinytapeout-ihp-27a/tree/8e9bd6dfdeb0b20350fbf483af4aee0241e705fd) | CMOS5L, nominal 4.47 × 5.70 mm |

Run this audit only on the identified public, pre-existing layouts. The archive named `foundry_submission` is a read-only input from Tiny Tapeout. Its name does not establish that this example was submitted. Only the expected OAS member and separate public index are read. Verify exact file sizes and hashes. The published artifacts have a scheduled expiration in March 2027. A missing or inaccessible input is a limitation. Never substitute a later revision silently. The historical file is a pinned Git object. Publish aggregate area tables separately from the upstream design files.

## Evaluation

Use the [CMOS5L density code](https://github.com/TinyTapeout/IHP-Open-PDK/blob/04d45a1494e8f6d3337971e7105ee6b456ad9d38/ihp-sg13cmos5l/libs.tech/klayout/tech/drc/rule_decks/density.drc#L515-L551) to define a common descriptive measurement of Metal2. Compute the union of 10/0 and 10/22 minus 10/24. Also record each raw region and the drawing minus slits. Area attributed to fill is the increment over this drawing. It need not equal the separate 10/22 area.

1. Measure within each nominal rectangle anchored at die origin. Keep the actual boundary purposes and extents. A mismatch means the nominal ratio cannot stand in for the deck ratio.
2. Partition the nominal rectangle into 400 µm squares with clipped edges. Recount complete 800 µm windows on the original polygons at a 400 µm step. Compare with sums over four pieces. Report integer database-unit rounding differences. Ignore incomplete windows only for this comparison. The official boundary handling and rule execution remain separate.
3. For each die retain all top-level instances with the `tt_um_` prefix and an exact 202,080 × 154,980 nm bounding box inside the nominal area. Count sizes and positions. Empty sets are possible. Keep the anonymous box totals. Ignore project names. In addition, for 27a alone report all 320 virtual regions defined by the [checked coordinate fixture](../carrier/). These may overlap parts of larger designs or empty positions.
4. Compare the fractions above and below 35% on each scale. Describe local counts for the 25% to 75% window reference. A fixed rectangle is not a self-contained DRC chip. There is no substitution of new geometry or replay of the fabrication run.

The acquisition uses public, hash-checked inputs only. The geometry step runs without a repository token. The manual jobs generate no design files for submission.
