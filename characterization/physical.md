# Experimental place, route and readback

These are original experiments with a fixed pilot macro. **The submission gate is closed.** The generated streams are engineering studies. They have no foundry release, shuttle approval or measured calibration. Do not send them to fabrication. Final predictions must use the actual, separately approved hardening result and physical interface.

## Exhaustive simulation of the mapping

The [whole-macro record](results/macro.json) covers the exact pre-placement netlist restored from both layout receipts. It has 2,139 cells, including 392 flops. The [clean Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48947591392) completed 65,556 trials and 3,605,580 checks with the supplied primitive models and no propagation delays. It also recorded the physical cell footprint and register partitions. Keep this engineering graph separate from [the independently hardened shuttle](routed.md).

After the library fetch, run the following to verify the full record.

```sh
python3 characterization/macro.py --frozen --exhaustive
cmp characterization/results/macro.json build/sg13/cmos5l/audit.json
```

The HDL has a simulation-time watchdog. On a slow machine set an optional positive wall-time budget in seconds with `--simulation-timeout`. An expired run is incomplete and earns no credit. Compare only a fresh successful output.

### Independent bit-parallel gate replay

Use `python3 characterization/packed.py` without the cell libraries. This evaluates the pinned 2,139-cell Yosys graph one gate at a time over many independent trials in parallel. The [full receipt](results/packed.json) also includes the result for **every final operand word on each of 16 addresses** with broadcast off. Address 15 selects no candidate. For a complete run use these commands.

```sh
python3 characterization/packed.py --selected
python3 characterization/library.py --fetch
python3 characterization/packed.py --selected --library
```

The second replay compares all 194 combinational truth rows with the pinned typical Liberty view. The functional models agree on the original 20 controls and 65,536 broadcast trials. Each sweep covers every 16-bit second operand word once using the same deterministic first word as [the HDL bench](../test/tb.sv). The selected sweeps add 1,048,576 trials. This samples only a fraction of the ordered word pairs. The count of 61,277,260 read checks includes 55 row-wise comparisons per trial of the three output buses. The SHA-256 input is the sequence of returned bit columns, low bit first per bus, in bus order `uo_out`, `uio_out`, `uio_oe`, with each column stored little-endian. The final byte is zero-padded when necessary.

The check also reconstructs 392 state bits on each of ten rising edges from the expected experiment sequence. The sampling registers have no reset mux. They sample the previous lane value on reset and when the enable input is low. All other registers clear on reset. The explicit prefix is repeated with all-zero and all-one starting states and the same readback is required. Four separate stuck-low fault injections must be detected. Counts exclude the repeated prefix and negative tests. This is two-valued logic without timing. It cannot predict the response to metastability or determine an operating frequency.

## Reproduction

The [tool and mapping instructions](README.md) describe dependencies. A full physical replay also requires the KLayout Python module (0.30.14 used here). Install it in an isolated virtual environment. Use the same Python throughout and put the OSS CAD Suite tools on PATH.

```sh
python3 characterization/library.py --fetch
python3 characterization/test_model.py
python3 characterization/replay_logic.py
python3 characterization/replay.py --frozen
```

The logic replay re-proves the 112 published cell graphs against independent arithmetic miters. The layout replay restores the exact integrated mapping, simulates it against the independent byte oracle, recomputes placement and terminal access, verifies and restores the two published route trees, regenerates streams from the pinned GDS library, reconnects conductors from disk, checks geometry, then extracts wire estimates and computes lane comparisons. Omit `--frozen` for a fresh mapping with the original host build. A changed cell network or generator header fails the exact replay. For a full search, add `--reroute` with a C++17 compiler. Each search must reproduce the same tree. Keep output directories separate from signed submissions. Generated DEF, GDS, SPEF and lane tables are under `build/sg13/cmos5l/{paired,swapped}/`. The DEF records placement and net connectivity. Detailed experimental routing is in the separate tree and stream. Matching bytes establish computational repeatability only.

The [official IHP build and independent OpenSTA analysis](routed.md) are separate experiments. The official build passed its shuttle precheck. The experimental pair has negative interface hold slack under the exploratory timing assumptions. The swapped layout additionally has slow-corner slew violations. Neither experimental stream is eligible for fabrication.

