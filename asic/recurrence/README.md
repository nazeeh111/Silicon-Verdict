# What happens between two clock edges?

**One DSP choice changes direction when the test changes.** In the two-tile design, static timing across the eight stored bits favors Binary for 21A + 25Q. On a selected transition into bit 1, two conditional estimators and a transistor-level capture sweep favor Skew. The broader ranking is hard to test. None of the 36 reported lane maxima has an input that also keeps the other gate inputs unchanged under the prescribed two-edge sequence.

[Inspect a simulated capture](https://nazeeh111.github.io/Silicon-Verdict/feedback/#view=capture&corner=tt&prep=patient) · [Plan](plan.md) · [First scores](records/analysis.json) · [Second search](extension.md) · [Physical input files](../../manufacturing/dsp/) · [Bench procedure](../../bench/feedback/)

There are no device observations. These are deliberately different questions on the same design. A full-word maximum and a particular transition can disagree even with perfect delay prediction. Equivalence at slow clock speed says nothing about which bit will fail first.

## Distinguish a report from a test

[Path table](../deployment/reference/paths.csv) · [Clock and gate details](../deployment/reference/paths.json) · [Solver and fault logs](../deployment/reference/solver.json) · [Original timing archive](https://github.com/nazeeh111/Silicon-Verdict/tree/fc0dd07d85a74dddd4da7de93363850fdcb1f12d/audit/recurrence/analysis)

The following is a retrospective check of disclosed SV5 data while developing a [prospective assignment test](../deployment/plan.md). It examines the single setup path returned for each of eight D pins in twelve arithmetic lanes and three process views. The launch state is a byte B. On the first edge an unsigned A advances each lane to C = xA + yB modulo 256. Keep A and command 47 fixed for a second edge. For each view, inspect all 65,536 possible A and B pairs in the actual routed logic. Because each x is odd, all ordered B and C states occur exactly once in each lane.

| Reported paths | Total | Required directions possible | Other pins equal at endpoints | Other pins certified stable |
|---|---:|---:|---:|---:|
| Fast | 96 | 20 | 17 | 14 |
| Typical | 96 | 16 | 14 | 13 |
| Slow | 96 | 17 | 15 | 14 |
| All views | 288 | 53 | 46 | 41 |
| Subset at each lane's maximum | 36 | 2 | 0 | 0 |

There are 126 different directed chains and 17 different limiting chains. Every limiting row ends at bit 7. The two that can make all the reported transitions are lane 2 in the typical view and lane 6 in the fast view. Seven and five input words respectively give the required directions, but each word changes at least one side input. Equality at two instants is itself insufficient to exclude glitches. Ternary propagation supplies a stronger sufficient condition for stability. Both the forward checker and a backward pin traversal found the same stable masks for every row. Those 41 rows end at bits 0, 1 and 2 (32, 1 and 8 rows respectively).

A [separate Yosys miter](../deployment/confirm.py) reads the original cell pins and connects two combinational copies through all 124 next-state bits. It checks **emptiness or the smallest satisfying word** of each direction and endpoint-equality predicate. It does not establish each population count or prove analog stability. Denying one positive case produced the predicted counterexample A = 1, B = 0. Six distinct witness words and four sentinel words ran against the intact zero-delay gate circuit. All 960 bus reads and 1,136 internal pin checks matched. Forcing one D input and adding a third pulse were both detected. [Machine result](../deployment/reference/replay.json).

An unsupported path can still contribute a transient hazard. Other paths to the same endpoint, and tied paths absent from the reports, could give different results. These checks do not bound the physical clock of any lane.

A [fresh Linux workflow](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49268358253) recovered the same 288-path report byte for byte as the local run. Both negative controls triggered. A wrong gate input failed the first directed snapshot. A third pulse returned 0xA7 where 0xA3 was expected. The [original clean-checkout attempt](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49267445382) stopped on an absent timing library. Moving library verification ahead of the first path traversal resolved it. Run `python3 -m asic.deployment.confirmation --fetch` to check all five public result files against the [archived identity](../deployment/reference/path-check.json). This is a second execution of our own check. Independent laboratory replication remains open.

## When the comparison is reachable

The [frozen panel](forecast.json) has one hash draw and two deliberate disagreements, with two copies of each program. The controller holds fifteen separately writable bytes plus a four-bit pulse monitor. The original conditional screen cleared **zero of the three DSP questions** at a 25 ps sensitivity radius. Across those and the twenty earlier adder and FIR questions, three passed, all for the searched adder comparison. The [full table](records/contrasts.csv) has two copies per corner for every question. Keep those dependent observations together.

The second search conditions the references on what actually changes. It recovers a conditional contrast at A = 205 with B = 2 for the model-proposed Skew and Binary. The target lanes advance 2 → 3 → 28. Bit 0 rises on launch and bit 1 must fall on the data path. Both copies reuse the original data paths. Expanding the stimulus population also finds a representative at A = 1 and B = 2. It reuses those same timing commands. The [population audit](records/population.json) keeps bit counts separate from distinct words.

| Period criterion at 21A + 25Q | Fast (ps) | Typical (ps) | Slow (ps) |
|---|---:|---:|---:|
| Held maximum, Binary minus Skew, copy 1 | −513.568 | −789.570 | −1,240.883 |
| Held maximum, copy 2 | −241.808 | −391.884 | −611.317 |
| Directed bit 1 setup, Binary minus Skew, copy 1 | +140.770 | +220.556 | +347.701 |
| Directed bit 1 setup, copy 2 | +174.416 | +253.520 | +417.167 |
| Revised transient bracket, copy 1 | +120 to +160 | +210 to +240 | +340 to +380 |
| Revised transient bracket, copy 2 | +140 to +180 | +210 to +240 | +360 to +400 |

The first four rows are differences of reported setup requirements. The final two rows are conservative differences between tested failure and pass brackets for one bit in a reduced circuit. The [six sweeps](../../characterization/transient/) include a failed preparation and all 115 trials. A single period cannot be assumed to separate the implementations. Read the [clock checks](../../characterization/carrier/) and [allowance analysis](../../bench/feedback/#how-many-clock-settings) before interpreting the signs.

## Fabrication remains on hold

The [one-tile attempt](input/one-failure.json) reached 104.9% utilization during hold repair. The [two-tile build](input/two.json) and [repeat](input/two-repeat.json) used the same 202.08 × 313.74 µm footprint. [Eighty of 96 files](records/repeat.json) match exactly. The remaining changes were removed by documented metadata normalization. Both runs passed ten Tiny Tapeout checks. The [state proof](records/proof.json) covers arbitrary register contents and five deliberate faults. The [standalone checks](silicon-checks/two/) still report four density markers. The [diagnostic fill](../../manufacturing/dsp/density.md) and [three extraction comparisons](../../manufacturing/flat/) grant no waiver.

The [serial FPGA demonstration](../../fpga/scope/) exercises functional readout with a running clock. The [ASIC procedure](../../bench/feedback/) instead requires a stopped clock between operations, a separate pulse record, preflight of all reference outputs, signed-off operating limits and a public prediction freeze. The count 0xA3 alone can miss a late third edge. The review ZIP is an input to engineering review. Approval, final integration, equipment and device access remain open.

## Reproduce

Run at the project root with Python 3.12 or later. The first four commands work offline. The last repeats the legal-state search and uncut simulation, rebuilds the SAT queries and verifies the public timing archive. It needs the pinned OSS CAD Suite and network access. Omit `--eda --fetch` to rerun just the exhaustive logical check with the cached and hash-verified libraries. On a new checkout keep `--fetch` to populate that cache.

```sh
python3 -m asic.recurrence.audit
python3 -m asic.recurrence.mass
python3 -m asic.deployment.history
python3 -m manufacturing.recurrence --out build/dsp-review
python3 -m asic.deployment.history --read --eda --fetch
```

[Archived workflow inputs](../../.github/workflows/recurrence.yaml) · [Incomplete attempts](attempts.md) · [FPGA driver](../../fpga/snapshot_audit.py) · [Operator guide](datasheet.md)
