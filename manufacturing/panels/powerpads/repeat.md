# Can repeated extraction distinguish an enclosure change?

Prospective software repeat, 27 December 2026 UTC. We have seen the [two separate checks](README.md) and know that the intermediate capacitor count on the identical input changed by five. We have not run this eight-extraction sequence. This is a repeatability check with known reference exports. It cannot estimate chip-to-chip variation.

## Lock inputs and order

Use one fresh runner and one Magic process per extraction, with the carrier PDK, tool revision and scripts of [the original run](records/receipt.json). Reconstruct both controls from the [frozen selection](selection.json) and verify their hashes against that run and the earlier [third-series case](../full_setback/third-series.md). Keep the same placement, routing, library and tools. A denotes original via enclosures and B the 91 enlarged enclosures.

1. Without fillers, extract **A B B A**.
2. With the identical set of separate-purpose fillers, extract **B A A B**.

Each sequence balances the mean position of each design. Within a block the two same-design comparisons span one and three intervening time steps. Between-design comparisons use one or two. Order balancing alone does not remove nonlinear drift. Do not pool the bare and filled blocks. Do not include the drawing-purpose diagnostic in this test. Do not drop a run or replace a disagreement. Keep failures visible.

## Decisions

For each extraction retain the top-level EXT rows selected by the established [reader](../../extraction/repeat.py), with duplicates, as a sorted base and lossless multiset changes. Keep the exported SPICE text once per distinct digest. Retain all eight receipts, the version and geometry fingerprints and the order. The independent reader must reconstruct every multiset, recheck its sorted digest and counts, verify the SPICE inventories, and recompute all six comparisons per block directly from the signed changes.

* **Exact repeat.** For each of the four within-design pairs predict different EXT multisets but byte-identical SPICE text and identical capacitor terms. Also compare every export against the prior retained output for that GDS. Report each disagreement individually. A changed intermediate stays a failure of the earlier exact-repeat expectation.
* **Geometry contrast.** For each pair count the multiset symmetric difference of EXT capacitor rows. A replaced value counts as one removal and one insertion. Predict that the smallest between-design distance exceeds the largest same-design distance in each block. Report both values, the difference, the paired distances, and any change to other tracked EXT records. Summarize endpoint changes after grouping printed capacitances by unordered node pair with exact decimal arithmetic.
* **Export contrast.** For each pair use the same distance on printed SPICE capacitor terms with multiplicities. Predict zero within-design distances and positive between-design distances in each block. Confirm the signed difference in sums of printed terms, B minus A, against the two previously observed differences (+2.19985 fF bare and +2.02548 fF filled). Report both term and text disagreement even if a rounded total agrees.

The contrasts are descriptive. Shared inputs make these comparisons dependent. Two repeats cannot establish stability on other runs or prove a mechanism. No timing, load, energy or independence claim follows. Leave all layouts on hold regardless of results.