## What varies

Both studies start at the CMOS5L whole-macro mapping. The experimental placement adds explicit logic ties and a four-level buffer tree to the 392 sequential cells. The clock branches group at most eight registers per leaf. A functional cone check traces every capture input back to its private bank. Replicating a source does not force identical Boolean gates or pin assignment. The same realized lane, including its launch and sample registers, can instead be followed across two placements.

Each row has 409 sites of 0.48 µm by 3.78 µm, with the official alternating orientation. The same fixed 1×2 interface, 43 external terminals, 2,617 active instances, 81 rows and two signal/control regions per pair are used. The left and right regions of each pair reflect about the center of the macro. Shared controls are in a central strip. The swapped layout exchanges each pair's assigned regions, then legalizes and routes again. The placement heuristic iteratively orders cells by weighted net barycentres and retains the smallest legal center-to-center half-perimeter estimate among 14 passes. The paired and swapped estimates are 107.74 and 105.53 mm. Neither is routed length. The fixed regions and repeated synthesis context limit any causal interpretation of placement effects.

[Access generation](access.py) places terminals at M1 pin shapes and reserves paired M4 supply straps linked across M1 rails. [Routing](route.cpp) searches M2 and M4 vertically and M3 horizontally on a 480 by 420 nm lattice. Each tree grows by A* with a weighted heuristic. Congested nets are rerouted with increasing history cost. An unsuccessful search returns an error. This procedure makes no optimality claim. The [official tools](https://github.com/TinyTapeout/tt-support-tools/blob/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech.py) reserve TopMetal1 for chip-level power.

## What was checked

The [KLayout readback](artwork.py) reopens each stream. It checks cell boundaries, reconstructs M1–M4 conductive clusters through the via layers, and probes positions derived from LEF and the shuttle template rather than pin-access points used during routing. Each experiment checks 8,117 signal pins, 5,234 supply probes and 43 external pads. The expected 2,636 signal nets and two supplies all have a one-to-one match. The checks cover connected probed clusters and selected minimum width, spacing and area conditions only. Unprobed floating shapes, device geometry, voltage domains and reliability are outside that comparison. A single error or changed input invalidates downstream replay. Hashes protect against stale files and do not authenticate an external provenance claim.

[Extraction](parasitics.py) estimates ground capacitance from sheet area and edge terms in the technology LEF and uses length over width times sheet resistance, with 20 Ω per via. Distributed sections join at branch points and vias. The estimator solves the resistive first moment with the driver clamped, estimates the sink contribution as 0.69 times that moment, and uses total load for the cell table. It neglects coupling, detailed corner-specific interconnect variation, shielding, wire-induced slew degradation and via capacitance. Clock propagation uses the rising edge, its own computed tree, 100 ps input transition, and no statistical variation. The reported data paths use separate launch and capture clock arrivals. They are candidates for later correlation, never an approved clock or voltage setting.

## Remaining release checks

1. Rebuild with the actual allocated process and version using the [pinned Tiny Tapeout workflow](../.github/workflows/gds.yaml). Confirm support-tools and PDK identities, input pin ordering, constraints, floorplan, tie drivers, CTS, fanout, control path timing and preservation of all measured lanes.
2. Require foundry-rule DRC, density/fill, well, via enclosure, antenna, current limits, power integrity, and full device-level LVS on the final integrated stream. Confirm no disconnected supplies, floating outputs or excluded classes of violations. Preserve deck hashes. A clean limited metal screen cannot waive any of these gates.
3. Run authoritative extraction and cross-check independent timing with propagated clocks. Require setup, hold, transition, pulse width, recovery/removal, IO constraints, clock uncertainty and all corners. Count unconstrained paths explicitly. Compare the reference, clock-control and counter limits against each lane. If a control can fail first, censor the trial. Redesign the access path or add a qualified monitor before treating that interval as informative.
4. Under the approved assembly, verify board-level delivery of launch and capture pulses. Freeze all hypotheses and predictions before physical testing. A passing zero-delay simulation cannot demonstrate edge integrity. Keep the [cost approval](access-and-cost.md) and the [independent replication record](../docs/replicate.md) separate.
