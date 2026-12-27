# Can larger power via enclosures close the density gap?

**Prospective engineering test, 27 December 2026 UTC.** The [fixed-drawing experiment](../full_setback/) failed. Its third Metal2 proposal is 10.284240 µm² below 35%. Moving a [perimeter row](../full_setback/junction/edge/) narrowed that gap slightly. Here we start from the exact [third-series negative control](../full_setback/third-series.md) for which we have rule and extraction reports. Keep that comparison unchanged. We have inspected the wire sizes, the array geometry, the power-strap positions and the previously used fill. We have not computed the available growth or chosen any new pad.

## One controlled change

The original `carryflipbase` stream has SHA-256 `eb8868e043adb9d405e8cc81b2ea93b6196b0a1cf3290ab7ad59f28e752335d1`. The [third state](../full_setback/records/third-stream.json) uses the input coordinates with SHA-256 `a646b6f0a463030c167a8d71ae080994e2c3b93590864ca32e5f66dcb9a795a0`. The block is 202,080 by 154,980 nm. Metal2 initially covers 10,951,141,200 nm² including 1,109 detached rectangles, with each edge inset by at least 420 nm. Drawn Metal2 alone covers 5,212,009,100 nm². Keep all those rectangles, the other three fill layers and the existing wires and cuts fixed.

At each of 160 power grid crossings, three arrays of five vias connect Metal1 through Metal4. Each has two coincident Metal2 enclosure polygons, each 1,840 by 290 nm. For an edited site add a single rectangular overlay on Metal2 drawing purpose at the top level. Count only the increase in **union** area. Never insert a new via, change an external pin, add a disconnected metal feature or enlarge a signal wire. Verify that each site belongs to the intended array stack and power grid.

Allow each face to move outwards independently by a multiple of 5 nm, no more than 45 nm horizontally or 75 nm vertically. Stay within the common projection of the original Metal1 and Metal4 **rail widths** (the 440 nm high Metal1 strap and the 2,100 nm wide Metal4 strap). Cap height at 390 nm and width at 1,930 nm. The 440 nm Metal1 via enclosure provides a second height check. Its 1,930 nm width gives the horizontal cap. All changed rectangles require at least 240 nm Euclidean clearance to every other drawn Metal2 shape except the two identical enclosures they cover, 420 nm to all Metal2 fill and 420 nm to every block edge. Unchanged sites remain available at zero gain even if an existing spacing is smaller.

The [public rule table](https://ihp-open-pdk-docs.readthedocs.io/en/latest/verification/drc/02_main_rules.html) gives 210 nm for M2.b and 240 nm for M2.e under its width and parallelism conditions. We impose the larger gap on each changed site. Only the actual run-specific deck and the integrator can determine acceptance. This study retains the earlier [manual interpretation for detached fill](../tile-repair.md). It cannot resolve that disagreement with other rule parameters.

## Decision before any new electrical results

Predict that this class permits at least 35% total Metal2 coverage at a 420 nm fill setback. Compute capacity for each common upper limit on individual face movement from 0 through 75 nm on the 5 nm grid. Demonstrate that distinct landing sites cannot constrain one another, or withhold the independence calculation. At each site take the largest permitted gain under the limit, choosing the lexicographically smallest resulting coordinates on ties (left, bottom, right, top).

* Seek 10,961,425,440 nm² plus 1,000,000 nm² if attainable. The additional 1 µm² is a design reserve chosen for this test. If the reserve is unattainable use the exact 35% requirement. Report both feasibility decisions.
* Choose the least common movement limit that attains the applicable target. At that limit take the smallest number of changed sites that can reach it. Use descending attainable gain, breaking equal scores by ascending center coordinates. Keep the shortest sufficient prefix. If even 35% fails, retain the maximum-area design with the smallest common limit attaining that maximum.
* Verify the capacity and the selected coordinates by a separate algorithm. Test corner spacing, overlapping enclosures, altered arrays, clearance to neighboring fill, non-grid moves and deliberate source changes. Bind the computed result, proof and generated streams by digest before any process comparison.

## Physical and logical checks

Reconstruct the unedited and modified drawings independently, check every inserted shape with integer geometry, require exact reversibility to the original GDS, and re-read areas and layer purposes with KLayout. Verify the modified metal has no new signal connection. Retain the full neighbor test for the six designs. Verify the extents and insets independently of those sampled contacts.

Run the same carrier-fork maximal, density and antenna checks, hierarchical transistor comparison and both deliberate schematic faults on the chosen geometry. Compare separate parasitic extractions of the original, enlarged drawing, enlarged drawing plus fill and drawing-purpose control where supported. Check the original against the previously retained run. Retain all failures. No prior timing estimate transfers to an edited GDS. Any altered layout still needs approved templates, integrated routing, extraction and timing review.

This work is restricted to detached diagnostic streams. No submission, authorization, power-up, reservations, spending, device measurements or change to a submission ZIP. **HOLD** throughout.
