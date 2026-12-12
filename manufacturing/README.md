# Manufacturing evidence and engineering review

**Engineering candidate only.** These files describe a macro for a shared shuttle. No job here purchases, registers, submits, programs or powers hardware. Neither staff review nor acceptance by a foundry is implied. Read the [operating limits](../characterization/access-and-cost.md) before seeking approval.

[One-bit probe](probe/) · [Three original review kits](candidates/) · [Eight-layout comparison](comparison/) · [Pre-bench forecasts](predictions/) · [Which paths can switch?](../characterization/exercise/)

The [additional device and rule checks](devices/) match eleven original layouts hierarchically and reject 22 deliberate schematic faults. SV1 still fails flat port recognition. The broader IHP rule set reports four standalone density markers on each of the eleven blocks. [Metal fill bounds](density/) explain why three layouts cannot reach the isolated M2 threshold by rectangular fill alone. The original TT archives remain unchanged.

## Reference design

[Primary TT archive](sv1/tt_submission.zip) · [Repeat TT archive](sv1/repeat.zip) · [Machine comparison](sv1/reproduction.json) · [Combined reports](sv1/reports.zip)

Both TT ZIPs are the exact action artifacts. Each contains source, project metadata, instructions, license, GDSII, OASIS, Verilog, LEF, nominal SPEF, PDK revision, resolved settings and statistics. The documentation inside is historical. Use the matched source revision to rebuild, and the current [evidence guide](../README.md) to interpret the results. The combined report archive stores each distinct non-submission payload once under its SHA-256 name. The two JSON inventories restore paths. No report is interpreted as a physical observation.

| Build | Hardware inputs | Run and records | Original archive SHA-256 |
|---|---|---|---|
| Primary | [2cad3b5](https://github.com/nazeeh111/Silicon-Verdict/tree/2cad3b5ef0466ac8a673bc683526af39f390d2d0) | [Jobs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48936182704) · [Files](https://github.com/nazeeh111/Silicon-Verdict/tree/2c162310f78ade9ed62de24ebaae37e77a7d4113) | `4576b0a3acbf62ea0f13b730fd260581a8aa654726e986c719c9c36a54786d70` |
| Repeat | [f8b32ac](https://github.com/nazeeh111/Silicon-Verdict/tree/f8b32ace7d3184e131d4bb02f7b1b31ad156d63a) | [Jobs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48938314080) · [Files](https://github.com/nazeeh111/Silicon-Verdict/tree/68c0542adbcc5a450328fe9f2be20adf796886a1) | `466f95a502b1f54fb7a7a4e285b3d0c1c62307b9a70355907480690adac09bc9` |

## Verify and rebuild

From a checkout run the following commands. Only the last two need network access to recover a separate copy.

```sh
python3 -m manufacturing.records
python3 -m manufacturing.records --extract build/verified
python3 -m manufacturing.records --fetch --out build/recovered
cmp manufacturing/sv1/reproduction.json build/recovered/reproduction.json
```

To generate new layouts on a public fork, run the manual [IHP physical verification workflow](../.github/workflows/gds.yaml) from the matched hardware revision. It runs LibreLane 3.1.0rc1 and Tiny Tapeout support tools a329b99e on IHP SG13CMOS5L e73adb40. Check out an exact revision of the action, PDK and tools. Record all image, host and dependency changes. Download the three jobs' archives before they expire. Recompare the new GDS with the original using the timestamp-only procedure in [records.py](records.py). A fresh run must receive a new evidence record even if its geometry is unchanged.

The two existing builds used the same RTL, configuration, pinout, testbench and job definitions. Eighty of 96 selected build outputs are byte-identical, including OASIS, DEF, LEF, Verilog, the rendered layout and all register path reports. Sixteen differences disappear after removing the two build identities, elapsed times, routing runtime fields and date fields. For GDSII only the 24 timestamp bytes of each BGNLIB and BGNSTR record are removed from comparison, with no geometric sorting. Fifty such records occur. For SPEF only the DATE line is replaced. The original archives and unmodified files remain available. The running time of a test does not enter a performance comparison.

## What the flow actually checked

The 202.08 × 313.74 µm block occupies two digital tiles. The flow reports 131,002 µm of routed wire. All three nominal-interconnect process corners pass its 20 ns clock constraint. Worst setup slack is 7.608 ns and worst hold slack is 0.086 ns. The setup number includes I/O paths and cannot be inverted into a lane frequency. The generic SDC includes 4 ns input and output delays, 0.25 ns clock uncertainty and 0.15 ns clock transition. The [separate OpenSTA run](https://github.com/nazeeh111/Silicon-Verdict/tree/7e8b9225d36240f16f33d6a6e1e8824fbff07caf) checks register timing and pulse widths with routed parasitics. The nominal SPEF is shared across library corners. Interconnect extrema and within-die variation remain outside this model.

| Check | Scope and exclusions |
|---|---|
| Routing, antenna, power connectivity | Zero reported detailed-route DRC and antenna violations. Power grid connectivity passed. The IR model has no package-specific voltage-source locations. Power is a tool estimate. |
| DRC | Magic reported zero errors. The standalone Tiny Tapeout KLayout main rule table, zero-area and label checks had no markers. The flow's own KLayout DRC and XOR steps were disabled. These are distinct from the precheck. The [stream audit](../characterization/results/streams.json) also compares the GDS and OASIS encodings. |
| LVS | Netgen found a unique top-level match with standard cells as black boxes. Cell interiors, package and complete shuttle integration are outside this comparison. |
| Simulation and proof | The official gate job checked 15,180 reads. The longer pinned-cell run checked 3,605,580 zero-delay reads. The [transition proof](../characterization/results/state.json) checks 392 state bits and 24 output bits under the library Boolean model. None tests analog timing behavior. |
| Parasitics | Exactly seven unannotated clock dummy outputs, clkload0/X through clkload6/X, have no connected sinks. No partially annotated drivers were reported. Inspect the raw checks.rpt files. The filtered count alone would hide this detail. |

### Warnings to carry into review

The [original hardening log](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48936182704/job/150509942423) reports fallback SDC, no hard macros on one PDN grid, template power pins omitted from signal handling, automatic placement-density increase and an intermediate stalled placement negotiation. Final checks passed. The router skipped seven LEF58 enclosure declarations lacking CUTCLASS. The separate DRC results matter here. A long-wire threshold was unset and power-source locations were unspecified. The full shuttle team must confirm power delivery, pad loading, clock quality, density/fill, ESD, applicable foundry decks and any required waivers. The [precheck report](sv1/48936182704.json) is evidence of the listed checks only.

### Decision boundary

The original layout can censor three lanes at nominal static timing even with ideal equipment. The control monitor, operating envelope and pulse delivery must be resolved before choosing what to fabricate. Review the [counter study](../asic/counter.md) and [select-to-capture alternative](../bench/phase.md) separately. Freeze predictions, plans and the exact manufacturing GDS before testing. Never substitute a differently mapped variant after a freeze. Only proceed with explicit approval for an identified revision, cost and service.
