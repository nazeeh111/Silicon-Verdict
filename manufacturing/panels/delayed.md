# Detached density and device check for delayed-data instruments

The scope is eleven unmodified IHP macros. Every one produced the four minimum-density markers M2.j, M3.j, M4.j and TM1.c in the complete standalone KLayout check. The larger comparison includes two fanout exclusions. A fill experiment cannot remove those exclusions or change a frozen timing result.

The primary engineering question here is whether **both** [smaller carry layouts](../../asic/carryspan/plan.md) can reach the four thresholds together while retaining the original circuit and its sensitivity to negative controls. Report the repaired 2×2 pair, the preceding 2×2 assignments, the tighter-fanout pair and three delayed filter blocks separately. Keep every unsuccessful geometry and distinguish global block checks from checks in an integrated die.

## Readback and limits

Pin the original device evidence, exact GDS, powered graph and submitted gate graph. Measure the Metal2 area and count the rectangles twice. Read the raw stream with the project's own parser and sweep the union of rectangles in integer nanometres. In an independent job, use KLayout 0.30.14 to decompose the drawn area and check geometric equality. Calculate the previous [two conditional upper bounds](../density/plan.md) on this same drawing. A bound above 35% is inconclusive.

Apply the [fixed placer](../density/placement.md) in both scan directions, with its existing 25 nm grid, per-layer fallback, clearances, thresholds, target and tie policy. Keep original and diagnostic GDS byte strings distinct. Reconstruct the copy from the reported coordinates and remove the insertion to prove recovery of every original byte. The smaller 1 µm minimum policy is exploratory. Report its use separately from the 2 µm policy because the [PDK interpretations differ](../density/conservative.md).

Use the same full IHP decks, face values of the exit codes, actual violation counts, hierarchical device comparison, transistor-width fault and register-input fault as on the originals. Check all four layers including antenna and density. If either smaller block misses Metal2 under both scans, the next registered diagnostic is the same combined sweep with six local repair passes for both smaller blocks. Preserve the first trials. Other redesigns need a separate record.

## Electrical boundary

For both smaller blocks and the repaired 2×2 pair, compare the original, the isolated fill copy and a separate layer-purpose positive control using the existing [extraction protocol](extraction.md). Extract the three streams even if the isolated rule check fails. Report element counts and signed capacitor values with multiplicities. A positive control uses a different layer purpose and cannot be manufactured as the proposal. If the two intended streams extract identically, test whether the tool sees the extra polygons before interpreting the result. A separate sensitivity analysis may inform choice of a future vehicle. No total in this study establishes energy or timing on a manufactured device.

These are engineering checks only. Any diagnostic geometry must remain outside the shuttle archive. No fill selection, submission, order or powered measurement is approved.
