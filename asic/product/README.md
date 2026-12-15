# What can the multiplier instrument exercise?

**A programmable mask makes more of the reported paths testable. None of the 22 longest mapped paths has a legal pair with the exact reported directions.** This is a result about selected timing reports and settled Boolean values. It cannot rule out a physical timing failure, a glitch, a different choice of internal polarities or an alternative path.

[Protocol](protocol.md) · [Predeclared test](plan.md) · [Designs and FPGA trials](../../benchmark/product/) · [Paired witness follow-up](common.md) · [Original Linux screen](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49275282236)

## What changed

One 16-bit register contains the two bytes to multiply. For any initial state U and desired state V, compute M = F(U) XOR V with F the full byte product. Store the same mask M beside the six words. Each update writes F(Q) XOR M. The first edge launches V. The second captures F(V) XOR M. A correct first transition does not validate the second. Both the expected state and the mask can be checked while stopped. A null transition where F(U) = F(V) has no expected result change.

Only two ingredients are required for the counting argument. Each settled circuit wire has a 65,536-entry truth table and the mask allows any pair. The tables identify one set of initial words satisfying the first half of a signed path and another set of final words satisfying its second half. The product of the set sizes counts compatible pairs. To add the condition of equal off-path inputs, split the sets by each off-path bit and sum the products for equal signatures. This examines a 2³²-element domain without storing 2³² rows. A single-change test instead uses a bit permutation. Ternary propagation with only the changing input unknown gives a sufficient condition for each side pin to stay fixed.

### Pre-placement, typical library

Read one reported maximum per output, giving 16 paths per method. Counts in the table are numbers of reported paths with at least one witness. All are model results.

| Allowed transitions | All reported directions | Also equal side inputs | Also stable by ternary propagation |
|---|---:|---:|---:|
| Feedback with M fixed to zero | 39 | 37 | Outside this check |
| Any programmable pair | 85 | 79 | Outside this check |
| Single-bit change | 78 | 74 | 67 |

The [352 rows](records/mapped-paths.csv) come from 22 labels on one function. Their libraries and much of their logic overlap. No binomial interpretation is appropriate. Every one of the 22 design maxima is missing even a direction witness. The [solver checks](records/mapped-solver.json.gz) tested 1,720 impossible predicates and 392 positive examples, plus 22 deliberate counterexamples. Exact counts and the 67 stable witnesses come from enumeration. The six SAT predicates cover direction and settled-side tests for each of three domains. SAT does not check the counts or certify temporal stability.

Every ideal fixture has between four and sixteen [fanout warnings](records/mapped-warnings.json). The library limit is eight loads. The maximum is 21. Of the 272 violations, 271 are launch drivers and one is an internal Booth gate. A separate traversal counts gate inputs using the library's unit fanout load. All ideal rows are included for the logical comparison. **Zero are qualified placements.**

### What a ranking can hide

The order changes in 182 of 231 label comparisons when replacing the design maximum with the largest reported row admitting a programmable, equal-side witness. Each program can retain a different subset of endpoints. This comparison can favor the program whose longer paths are harder to exercise. It is a diagnostic about selection. No improvement or hardware frequency follows. See [the full table](records/mapped-totals.json).

For the three programs picked before routing, the individual equal-side maxima end at bits 3, 3 and 8 for Direct, the published CSA-Wallace design and Prefix, respectively. The first two have 262,144 common pairs for those maxima. The three-way intersection is empty. Only bits 0 and 1 have a common equal-side pair across all three. One [shared test](records/mapped-common.json) sets U = 259, V = 771, M = 768 and expects 777 after the second edge. It is one of 4,096 shared single-change witnesses to bit 1.

A [separate diagnostic](exercise.py) holds only the input and final polarities fixed and requires a toggle on every path wire. Seven design maxima now have a witness. Prefix bit 14 has 17,491. For example, 2,404 → 19,446 changes six off-path pins and reverses wires `_202_` and `_211_` relative to the original report. An IHP cell simulation independently checked 19 distinct implementation and transition cases, comparing 12,182 settled signal values and rejecting a wrong input. No original path delay is assigned to an altered chain.

