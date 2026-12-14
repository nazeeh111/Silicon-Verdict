# When the wire description is incomplete

The first on-demand run reported 64 complete queries over 50 groups, then stopped in the availability guard for 27A + 31B. Both schedules start this group with Signed. The [original packet](https://github.com/nazeeh111/Silicon-Verdict/tree/30d0423db17d3238654f99a3aa998178ab95c23d/audit) shows matching source and mapping, zero router and antenna markers, and a missing annotation from bankA0/Q to _159_/B in all three views. There is a six-terminal SPEF net with a disconnected resistor component. No right-side result on this group has been used to change a score, program, priority or forecast. The larger census is running.

## Readback and scope

Parse the actual archived SPEF as an undirected resistor graph within each net. Check every declared terminal and preserve all disconnected nets, even those on unqueried paths. Mutual capacitance is never an electrical short. Compare with independent STA annotations and all named sink connections. For the failed net try to connect all six terminals in the DEF routing using actual LEF pin shapes, via layers, placements and orientations. A geometric path proves only a property of these route descriptions. Record all discrepancies. For the complete census repeat the SPEF check on both sides, using original archives. Include any additional affected groups. No unqualified result can be used to certify its group.

## Controlled engineering follow-up

On all six programs of 27A + 31B, try both pin assignments. Require the original graph and mapped hashes and the same fixed floorplan, libraries, electrical checks and two-edge proofs. No tuning by method. Register these interventions before reading their outcomes. The [OpenRCX reference](https://openroad.readthedocs.io/en/latest/main/openroad/rcx/README.html) documents the resistor merging switches. For each pinout run all of the following.

1. Reproduce the original implementation with the same default extraction.
2. Change only the extraction threshold for combining series resistors to 1 ohm.
3. Keep via resistance separate, with default series threshold.
4. Use both changes.

The extraction comparisons require byte identity of the routed DEF and the written gate netlist across all four settings. Only the parasitics and measurements may change. Preserve all resulting SPEFs, timing reports and incomplete results. A fixed-layout response can demonstrate extraction sensitivity, without identifying which network is physically accurate.

In a second comparison, rerun the original extraction at global placement densities 0.55 and 0.65 in place of 0.60. Keep geometry limits, pin locations, scripts and clock constraints fixed. These are new implementations. Evaluate all six programs at each common policy, including both pinouts. Report eligibility first. Show candidate costs only as estimates, preserve failures, and distinguish a corrected diagnostic from the primary outcomes. No after-the-fact choice of a favorable replacement.

## Recovering the scheduler

Replay the actual calls of the interrupted run. Do not request a new cost after a rejected observation on that policy. A policy can produce a nominal decision conditional on all other labels being qualified. Check that condition again after the complete census. On any failed six-label comparison, preserve the raw and modeled diagnostic scores separately from the count of certified choices. Compare successful queries to the full deployment by exact circuit, placement, normalized wire and timing signatures. Retain failed and unseen entries in all denominators.
