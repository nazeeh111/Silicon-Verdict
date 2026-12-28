# Can the two matched controllers share a selector?

This offline experiment gives the two version E controllers distinct names and alternates them on a logical selector. It models a stopped clock during selection and a reset before each transaction. No shuttle address has been assigned. **Fabrication stays on HOLD.**

## Run from an unpacked kit

Verify the ZIP against the digest published with the project before executing any code. Use a POSIX host and Python 3.12 or later. The first command reverses the name changes and decodes each request without a simulator. An integer model of the loads, addition, bypass, carry and status fields checks all 259,200 reply bytes. The next two need Yosys and Icarus Verilog respectively. They use fresh temporary directories and remove only their own outputs.

```sh
python3 -B replay.py
python3 -B replay.py --prove
python3 -B replay.py --simulate
```

| Logical slot | Proposed module | Lane 0 | Lane 1 |
|---|---|---|---|
| 0 | `tt_um_sv_e_dn` | Direct | Neural |
| 1 | `tt_um_sv_e_nd` | Neural | Direct |

The two directories contain separate project configurations, RTL, testbenches, documentation and licenses. Both old tops were named `tt_um_silicon_verdict`. Five module identifiers in each RTL file now have distinct names. The top name also changes in the testbench and project metadata. The verifier undoes only those substitutions and checks all eight files per project against the archived registry. No original evidence is rewritten.

### What should I see?

The two individual scoreboards each check 576 trials. The combined baseline issues 2,400 alternating transactions and counts 38,400 rising edges. All 259,200 returned bytes must match. The SHA-256 of those interleaved bytes is `8f820a7902b873ea21d6b63eafa7cd43a01538e368d3dc2ad1b0ebc899dc81db`. Each order uses 310 distinct programs in 1,200 transactions. The Yosys check compares the renamed logic against each restored parent. A deliberate exchange of the enable connections must fail for both projects.

The fault tests use zero-based positions in the interleaved streams. Each transaction contributes 108 reply bytes and 124 host steps. A dash means that stream was completely unchanged.

| Deliberate error | First different reply byte | First step with a different number of edges |
|---|---:|---:|
| Exchange both selectors | 486 | — |
| Map both selectors to slot 0 | 594 | — |
| Map both selectors to slot 1 | 486 | — |
| Insert a third C1 edge | 79 | 69 |
| Insert an edge on the first stopped read after capture | — | 70 |

The last case passes a byte-only check. A clock trace is essential even when every response is correct.

### What the proof covers

The registry check recovers each parent by reversing just the identifier changes. Yosys then flattens the parent and proposed RTL. The checker follows every positive-edge D flip-flop on the common clock. It binds the 142 unique stored bits to the 13 register names and rejects missing, duplicated or differently clocked bits. Wires that are aliases of a register keep their connections.

The first SAT query checks that synchronous reset clears every next-state bit in the parent from any starting state. The second query compares both circuits for every common 142-bit state and every common input, including reset. It compares the next state and all 24 output bits together. Therefore one reset edge establishes equality, and each later common edge preserves it in the two-state model. The deliberately exchanged enables must yield a counterexample. This proof covers each project separately. The two-project selector is exercised by simulation.

### Why test the selector separately?

With zero inputs the first two checks invert a different physical lane. Both orders return the same answers. The next two enable Direct alone and Neural alone. Those responses expose an address swap. The controller checks do not establish which arithmetic graph drives a register. A correct implementation must also trace the cell connections for each final layout.

The testbench takes the original 124 host steps for each transaction. The two C0 writes arm the setting. Two C1 edges use data AD. The host reads 27 bytes in both directions before and after those edges. The simulator receives requests only. Python compares its replies with the two separate RTL and mapped reference streams. The baseline covers all three sets of 400 guards in both projects. Repeated logical programs in different timing scenarios remain repeated observations of the same logic.

Five negative controls use just the first eight transactions. The first four transactions check lane polarity and the next four check the enable map. The last two faults insert a clock edge at different points. The clock record is an internal simulation monitor. A real capture requires an independent, calibrated measurement of the delivered edges.

### What the experiment cannot establish

`SV_CARRY_LOGIC` replaces the delay line with ideal logic. The selector is a test fixture with inactive clocks held low. It is not a Tiny Tapeout implementation. No frequency, power, isolation delay or manufacturing claim follows. The old GDS, routed netlist, powered netlist, SDC and SPEF hashes in `pair.json` identify **historical** views. No integrated views exist. The four density markers per issued block remain open. Unique names, slot availability, final geometry, power, equivalence, design rules, device checks, extracted timing and clock delivery still require review before any approval.

The project source and [fabrication checklist](https://github.com/nazeeh111/Silicon-Verdict/blob/main/docs/fabrication-window.md) give the remaining steps. Do not connect a board or submit an archive using this rehearsal.

## Reproduce from the Silicon Verdict checkout

```sh
python3 -B -m asic.carrytile.bypass.pair.package --run
python3 -B -m unittest -v asic.carrytile.bypass.pair.test_pair
```

The first command in this section reconstructs the projects and all requests from source, verifies the historical reports, checks each archive member against the reconstruction and runs the unpacked kit. To create a separate copy use `--write path/to/new.zip --run`. Existing output files are refused.