## Reproduce

From the root, use Python 3.12 or later. The first five commands are local checks. The compressed records include the full counts, first witnesses, miter, scripts and logs. The final three commands fetch the published inputs and rebuild the calculations, including Yosys SAT and Icarus with the pinned standard cells.

```sh
python3 -m asic.product.coverage mapped
python3 -m asic.product.transcripts mapped
python3 -m asic.product.fanout
python3 -m asic.product.exercise mapped
python3 -m unittest asic.product.test_pairs
python3 -m asic.product.fanout --fetch
python3 -m asic.product.coverage mapped --eda --fetch
python3 -m asic.product.exercise mapped --eda --fetch
```

The chip [assembly recipe](device.py) detaches the 32 shell registers, keeps the three mapped networks and places them twice in reverse order. Its repeated words have separate state. The XOR, write controls and replicated clock tree will contribute to integrated timing. The [source manifest](records/implementation.json) and [matched build inputs](records/suite.json) preserve exact identities. The two-tile build is the planned option. No manufacturing approval, operating permission or measurement follows from this experiment.

## State and readback before placement

[The proof archive](records/preflight.json.gz) contains the released core, mapped design, mapping recipe, cell totals, regenerated miter, per-claim scripts and solver logs, testbenches and simulation outputs. Check the [summary](records/preflight.json) with `python3 -m asic.product.preflight` and exercise the corruption tests with `python3 -m unittest asic.product.test_preflight`. For a fresh tool run use `python3 -m asic.product.preflight --fetch --rerun build/masked/repeated` in a new build directory. Binary tool versions matter for strict netlist comparisons.

Each of the six data claims includes all 16 bits of one word. The controller claim covers the other 28 state bits, the output ports, clocks and inactive asynchronous resets. A final claim checks that this decomposition covers the complete next-state and port relation. Each symbolic transition starts with an arbitrary 124-bit state. Eight deliberately incorrect properties all yield a counterexample. Yosys estimates 32,096.2824 µm² of cell area before placement.

The source with functional cell models passed 65,568 trials and 4,196,352 stopped readbacks. Its 65,536-pair sequence uses each U and each V once, with V = (9817 U + 33823) mod 65536. This permutation covers one V per U. The other 32 tests include equal-product controls and separate lane writes. The independent mapped-netlist simulation took the first 256 sequence pairs and all 32 controls. Both simulations exercised 18 extra guards and detected each of five deliberate input, mask, pulse and readback errors. The additional delays in the bench allow settling and have no interpretation as measured cycle times.

## Can all six copies be exercised together?

In the [pre-layout integrated design](records/mapped-projection.json), a single-bit change has 16 × 65,536 possible input transitions. Count one case for each result bit that changes. This gives 4,848,672 changing cases in 200 of 256 launch/output positions. **1,827,176 cases pass the stable-pin rule in all six copies.** The same transition may change several bits. The conditional search uses only these strict checks on the eventual routed circuit.

| Copies requiring the same test | Stable pins | Boolean independence | Positions under stable pins |
|---|---:|---:|---:|
| Operator and published, four words | 2,068,870 | 2,507,330 | 187 |
| Operator and proposed, four words | 2,096,024 | 2,409,684 | 177 |
| Published and proposed, four words | 1,851,886 | 2,409,514 | 185 |
| All six words | 1,827,176 | 2,409,514 | 174 |

Why do two equivalent copies differ? At the first Prefix word, the final AOI21 at bit 1 has a switching A1 and a fixed-low A2 when bit 1 is launched. In the second copy, the held control blocks that change in a separate cell. The first fails the literal stable-pin test for all 24,576 cases that the second passes. The corresponding differences at bits 4 and 6 are 32,768 each. Independently propagating flags forward produced the same stable-pin masks as tracing candidate paths from D back to Q, including these exclusions.

