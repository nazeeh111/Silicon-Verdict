# Separate fill and capacitance checks for both one-tile layouts

The [four-program design](../../asic/fourway/plan.md) has four markers in each standalone run. Apply the existing [geometry procedure](plan.md), the shared integer [placement rules](../density/placement.md) and the [matched extraction comparison](extraction.md) without changing the locked payload. Both one-tile layouts use a 202.08 × 154.98 µm domain. Use `--single` for this pair. Keep both the strict and the manual upper bounds and the first placer outcome. Preserve the original even if a changed copy passes the full deck.

The original DRC metadata and the matching GDS and schematic checksums are in [four](../../asic/fourway/silicon-checks/four/) and [exchange4](../../asic/fourway/silicon-checks/exchange4/). Early runner jobs [49741816195](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49741816195) and [49741821307](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49741821307) stopped before standalone rule evaluation because the validator lacked the one-tile design names. The subsequent runs identified both footprints and kept the original decks, geometry and mutation controls.

```sh
python3 -m manufacturing.panels.bounds --single --fetch
python3 -m manufacturing.panels.check --single --raw
python3 -m asic.accumulator.devices four
python3 -m asic.accumulator.devices exchange4
```

Use the `fill-demo.yml` workflow with `panel_four` and `panel_exchange4` to reproduce separate copies. Confirm the original GDS digest after stripping the additions, full marker inventory including density, the hierarchical schematic match and rejection of connectivity and width mutations. Extract original and modified copies independently. Keep the drawing-metal sensitivity case out of the manufacturing inventory. No action grants fabrication permission. An isolated diagnostic never substitutes for timing on the final assembled layout.

## First diagnostic

The geometric bound applies to **metal 2**. In the primary and exchanged layouts its strict upper bounds are 28.735% and 29.690% respectively, below the 35% target. The manual bounds are 37.947% and 38.551%. These are upper bounds for axis-aligned rectangular islands with the stated exclusion rules. They neither prove that a layout exists under the manual assumptions nor rule out a different kind of fill. The short subject for the bounds commit mistakenly said top metal.

The first 25 nm heuristic reached 33.085% and 33.580% on M2. Both isolated copies retained one M2.j marker. M3, M4 and TM1 now passed the standalone deck, with TM1 at 32.013% on both copies. Rejection of the two defective schematics and the correct hierarchical match were reproduced on each. See the [primary record](four/density.json) and [exchanged record](exchange4/density.json). Keep the failed attempts in all subsequent assessments.

## Extraction and second attempt

The three-way extraction on the first copies compared bare GDS, filler and drawing-metal controls. The [primary](four/response.json) capacitor-value multiset lost 15,079 entries and gained 12,637 with filler. The [exchange](exchange4/response.json) lost 14,891 and gained 12,426. Element identities, multiplicities and signs matter. Even the sum of printed values moved from 17,117.57764 to 17,055.02131 fF and from 17,468.29150 to 17,408.24717 fF respectively. These sums are diagnostics of this extractor. They do not measure effective switched load, delay or energy.

Both [follow-up placements](repair.md) kept the first copies of M3, M4 and TM1 unchanged. Independently checked metal 2 grew from 33.08516% to [34.56052%](refined/four/density.json) on the primary, and from 33.58025% to [35.10838%](refined/exchange4/density.json) on exchange. One standalone flag remains on the former. The latter returned zero markers across the four checks. Both retained a hierarchical device match and rejected both wrong schematics. Neither is the layout that produced the primary timing result. The 1 µm minimum is still conditional on process and integrator review. Repeating these local checks requires the archived streams.

```sh
for design in four exchange4; do
  python3 -m manufacturing.panels.repair "$design" --fetch
  python3 -m manufacturing.panels.extract "$design" --raw --fetch
done
```

## Joint neighbors and the remaining assumption

The [row-by-row search](perimeter/) subsequently found a standalone 285 nm copy. Its [load comparison](perimeter/loads.md) covers all 366 matched signals and gives a separate decision for an unknown distribution of signal importance. The earlier neighbor checks below cover the original two selected patterns.

The [two-island experiment](pairing.md) reached 34.666639% while retaining the 420 nm internal edge allowance. That fails the original target. At 210 nm from the edge it reached 35.033751% and the [new copy](neighbors/four/density.json) returned zero markers. Each inter-island and island-to-wire gap inside the layout must still be at least 420 nm. The hierarchical comparison accepted the original and rejected both altered schematics. We retain this as a separate conditional geometry. The smaller edge allowance requires corresponding space across the boundary.

[Direct rectangle comparisons](abutting.json) tested the two selected diagnostic layouts, both as center and neighbor, in eight relative positions with four reflected orientations of the neighbor. None of these 128 placements had a sub-420 nm gap crossing the boundary and involving an added M2 island. The test exercised pairs at equality, corners and a deliberate 415 nm fault. The result covers only the two rectangular tiles and those relative placements. It omits top-level interconnect, unrelated projects and integrator obstructions. This is no assurance of a legal shuttle placement.

The [new extraction](neighbors/four/response.json) is tied to the 210 nm copy. Summed printed values were 17,051.81411 fF there, 17,051.22303 fF in the preceding [primary](refined/four/response.json) and 17,405.14107 fF on the [exchange](refined/exchange4/response.json). The drawing-metal control remains excluded.

```sh
python3 -m unittest manufacturing.panels.test_edges
python3 -m manufacturing.panels.edges --fetch
for case_name in fine-four fine-exchange4 edge-four; do
  python3 -m manufacturing.panels.extract "$case_name" --fetch
done
```

The two `inputs.zip` archives contain the **unmodified** TT payloads and sources with their full reports. Use `python3 -m manufacturing.panels.vault four --raw --fetch` and repeat with `exchange4` to re-create and compare all uncompressed members from their pinned jobs. They retain the original four density findings and are not cleared for fabrication.
