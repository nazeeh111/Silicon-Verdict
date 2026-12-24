# How many more occupied tiles can the paired experiment tolerate?

On December 24 we checked [the public map](https://app.tinytapeout.com/shuttles/ttihp27a). We know the [previous 560-position study](../), the new geometry and the following counts. The map shows 178 of 560 tiles free. Eight former sites are now absent, including the primary example's slot 417. The old placement is no longer a valid witness. There are 70 distinct free 1×2 and 63 free 2×2 footprints. The previous rule returns 38,000 choices for three reflected pairs of singletons on separate branches and 712,800 choices when a reflected pair of 2×2 macros shares that map. These count anchor choices. They do not imply a probability of access.

## Placement and control forecast

Keep the original eight netlists and role order. Use the first current combined example under [the published placement program](../layout.py). Its addresses in order are 420, 484, 544, 608, 672, 736, 291 and 355. We inspected the earlier experiment and the proposed mapping before this prediction. We have not simulated this replacement. We predict the same 23,808 nominal bytes per model on the [original frozen 384 trials](../panel-plan.md), including all 1,024 selector checks, factory test, ROM, wrong selection, short pulse train, extra pulse and incorrect expected bit controls. The misplaced selector must now be rejected at 421. Run the installed official placer and both selector template generators on pinned inputs. Verify that the two changed blocks still use the same logical mux branches, changing only the slot and the necessary hierarchy names. Report any extra changes. Do not treat a passing gate run as evidence of equal routing or propagation delay.

In an additional experiment, exercise all three new preload rules behind the moved selector, using only the first six two-lane blocks. Repeat the same held and active scans in both directions as the standalone [readout test](../../../../bench/carrytile/targets/). Predict every one of 1,539,648 ordinary bank bytes in advance from the six identical standalone streams. Require the correct address, power request and isolation at each handoff. A fault injected during selection, into a scan address, or as a third pulse must trip the intended check.

## Availability question

For each scenario below, determine the smallest number of additional **physical sites** that could be removed from this snapshot to prevent every feasible configuration. A site may be on either half and occupied cells cannot be reclaimed. The observer can reassign all test addresses after seeing the new map. Require reflection about the central channel, a common block index within each reflected pair, nonoverlap and a different selector branch for each macro.

1. One pair of 1×1, one pair of 1×2 and one pair of 2×2, separately.
2. Three reflected pairs of 1×1.
3. Three reflected pairs of 1×1 and one pair of 2×2 concurrently.

A large number of placements need not guarantee survival after even a small number of site losses. We have not solved these minimum-loss problems. We expect the fourteen-tile scenario to remain feasible after any further eight individual losses, matching the observed decrease since December 20, if the carrier and placement rules stay fixed. Supply an explicit blocking set and a checkable lower bound for each result. Test deliberate corruptions to the certificates. No stochastic assumptions, reservations, project moves or claims about selection by Tiny Tapeout enter the calculation.

## Scope

The [current coordinates](free.csv) include only displayed free rectangles. The [observation record](snapshot.json) gives the price and availability checks in UTC. Use the earlier, pinned carrier after comparing its dependency paths with [the new revision](https://github.com/TinyTapeout/tinytapeout-ihp-27a/compare/73ee85b216df5b258818d6c47f979b5ff3204c77...0fe4b89f402e328bfa6e96f3116ce06ccfb6ebec). The digital simulation includes our eight blocks plus system controls, with other projects omitted. Physical signoff, operating limits, a specific organizer assignment, written terms and express purchase and submission approval are all outstanding.