A [follow-up test](projection.md) allows an unresolved pin when the gate output is independent of it for both levels of the path input. It restores equal **counts** in the two replicas and gives 200 common positions. The cell's internal voltages and delays may still depend on the changing pin. The 582,338 additional shared cases never enter the primary sample.

```sh
python3 -m asic.product.projection mapped
python3 -m asic.product.projection mapped --fetch
python3 -m unittest asic.product.test_projection -v
```

[FPGA demonstration](../../fpga/product.md) · [Integrated timing and stimulus selection](activation.md) · [Independent single-bit traversal](chains.py) · [Full ordered pairs](feasibility.py)

### Check a transition in every comparable position

For each launch bit, result bit and method pair with at least one strict witness, [the gate exercise](positions.py) takes the first such transition in increasing U order. There are 187 + 177 + 185 = **549 trials**. Repeats across methods and result bits are intentional. Each trial verifies both copies of both methods on its proposed paths and checks all six output words.

The simulator first loads U and rehearses a single edge to V, then reloads U and applies two edges. In each phase it reads every address twice before and after clocking. These 70,272 stopped reads and 191,532 settled pin comparisons passed in the mapped circuit. In a separate run for each of the 16 launch bits the bench flipped its first expected pin value. All 16 negative controls failed at that check. These tests establish agreement at settled logic levels. They leave pulse arrival, internal hazards, setup and hold open.

Check [the compressed test record](records/mapped-pins.json.gz) with `python3 -m asic.product.positions` or rebuild the complete set using `python3 -m asic.product.positions --fetch` with Icarus on PATH.

### Repeat the path test after routing

The [routed endpoint table](records/placed-paths.csv) covers 22 labels, two opposite placements, three cell corners and 16 output bits. All 44 fixtures passed the recorded checks. The translations from the 44 routed netlists are bound to their [solver scripts and logs](records/placed-solver.json.gz). Every individual maximum in these 132 views failed the required wire directions even with the mask. This says that a steady before-and-after trace of those transitions is impossible. It cannot rule out a hazard during a transition.

| Constraint on selected paths | Endpoint rows with a witness / 2,112 |
|---|---:|
| Plain feedback, specified wire transitions | 207 |
| Plain feedback, other pins also equal at both ends | 154 |
| Programmable mask, specified wire transitions | 610 |
| Programmable mask, other pins also equal at both ends | 460 |
| One input bit and other pins structurally stable | 425 |

For the three programs planned for the chip, each placement admits a different [common test](records/placed-common.json). At the left assignment only bit 0 works for all three when the off-path pins must have equal end values. Of the 268,435,456 such ordered pairs, 16,384 single-bit cases pass the stronger stability rule. One example is U = 1, V = 257, mask = 257 and second state 256. On the right, bit 1 alone works. There are 16,777,216 pairs with equal off-path values and 4,096 stable single-bit cases. The example 259 → 771 gives second state 777. These counts hold across all three cell corners for each assignment. No single transition met all three programs' individual equal-pin maxima.

The independent Icarus runs checked 24 transitions on the left and 21 on the right. Together they compared 30,260 settled signal values with the Boolean calculations. Each run detected the deliberately corrupted input. The relaxed polarity diagnostic yielded 7–11 accessible maxima per view. No relaxed test inherits the static delay of a different polarity chain.

```sh
python3 -m asic.product.coverage placed
python3 -m asic.product.transcripts placed
python3 -m asic.product.exercise placed
python3 -m asic.product.coverage placed --eda --fetch
python3 -m asic.product.exercise placed --eda --fetch
```

### What changed in the two-tile routed circuit?

The [first two-tile build](records/launch/mask-report.json) passed the project prechecks and 288 gate trials. The local [arbitrary-state proof](routed.py) used the exact 124 state bits from that routed graph. All eight intended properties passed. Eight incorrect properties gave counterexamples. The netlist labels the shared bus `mask[15:0]` instead of the original bytes 13 and 12. The [first analysis job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49391939771) stopped at that name. The new checker binds each renamed bit and [decodes escaped SDF names](escaped.py) only where they match the gate inventory. It round-trips every converted delay file before reading it. These changes leave the layout and the prediction formulas intact.

