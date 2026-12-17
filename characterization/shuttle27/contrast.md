# Repeating extraction with the project and carrier technologies

The first public 27a fork comparison found different counts of intermediate capacitor rows on all six input layouts. The projected SPICE text digests agreed. Earlier [other macros](../../manufacturing/extraction/README.md) gave a warning about within-process repeatability. A comparison across machines and revisions cannot isolate an effect of the PDK. The following plan uses the first comparison to set a new question, before these repeats.

## Design

Use the held original one-tile GDS, the selected filler copy and its drawing-purpose control for each assignment. Run the pinned Magic program in a **fresh process** for every observation. Each four-run block uses one build, one runner, one input stream and identical commands. Change the process directory between A (the upstream IHP commit) and B (the carrier submodule). For each balanced block the mean run position is 2.5 in each condition.

| Geometry | Original assignment | Exchange |
| --- | --- | --- |
| Bare | ABBA | BAAB |
| Selected filler | BAAB | ABBA |
| Drawing-purpose control | ABBA | BAAB |

Record the complete ordered input labels. Retain all runs. The unit is one GDS viewed twice in each PDK. A repeated invocation is not a second design. The six pairwise comparisons within each block overlap. Between the two assignments the runner may differ. The sequence balances a linear order trend without randomizing the machines or all possible orders.

## Outcomes

Compare exported SPICE text bytes and the complete multiset of printed capacitor terms with both prior archives. Recover each intermediate multiset from its first sorted list and the exact multiplicity changes in the other three runs. It consists of the node, cap, equiv, substrate, port and merge records in the top-level Magic EXT file. It excludes file headers, dates, child files and row order. Check the full hash, all counts and that the edits have no canceling terms. Include zero-valued, signed and duplicate rows.

For each of the six invocation pairs report counts of removed, common and added capacitor and other records. Report the number of unordered endpoint pairs whose **sums of printed intermediate values** differ, using exact decimal arithmetic. Predefine the row distance as the number of added and removed cap records combined. Compare the mean of the four cross-revision distances with the mean of the two within-revision distances in each block. Also report the two within distances separately. Counts and differences describe software output. They do not test process equality or establish an attribution to a particular implementation detail. There is no population significance test.

## Scope and stop rules

Check runner version, PDK files and every input before extraction. Preserve the original cross-run observations separately. Missing runs, changed inputs or an undecodable record withhold a block. A changed final file must remain visible even if the number of final capacitors is the same. An identical export cannot establish accurate capacitance or timing. Neither fill treatment is available for submission. No physical experiment or device qualification is implied.
