# What survives the 560-tile revision?

## Known observations

The [upstream switch](https://github.com/TinyTapeout/tinytapeout-ihp-27a/commit/73ee85b216df5b258818d6c47f979b5ff3204c77) follows the [earlier map check](../space/). Preserve that original snapshot, its 14-site fixture and all old layout and timing evidence. On 20 December 2026 around 18:58 UTC the [status display](https://app.tinytapeout.com/shuttles/ttihp27a) showed a 20 by 28 array and 186 free tiles. We transcribed only the visible footprints, the availability category and the two public fixed controls. The attached tallies and [calculator observations](page.json) are dated, nonbinding and can change.

Exploratory counting has already indicated a change of feasibility, including 67 open four-tile square footprints and 2,152 pairs capable of using distinct branches. The support scripts and basic layout parameters have been inspected. The change in apparent drawing pitch does not reflect a change in the generated physical pitch. No new carrier simulation or assignment has been made. All selection below is a synthetic positioning exercise. No organizer reservation, order or fabrication permission is present.

## Screen and cross-check

Use fixed positions only. Never count reservations as available or infer that one can move another design. Use ordinary digital one-by-one, one-by-two, two-by-one and two-by-two footprints as geometric tests. Match their widths and heights against published digital outlines and flag missing templates separately. Place a pair only with disjoint footprints and two distinct selector branches. Deduplicate the footprint sets even when the first block can be addressed from either end. Separately count assignments of anchors and positions with a reflected partner on the same row. Require the same block numbers for a reflected control. Keep distinct grid positions, costs, addresses and tests. A calculator total for combined area assumes the projects and kit charges can be combined. No such agreement is assumed.

Use the two system markers to disambiguate row direction. Enumerate all 560 positions for each shape and compare the selector, footprint and predicate against the separate upstream generator. Recheck address aliases, disabled controls, mirrored assignments and altered input data. Require agreement with the literal old and new Git blobs before reusing an unchanged part. Do not assign a speed, power or analog quality to a particular placement.

## Decisions that the new map can affect

Evaluate a single-tile pair, the six one-tile pairwise arithmetic placements, a paired exchange of the repeated-lane 2×2 macro, and whether the two experiments could geometrically coexist. Prefer reflected pairs with each pair using the same selector block number and different branches. For a six-macro experiment, require six branches. For a mixed eight-macro experiment, require eight. Report the selector coordinates of any example. A placement is not a validated tapeout. Check the actual design interface, including the full decode and controls, on the new digital harness. Keep negative controls. Any new failure or mismatch goes in the record. Keep the release, expenditure and measurement decision at HOLD pending organizer, signoff and human approval.