| Same transition on the indicated words | Before routing | After routing | Positions after routing |
|---|---:|---:|---:|
| Operator and published | 2,068,870 | 2,034,966 | 185 |
| Operator and proposed | 2,096,024 | 2,152,580 | 178 |
| Published and proposed | 1,851,886 | 1,874,834 | 185 |
| All six copies | 1,827,176 | 1,850,964 | 174 |

The number of positions shared by all six remained 174, but the set changed. Input bit 1 to output bit 1 gained 24,576 strict witnesses. Bit 12 to bit 12 lost all 788. No other all-six position changed its count. The two routed copies of the published design disagree at (12,12), with zero versus 2,472 strict witnesses. The more permissive Boolean check gives 2,409,514 shared cases at 200 positions, unchanged in total.

The [routed test archive](records/mask-pins.json.gz) covers 548 pair and bit positions. It includes 70,144 stopped reads and 221,088 pin comparisons against predictions at both settled levels. All 16 injected pin errors were detected. These are gate simulations. Physical timing, density closure and operating approval stay separate.

```sh
python3 -m asic.product.routed
python3 -m asic.product.projection mask
python3 -m asic.product.positions --routed
python3 -m asic.product.routed --fetch
python3 -m asic.product.projection mask --fetch
python3 -m asic.product.positions --routed --fetch
```

The [full block checks](silicon-checks/mask/manifest.json) cover 6,423 placed instances. The [device comparison](silicon-checks/mask/deep.json) matches the reference with 27,300 MOS devices including multiplicity. Both the flipped connection and transistor-width controls fail. The [standalone IHP deck](silicon-checks/mask/drc.json) reports global Metal2, Metal3, Metal4 and TopMetal1 density violations. The [conditional bound](../../manufacturing/panels/bounds.json) for rectangular Metal2 islands of at least 2 µm with 600 nm mutual spacing and 420 nm wire clearance is 32.877%, below 35%. The more permissive model leaves the question open. No conclusion about the assembled die follows. **Keep this stream on hold.**

### Can the two-tile layout be rebuilt?

A [second implementation run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49391220055) reproduced the first run's OASIS, DEF, LEF, Verilog and post-route timing reports byte for byte. The [comparison](records/launch/mask-comparison.json) lists the 16 files with raw differences among 96 files. In GDS, the only excluded records were 43 dates. The nominal SPEF and three SDF files also matched after removing dates. Both raw archives remain available with their original dates and hashes.

Run `python3 -m asic.product.delivery mask --compare` with the pinned evidence and kit branches available locally. Supply `--fetch` to retrieve them. This reruns the comparison of two builds on the same toolchain. The density findings and fabrication hold apply to both.

## What changed in the two-tile multiplier?

The [pre-layout forecast](records/integrated-forecast.json) compares three pairs of the same three programs. For each, take the largest delay requirement over 16 data endpoints on the slower of two copies. The [integrated report](records/mask/study.json) uses the actual routed cells and clocks. The reported differences below are first minus second, in picoseconds. Positive favors the second method.

| Pair | Isolated typical | Integrated typical | Fast | Slow | Every copy clears ±25 ps |
|---|---:|---:|---:|---:|:---:|
| Direct vs Wallace | −35.093 | +122.612 | +91.383 | +142.980 | No |
| Direct vs Prefix | +327.427 | +401.823 | +301.378 | +625.655 | Yes |
| Wallace vs Prefix | +362.520 | +279.211 | +209.995 | +482.675 | Yes |

Wallace denotes `u_CSAwallace_cla8`. Prefix is the session proposal. The primary estimate reverses one of three pairwise orders. Choosing Direct over Wallace would cost 122.612 ps (2.63%) for this pair and endpoint. **The choice among all three stays Prefix.** Also, one Direct copy looks 233.358 ps slower than its paired Wallace copy and the other looks 113.040 ps faster at typical conditions. A worst-copy estimate can hide this disagreement.

