# Process comparison for the public IHP 27a carrier

Compare the same two first-run one-tile GDS files and the separately reviewed edge-four and fine-exchange4 diagnostic copies under the carrier snapshot. Keep all four on engineering hold regardless of the outcomes. The earlier records at IHP upstream revision `e73adb4` are known. This is a reproducibility check for a change of inputs. The two layouts share a design and the two PDKs share code. The four cases cannot estimate between-chip variation.

## Before executing the fork

Bind the upstream and carrier PDK commits in `technology.json`. Check both Git trees, every file and link text in the ten selected directories, and the three extraction input digests. Compare all tracked CMOS5L blob paths and modes for scope. The comparison includes the companion SG13G2 directories used by shared rules. It does not establish functional interchangeability of the PDKs. No regenerated placement or router output is substituted for the held GDS.

For each layout and its diagnostic copy use the fork at `04d45a1`. Run the complete block deck including density, antenna and maximal rules. Compare category and marker fingerprints and counts. Independently regenerate the schematic from the checked placed netlist and the identical SPICE and CDL. Require a complete deep LVS comparison of the reference, one altered flip-flop and one altered transistor width. Compare all three database summaries including node counts and explicit match outcomes to the upstream records. Any mismatch or failed control stays visible. A completed workflow indicates tool completion.

Apply the pinned Magic extractor to the original, the filler and its drawing-purpose control. Retain the complete SPICE outputs. Compare the sorted capacitor lines including endpoints, multiplicity and signs, the sorted extraction rows, component counts, values, full text and diagnostics to the archived upstream outputs. Check charge-network membership separately from text equality. The drawing control probes extraction sensitivity and is ineligible for any physical use.

## Limits

The carrier repository and process are pinned snapshots. No live integrated placement, neighbor fill acceptance, post-fill path closure, package, power network, hardware or foundry disposition is supplied by this check. Matching networks from related decks cannot establish physical capacitance. Both first-run layouts and both diagnostic copies remain on hold.
