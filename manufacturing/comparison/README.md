# Can the test circuit observe the decision?

[Explore all layouts](https://nazeeh111.github.io/Silicon-Verdict/#layouts/dual/held/tt/25) · [All corner contrasts](contrasts.csv) · [Forecasts](../predictions/) · [Original protocol](../../asic/factorial.md)

**The four static clock comparisons do not survive the full path exercise test.** Across the eligible layouts, none of these four has a settled single-switch certificate for every limiting path in both copies and all three corners. Two independent solvers also checked arbitrary pairs. See [the second test](../../characterization/exercise/) before interpreting the screening counts or cost scenarios. This result does not rule out a different timing endpoint.

**The static screen depends on what can actually be timed.** At a hypothetical 25 ps radius on each path, the Johnson monitor with delay mapping retains two clock-period comparisons. The combined two-tile layout retains one such comparison and three select-lead comparisons. The latter uses an additional input mux. Its select observations cannot test a period forecast. A setup whose only observable quantity is a relative phase should choose an explicit phase experiment or postpone the period study.

No device has been tested. Clear comparisons are necessary screening conditions in an extracted model. A passing screen cannot establish path sensitization, delivered pulse quality, hardware safety, successful fabrication, a speed advantage or enough die samples.

## Evidence and exclusions

The [four-cell plan](https://github.com/nazeeh111/Silicon-Verdict/commit/04594fdd5d68ab8500c535598c1345dd5b0c2645) held size and AREA 0 mapping fixed before routing three follow-ups. One previously observed design completed the four cells. The other four layouts are supporting comparisons. This is adaptive engineering research. All designs use the same six source strategies and lane addresses. The mapping, placement, control fanout, capture connections and timing repair can change together.

| Layout and exact source kit | Strategy | Tiles | Non-fill cells | Hold slack, ps | Held period | Select lead |
|---|---|---:|---:|---:|---:|---:|
| [Plain binary](https://github.com/nazeeh111/Silicon-Verdict/tree/659cf8ac328d4e3900d3ec6f97227db2468a7a10) | AREA 0 | 2 | 3,192 | 93.7 | 0 | — |
| [Johnson](https://github.com/nazeeh111/Silicon-Verdict/tree/35590e975cf5accdd239e61cec307984e838a479) | AREA 0 | 2 | 3,248 | 116.5 | 0 | — |
| [Binary + select](https://github.com/nazeeh111/Silicon-Verdict/tree/1e9ed1aacf998eeb6d247dfd1603b886c6db27f7) | AREA 0 | 2 | 3,242 | 116.6 | 0 | 2 |
| [Johnson + select](https://github.com/nazeeh111/Silicon-Verdict/tree/2cde82eba61a9fb1a7ca442b515929bef595aaeb) | AREA 0 | 2 | 3,346 | 114.9 | 1 | 3 |
| [Original SV1](https://github.com/nazeeh111/Silicon-Verdict/tree/05f49faa05832a10335cfe633c3331abd09b37a1) | DELAY 4 | 2 | 3,797 | 86.1 | 1 | — |
| [Johnson](https://github.com/nazeeh111/Silicon-Verdict/tree/088fe4de19533b2e3d7608fec827c2db9b0c8375) | DELAY 4 | 2 | 3,876 | 98.3 | 2 | — |
| [Binary + select](https://github.com/nazeeh111/Silicon-Verdict/tree/5af794c8986e0c492cdbdd8cf1efc98033a96634) | AREA 0 | 4 | 3,238 | 121.3 | 0 | 3 |
| [Excluded binary + select](https://github.com/nazeeh111/Silicon-Verdict/tree/3f9d40eccdacb88ae40ee0b463b1f096d1143349) | DELAY 4 | 4 | 4,229 | 122.9 | Excluded | Excluded |

The last two columns count qualifying contrasts out of four at ±25 ps. Each requires both physical copies to agree across three library corners. An em dash means the selector is absent. The [four-tile delay run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48940259623) passed its action but one output drove fanout 10 against a limit of 8 at every corner. The [two-tile delay attempt with injection](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48939766507) stopped on a placement overlap after clock-tree synthesis and is outside the eight completed layouts. No failed design was replaced inside the declared comparison. The [Johnson gate job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48945889774) required a rerun after an upstream package-repository error.

### Why operating mode matters

* For the combined design, unrestricted register timing suggests four comparisons clear the 25 ps screen. Holding the launch command fixed gives **one**. Without case analysis, paths through the alternate operand bank can be counted even when unavailable in the actual transaction. Report both views. Any real clock trial requires a stable verified command.
* The delay-mapped Johnson control no longer outruns any lane on this screen, but the smallest gap in the unrestricted view is 6.377 ps. The held-command minimum is 63.970 ps. The two copies disagree on Direct versus Skew. The remaining weighted-sum search contrast has a radius limit of only 11.4505 ps.
* For the combined layout, the held clock comparison with FIR Select has an exclusive radius limit of 33.0035 ps. Including the select input changes the endpoint and routing. The phase count falls from three at 25 ps to two at 50 ps and zero at 100 ps. The four-tile area map retains one at 100 ps. The larger layout can therefore be useful if the future instrument has coarser resolution. Do not treat these settings as calibrated uncertainty.

As a counterfactual illustration only, with the [academic three-kit scenario](../../characterization/access-and-cost.md), two usable clock comparisons on three distinct dies would give six potential paired decisions for €1,105, about €184 per pair and die before tax, instrumentation and losses to censoring. One usable comparison would cost about €368 per pair and die. The proposed study does not have three samples or a quotation. Decide whether one instrument can support the chosen endpoint before allocating any area.

## Reproduction

Run `python3 -m manufacturing.comparison`. Each report maps a source tree, process, GDS, extracted netlist, STA endpoints and Boolean transition proof. The [independent timing run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48949655613) used the pinned OpenSTA build for every variant, including the excluded one. The [archived outputs](https://github.com/nazeeh111/Silicon-Verdict/tree/61f16161bcb0e7b9900036413412c55126f1a2dc) contain raw checks and pin identities. The 251 archived files have hashes in [manifest.json](manifest.json).

The [variations stage](../../.github/workflows/reproduce.yml) restores each workflow kit, rebuilds the variant source, verifies the original archive digest and tests every named register. It uses fresh STA processes for the held and select cases. The UI0 setup calculation subtracts 4 ns of input allowance from 20 ns minus setup slack. Four deliberate fault classes cover data, clock, clear and output. Each injection-capable gate model also replays 648 pin reads generated by the controller. Formal proof models ideal Boolean transitions. It cannot verify setup/hold or metastability.

The additional action archives preserve the actual CI checkout. The Git commit reported inside a generated variant's kit points to the generator. Use its named workflow and configuration to reconstruct that variant. The configuration, RTL and pinout bytes are compared before analysis. An ordinary run of gds.yaml always uses the original SV1 source.