The [288 endpoint rows](records/mask/timing.csv) come from 96 state bits in each of three library views. No data-bank maximum in any view admits even the required transition directions under the shared mask. Single-input stable-side witnesses exist for 9, 12 and 9 rows in fast, typical and slow libraries respectively. These results concern the specific reported paths. They do not rule out slower unreported paths. The [path-conditioned timing model](timing.md) also has a [transfer report](records/transfer-mask.json) and a [replica table](records/copies-mask.csv).

### Before the directed timing query

The [activation rule](activation.md) uses a different estimand. It asks for a common transition at one output bit. We tested all 16 launch bits against all 16 result bits, using the same 65,536 initial words. The [frozen selection](records/mask/selected.json) keeps the 24 hash-based draws as well as the three targets.

| Pair | Feasible triples | SDF score above 50 ps | Target U → V | Output bit | Predicted winner | Score, ps |
|---|---:|---:|---|---:|---|---:|
| Direct vs Wallace | 2,034,966 | 25,246 | 10250 → 10254 | 7 | Wallace | 144 |
| Direct vs Prefix | 2,152,580 | 12,815 | 62481 → 54289 | 12 | Prefix | 195 |
| Wallace vs Prefix | 1,874,834 | 2,376 | 44474 → 44475 | 9 | Wallace | 149 |

A triple is (launch, result, U) for one comparison. The score is the lesser of control headroom and pair separation across all three views using SDF intervals. Counts describe possible stimuli in a model. They are dependent. No physical trial follows from these scores. For a full-position diagnostic at lower acquisition count see the [separate minimum suites](../compaction/).

```sh
python3 -m asic.product.trials mask
python3 -m asic.product.cost mask
python3 -m asic.product.replicas mask
python3 -m asic.product.trials mask --fetch
```

The last step rebuilds the report from the [complete timing run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49398110503). It includes the formal records, functional trial, placement and original clock and data reports. All timing numbers here describe simulation or tool output only. The manufacturing hold remains in effect.

### After the directed timing query

The [input lock](https://github.com/nazeeh111/Silicon-Verdict/blob/71b90bc8fb6d51116c88686643ced8ff883483ad/asic/product/records/mask/selected.json) predates the [conditional query](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49419323518). All 324 directed reports matched the requested clocks, pins, transitions and wires. The [settled gate control](records/mask/probes.json) checked 10,060 internal pin values and 3,456 bus bytes and stopped on a changed expected pin. The [second reader](activation_audit.py) reconstructs each signed advantage directly from the four periods in each view.

| Prespecified winner and competitor | Minimum advantage, ps | Minimum headroom over control, ps | Joint screen |
|---|---:|---:|---|
| Wallace over Direct | 412.262 | 417.268 | Pass |
| Prefix over Direct | 564.258 | 457.617 | Pass |
| Wallace over Prefix | 475.658 | 334.746 | Pass |

For the last pair, **the target and the worst endpoint favor different methods**. At the typical corner, Wallace's slower copy beats even the faster Prefix copy by 755.245 ps at bit 9 under the selected transition. Taking each method's worst reported period instead favors Prefix by 279.211 ps. Measuring one response cannot adjudicate both estimands.

| [All stimuli](records/mask/transfer.csv) | Count | SDF above 50 ps | Conditional above 50 ps | Both |
|---|---:|---:|---:|---:|
| Selected | 3 | 3 | 3 | 3 |
| Reference | 24 | 1 | 5 | 1 |

These 27 trials reuse three programs on one routed macro. Each stimulus tests the stated order under a particular set of stable side inputs. The 50 ps cutoff is a sensitivity check, with no probability assigned. The [mixed follow-up](../mixed/plan.md) tests the Wallace–Prefix comparison and a filter contrast in new assignments. The physical hold still applies.

```sh
python3 -m asic.product.conditioned mask
python3 -m asic.product.activation_audit
python3 -m asic.product.activation_audit --fetch
```
