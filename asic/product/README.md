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
