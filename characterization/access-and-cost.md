# Choosing a fabrication route and a bench

Shuttle and price snapshot checked December 16, 2026. There is no order, quotation, reserved area, equipment booking, laboratory approval or external evaluation. Do not submit or spend without the project's explicit approval after review of the specific order and final files.

## Costed experiment

The [shuttle calendar](https://www.tinytapeout.com/chips/) showed [TTIHP27a](https://app.tinytapeout.com/shuttles/ttihp27a) open from December 10, 2026 through **March 8, 2027**, with chips expected July 12 and shipping estimated August 23, 2027. Around 10:50 UTC on December 16, the live status listed **40 of 384 tiles available**. Of the 344 allocated tiles, 38 were submitted, 33 paid, none unpaid and 273 reserved. The page had listed 60 available around 06:50 UTC on December 15 and 62 at 22:18 UTC on December 14. This observation does not guarantee space for a particular footprint. Confirm capacity, process revision, timing limits, delivery contents, cost tier and a written quote before any commitment. The separate December GF run was workshop-reserved.

The [Tiny Tapeout calculator](https://app.tinytapeout.com/calculator) was checked again on December 16, 2026 around 10:53 UTC (app revision e4eb26e) with IHP and digital selected. Both customer categories, four tile counts and both kit quantities below are readings from that check. For individuals the last displayed figure includes a discount. The sixteen totals agree with the December 15 check on revision 62215b4. The calculator URL does not record the customer category. Set the stated category manually. Values are in euros. Confirm eligibility and obtain a written all-in quote including taxes, customs and actual shipping. Staff time, bench and fixture costs are additional. No quotation was requested.

| Actual calculator inputs | Customer category | Tile line | DevKits | Economy shipping | Total |
|---|---|---:|---:|---:|---:|
| [One tile, one kit](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=1&pcbs=1) | Academic/industry | 80 | 300 | 15 | 395 |
| [One tile, three kits](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=1&pcbs=3) | Academic/industry | 80 | 900 | 45 | 1,025 |
| [Two tiles, one kit](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=2&pcbs=1) | Academic/industry | 160 | 300 | 15 | 475 |
| [Three tiles, one kit](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=3&pcbs=1) | Academic/industry | 240 | 300 | 15 | 555 |
| [Two tiles, three kits](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=2&pcbs=3) | Academic/industry | 160 | 900 | 45 | 1,105 |
| [Three tiles, three kits](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=3&pcbs=3) | Academic/industry | 240 | 900 | 45 | 1,185 |
| [Four tiles, one kit](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=4&pcbs=1) | Academic/industry | 320 | 300 | 15 | 635 |
| [Four tiles, three kits](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=4&pcbs=3) | Academic/industry | 320 | 900 | 45 | 1,265 |
| [One tile, one kit](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=1&pcbs=1) | Individual | 80 | 100 | 15 | 195 |
| [One tile, three kits](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=1&pcbs=3) | Individual | 80 | 700 | 45 | 825 |
| [Two tiles, one kit](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=2&pcbs=1) | Individual | 160 | 100 | 15 | 275 |
| [Three tiles, one kit](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=3&pcbs=1) | Individual | 240 | 100 | 15 | 355 |
| [Two tiles, three kits](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=2&pcbs=3) | Individual | 160 | 700 | 45 | 905 |
| [Three tiles, three kits](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=3&pcbs=3) | Individual | 240 | 700 | 45 | 985 |
| [Four tiles, one kit](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=4&pcbs=1) | Individual | 320 | 100 | 15 | 435 |
| [Four tiles, three kits](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=4&pcbs=3) | Individual | 320 | 700 | 45 | 1,065 |

Price alone cannot select an outline. In the [matched Johnson experiment](../bench/lineage/outline/) the pinned digital flow lacks 2×1, 3×1 and 4×1 floorplans. The three-tile estimate has no corresponding build. The 1×2 macro has two pre-fill stored-bit candidates. The 2×2 has one, with just 4 ps of clock-setting range in the fast model. Only the 2×2 has a separate construction meeting the conservative density parameters. The [four extraction comparisons](../bench/lineage/outline/response/) recovered the nominal network using LEF resistance. The exported geometry and extraction flow did not resolve the effect of the separate fill on timing. All are on hold.

The [one-tile experiment](../asic/accumulator/) saves €80 against two tiles and €240 against four for the same number of kits. Individual eligibility has not been established for a research group. The original one-tile stimulus targets input lead. A [separate recurrence study](../asic/recurrence/plan.md) can use two edges on that controller. The six-program DSP bank failed one-tile placement and required a second tile. No two-edge comparison has physical qualification. A missing test opportunity has zero rated value regardless of area. The equipment, pulse fixture and operator time may cost more than the die allocation.

The [fill sensitivity study](../manufacturing/density/diagnostics.md) changes how to use these prices. If the isolated block must clear 35% under the 2 µm minimum, the two four-tile phase variants are the only successful constructions in the twelve-layout panel. The delay variant has a separate fanout failure. The area version costs €160 more than two tiles. It has three [static select-lead opportunities](../manufacturing/comparison/) at a hypothetical 25 ps per-path radius. The other layouts could need a new floorplan or an integrator-managed density domain. Neither a static margin nor an isolated fill demonstration establishes a deliverable test. Budget zero validated decisions until the geometry, timing, operand, reference and instrument checks all pass on the same build.

The [matched select test](footprint/) found no additional decision at the €160 premium. On the larger design, two weighted-sum trials cleared conditional OpenSTA with reference timing. Both failed the delay-file screen. A larger block could still help integration, but these four comparisons give no timing justification for spending more.

For the original two-tile academic/industry example, the two functions each have a baseline, a draw and a selected challenger. This gives six within-function unordered implementation pairs per die before counting physical repeats. If three kits contain three traceably distinct devices, there are 18 pair–die observations at about €61.39 each, versus €79.17 with one kit. These pairs share operands, clock, control logic and silicon. The number of independent packages would be **three**, possibly from one wafer. Verify package identifiers, wafer provenance if available, delivery contents, instrument limits and return logistics. Price spare ASIC boards separately if a controller can be shared. A single board cannot establish manufacturing variation.

## One-tile follow-up

The [four-program result](../asic/fourway/) gives a more focused option. Both assignments of one arithmetic function now fit 1×1. Each assignment exposes two copies of each of four methods and permits six unordered comparisons per die. Only three of those six modeled rankings reverse after exchange. Two reversals clear the opposing 25 ps screen at all corners. Neither footprint has a physically qualified comparison. A two-tile mixed panel tests a different, broader question.

| Cost case at the academic/industry rate | One kit | Three kits | Comparison supported if qualified |
|---|---:|---:|---|
| Single one-tile assignment | €395 | €1,025 | Four methods on one layout |
| Both one-tile assignments with shared kits | €475 | €1,105 | Also tests a within-die change of assignment |
| Both assignments, separate orders | €790 | €2,050 | Two purchases, no assumed die pairing |
| Both earlier two-tile mixed assignments with shared kits | €635 | €1,265 | Also varies the arithmetic function |

The shared figures use the total number of tiles as one calculator line. Availability on the same shuttle, adjacency, multiple project acceptance, separately selectable macros and a common carrier all need confirmation. Separate orders are twice the one-assignment one- or three-kit entry and do not assume merged shipping. The nominal €80 increment for the paired one-tile option is useful only if both fits and their readings qualify. Three common chips would offer 18 matched method-pair contrasts for €1,105 (about €61.39 per contrast before bench expenses). There would still be at most three chip-level clusters. Chips could share a process lot. This estimate gives no yield forecast or evidence on unrelated filters. With the present holds, there is no finite price per **validated** decision.

Both original blocks retain four standalone density flags. The [separate study](../manufacturing/panels/single.md) achieved a zero-marker primary copy only under a smaller internal edge allowance. Integrator disposition, electrical reevaluation on the selected final geometry and delivered-pulse controls therefore take priority over any booking. Favor an FPGA replication and a timing-instrument feasibility test while those gates are open. If only the one-function placement question is selected, compare both one-tile assignments on a shared die before buying more assignments. If design diversity is the aim, use the broader study below.

## A costed choice for this run

The [paired arithmetic block](../asic/mixed/) is the smallest demonstrated layout here combining a replicated product comparison and a replicated filter comparison. The [DevKit terms](https://tinytapeout.com/faq/) describe one chip per kit and no bare-die option. Assuming three separately identified packages and the same academic price basis, compare these scenarios before a quote.

| Scenario | Tiles | DevKits | Calculator estimate | Measurement question |
|---|---:|---:|---:|---|
| Primary only | 2 | 1 | €475 | Can the instrument deliver and read a pulse pair on one package? |
| Primary across packages | 2 | 3 | €1,105 | Does the same placement contrast recur on three samples? |
| Primary and swap on the same shuttle | 4 | 3 | €1,265 | Does exchanging lane assignments change each paired comparison on the same devices? |

The last line assumes both projects are selectable on the same die and billable together. Verify checkout rules for multiple designs, per-project fees and the exact multiplexed clock route. Separate four-tile pricing is a planning scenario. Ordering two separate two-tile projects with three kits apiece at the listed totals would instead sum to €2,210 and would require a different pairing and cost analysis. Do not treat six kits as three matched dies.

Both layouts fit 1×2. The 306 forecasts per layout share paths, a clock, registers and controls. Counting every command as an independent experiment would overstate the return. At €160 incremental tile cost the second block adds a placement control for each of two method comparisons. The [pre-integration result](../asic/mixed/README.md) lost a worst-endpoint ordering after the swap. No single test period separates both functions, so qualify two period grids. Only four of 256 [random predictions](../asic/orders/) passed one conservative midpoint screen. Value the second block for its ability to expose placement sensitivity, conditional on a usable pulse source and final integration. Until that is established, the recommended spend is zero.

The [pinned CMOS5L tile table](https://github.com/TinyTapeout/tt-support-tools/blob/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech/ihp-sg13cmos5l/tile_sizes.yaml) and [actual 1×2 floorplan](https://github.com/TinyTapeout/tt-support-tools/blob/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech/ihp-sg13cmos5l/def/tt_block_1x2_pgvdd.def) control the envelope. The generic template comment on tile size is stale for this target. One 202.08 × 154.98 µm tile has 31,318.36 µm² gross. Even the functional map occupies 35,957.78 µm². The 202.08 × 313.74 µm pair provides 81 rows of 409 sites after margins. A preliminary design with ties and clock buffers occupies 22,127 of 33,129 sites. The minimum requested tile count for this implementation by area is two. The first experiment spends about 77% of the functional cell footprint on storage, access, control and calibration. Larger arrays are justified only if the controller, clock, rail and measurement errors allow more useful contrasts.

[IHP's direct service](https://www.ihp-microelectronics.com/services/research-and-prototyping-service/mpw-prototyping-service/schedule-price-list) lists a March 14, 2027 open-silicon CMOS5L tape-in. The [registration page](https://dk.ihp-microelectronics.com/OpenSourceRequest.php) rechecked December 15 lists **March 1, 2027** registration, €1,500/mm², a possible €900/mm² volume floor, and an aggregate 90 mm² requirement still unmet at the check. Its standard offer lists 40 bare samples, with packaging separate. The open path requires the participation agreement, Apache-2.0 and publishing compatible design data in IHP’s designated repository. The same registration page lists two later CMOS5L opportunities with registration closing July 19 and October 25 for August 8 and November 14, 2027 respectively. Both also showed the minimum unmet. The listed SG13G2 alternative has a March 29 registration deadline and €2,800/mm² rate. These are different cost models from Tiny Tapeout. The TT macro has no standalone padframe, seal ring, package or carrier. Multiplying its core area by a bare-die rate would understate the project cost.

## Virginia Tech

| Resource | Public capability | Decision before use |
|---|---|---|
| [ECE computer engineering labs and AMP Lab](https://ece.vt.edu/about/resources.html) | FPGA coursework in Durham Hall. AMP supports mentored projects. | Confirm eligibility, exact board, lab rules and supervision. The available bitstream targets iCEBreaker v1.0e. Port, constrain and rebuild for any different board. |
| [MICS group](https://www.mics.ece.vt.edu/Facilities/overview.html) | IC characterization and digital instrumentation. | First request a packaged-board feasibility check from a lab sponsor. Confirm independent double-pulse delivery, timing uncertainty, digital capture and rail access before proposing a sweep. |
| [BRICC](https://bricc.ece.vt.edu/equipment_facilities.html) | TS2000-IFE wafer and die probing. An eight-channel 6 GHz Keysight EXR oscilloscope is listed at up to 16 GSa/s. | A possible scope or bare-die resource. A 16 GSa/s interval is 62.5 ps. Require a qualified source, edge uncertainty budget, calibrated channels, fixture access and a sponsor. Probe-card and pad plans matter for direct die. |
| [NCFL](https://www.ncfl.ictas.vt.edu/access-the-ncfl.html) | Shared characterization infrastructure with instrument-specific training and charges. | Confirm relevancy, authorized account and instrument time before incurring charges. Avoid budgeting microscopy as a timing bench. |

The [Controller's December 2, 2026 rate sheet](https://www.controller.vt.edu/content/dam/controller_vt_edu/resources/costaccounting/servicecenterrates/rpt%20-%20Service%20Center%20Rates%20for%20Website%2012%2002%202026.pdf#page=25) lists Micron Clean Room MCR22 (4200A semiconductor analyzer and probe station) at $30 internal, $48 external or $75 market per hour. This does not quote a digital timing bench. [BRICC](https://bricc.ece.vt.edu/equipment_facilities.html) also lists a 6 GHz eight-channel scope and DE1-SoC, Zynq and Virtex-7 equipment. The [VC709 port](../fpga/vc709/) targets a listed board. It requires vendor implementation checks and independent bench permission. Neither a compatible iCEBreaker nor a calibrated double-pulse generator, thermal fixture, separable energy rail or user access has been confirmed.

No lab has agreed to supply samples or participate. Outreach is restricted to public GitHub participation. Provide a prospective replicator the [independent protocol](../docs/replicate.md), exact commit, board and device versions, limits and frozen file hashes. Solicit an independent interpretation before revealing any local measurements. Share only opted-in, de-identified records.

## Go or stop

1. Verify both the submitted process and current template. Regenerate the official macro and inspect actual log reports, positive and negative slack at all corners, hold, clock skew, input/output delays, exceptions, pulse width, unconstrained paths, extracted RC, DRC, antenna, density, LVS and shuttle precheck. Require clean verified verdicts on the same netlist and GDS, including equivalence, test-logic survival and pin order.
2. Prove two-edge delivery on a surrogate load. An inexpensive digital controller can run the slow scoreboard. It may fail to deliver the predicted short intervals through a real board and multiplexer. With no independently measured pair at the actual clock path, record a censored result. Do not use the instrument's nominal setpoint. A dedicated clock interface or another run may be necessary.
3. If clock or harness uncertainty dominates pair differences, reduce uncertainty or redesign before fabrication. A shared, noisy supply cannot support lane energy attribution without a calibrated differential test. No device operating range follows from a Liberty corner.
4. Request separate, explicit approval for the exact revision, service, public rights, hardware quantities and all-in cost. After fabrication, lock the prospective predictions and limits against final extracted paths before powered testing. Start with one package and nominal functional readback. Expand only after controls pass. A remote colleague should repeat the protocol with separate instrumentation.
