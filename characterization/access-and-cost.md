# Choosing a fabrication route and a bench

This snapshot is for planning on 11 December 2026 US Eastern time. There is no order, quotation, reserved area, equipment booking, laboratory approval or external evaluation. Do not submit or spend without the project's explicit approval after review of the specific order and final files.

## Costed experiment

The [shuttle calendar](https://tinytapeout.com/chips/) lists TTIHP27a for a **planned** March 2027 close and estimated Q1 2028 shipping. The December GF run was marked workshop-reserved. No open IHP allocation was verified. Recheck the calendar, remaining space, target process, official template, design license, delivery address and written quote at the decision date. Treat later GF and SKY runs as new implementations requiring new process models, layout and forecasts.

The live calculator on 12 December UTC (app revision 80a4c99) was set to IHP, academic/industry, digital and two tiles. Values are in euros. The individual tier, taxes, customs, lead time, exchange rate, staff time, bench and fixture costs are outside this estimate. Quotes supersede estimates.

| Example | Tiles | DevKits | Economy shipping | Total |
|---|---:|---:|---:|---:|
| [Pilot with one kit](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=2&pcbs=1) | 160 | 300 | 15 | 475 |
| [Pilot with three kits](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=2&pcbs=3) | 160 | 900 | 45 | 1,105 |

The two functions each have a baseline, a draw and a selected challenger. This gives six within-function unordered implementation pairs per die before counting physical repeats. If three kits contain three traceably distinct devices, there are 18 pair–die observations at about €61.39 each, versus €79.17 with one kit. These pairs share operands, clock, control logic and silicon. The number of independent packages would be **three**, possibly from one wafer. Verify package identifiers, wafer provenance if available, delivery contents, instrument limits and return logistics. Price spare ASIC boards separately if a controller can be shared. A single board cannot establish manufacturing variation.

The [pinned CMOS5L tile table](https://github.com/TinyTapeout/tt-support-tools/blob/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech/ihp-sg13cmos5l/tile_sizes.yaml) and [actual 1×2 floorplan](https://github.com/TinyTapeout/tt-support-tools/blob/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech/ihp-sg13cmos5l/def/tt_block_1x2_pgvdd.def) control the envelope. The generic template comment on tile size is stale for this target. One 202.08 × 154.98 µm tile has 31,318.36 µm² gross. Even the functional map occupies 35,957.78 µm². The 202.08 × 313.74 µm pair provides 81 rows of 409 sites after margins. A preliminary design with ties and clock buffers occupies 22,127 of 33,129 sites. The minimum requested tile count for this implementation by area is two. The first experiment spends about 77% of the functional cell footprint on storage, access, control and calibration. Larger arrays are justified only if the controller, clock, rail and measurement errors allow more useful contrasts.

[IHP's own MPW service](https://www.ihp-microelectronics.com/services/research-and-prototyping-service/mpw-prototyping-service/schedule-price-list) lists a 14 March 2027 open-source CMOS5L tape-in subject to minimum orders. The [registration service](https://dk.ihp-microelectronics.com/OpenSourceRequest.php) showed a prior €1,500/mm² CMOS5L offer with a volume-dependent floor. Those are historical terms. A macro without its own padframe, ESD, chip-level power grid, board or package cannot be priced by multiplying its area by a direct MPW rate. Obtain fresh die minimums, engineering charges and packaging terms if independent rails or a high-speed clock require this path.

## Virginia Tech

| Resource | Public capability | Decision before use |
|---|---|---|
| [ECE computer engineering labs and AMP Lab](https://ece.vt.edu/about/resources.html) | FPGA coursework in Durham Hall. AMP supports mentored projects. | Confirm eligibility, exact board, lab rules and supervision. The available bitstream targets iCEBreaker v1.0e. Port, constrain and rebuild for any different board. |
| [MICS group](https://www.mics.ece.vt.edu/Facilities/overview.html) | IC characterization and digital instrumentation. | First request a packaged-board feasibility check from a lab sponsor. Confirm independent double-pulse delivery, timing uncertainty, digital capture and rail access before proposing a sweep. |
| [BRICC](https://bricc.ece.vt.edu/equipment_facilities.html) | TS2000-IFE probing of wafers and individual die, including electrical and mixed-signal characterization. | A possible bare-die path only. Confirm sponsor, probe card, pad map, contact plan, instrument bandwidth, scheduling and fees. A wafer prober is unnecessary for an initial packaged-board test. |
| [NCFL](https://www.ncfl.ictas.vt.edu/access-the-ncfl.html) | Shared characterization infrastructure with instrument-specific training and charges. | Confirm relevancy, authorized account and instrument time before incurring charges. Avoid budgeting microscopy as a timing bench. |

No lab has agreed to supply samples or participate. No outside messages were sent. Provide a prospective replicator the [independent protocol](../docs/replicate.md), exact commit, board and device versions, limits and frozen file hashes. Solicit an independent interpretation before revealing any local measurements. Share only opted-in, de-identified records.

## Go or stop

1. Verify both the submitted process and current template. Regenerate the official macro and inspect actual log reports, positive and negative slack at all corners, hold, clock skew, input/output delays, exceptions, pulse width, unconstrained paths, extracted RC, DRC, antenna, density, LVS and shuttle precheck. Require clean verified verdicts on the same netlist and GDS, including equivalence, test-logic survival and pin order.
2. Prove two-edge delivery on a surrogate load. An inexpensive digital controller can run the slow scoreboard. It may fail to deliver the predicted short intervals through a real board and multiplexer. With no independently measured pair at the actual clock path, record a censored result. Do not use the instrument's nominal setpoint. A dedicated clock interface or another run may be necessary.
3. If clock or harness uncertainty dominates pair differences, reduce uncertainty or redesign before fabrication. A shared, noisy supply cannot support lane energy attribution without a calibrated differential test. No device operating range follows from a Liberty corner.
4. Request separate, explicit approval for the exact revision, service, public rights, hardware quantities and all-in cost. After fabrication, lock the prospective predictions and limits against final extracted paths before powered testing. Start with one package and nominal functional readback. Expand only after controls pass. A remote colleague should repeat the protocol with separate instrumentation.
