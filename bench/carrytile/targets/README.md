# When a changed byte hides an unchanged bit

**Follow-up.** [Two complementary tests](../complement/) covered the 720 original input and bit pairs for persistent single-bit retention. The old target list missed 174 nominations under two different placements. A separate sweep tested every changing bit.

A two-pulse adder test can report the right result even if a register keeps its old value. Checking only for a visible change in each byte leaves a second problem. The specific bit nominated for timing may still hold the correct value before capture.

We tested this on six routed layouts. With the earlier [byte optimizer](../preload/), none of eight nominated readings in two example additions could distinguish a retained bit from a correct write. The new inputs expose all eight. Across the full panel, they expose 620 of 720 distinct input and bit pairs. That leaves 100 combinations where the same fault can still pass.

**Evidence.** [Prior plan](plan.md) · [Frozen operands](https://github.com/nazeeh111/Silicon-Verdict/commit/0e4bd98f74112cb8f4403dac2c86f2c68cfde238) · [Gate simulation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50709654706) · [Raw readbacks](https://github.com/nazeeh111/Silicon-Verdict/tree/a7438c99c3a6927eb41dede17ee30ed9ac0399b5/audit/carryline-reports) · [Checked report](records/report.json)

The experiment forces one register output to its preloaded value **after** a nominal capture in a functional simulation. The clock, controller and other bits operate normally. This tests a specific readout ambiguity. A late value arriving at D, an absent clock, an extra read pulse or an error in the clock witness needs a separate test. We have no measured device performance or defect probability.

[Open the capture lab](https://nazeeh111.github.io/Silicon-Verdict/bit-lab/) to step through a specific injection and export the before and after scans. The [electrical view](https://nazeeh111.github.io/Silicon-Verdict/bit-lab/#page=signals&view=5&d=neural&pair=modular&z=zoom) uses separate simulated voltages and reports the ambiguity of the closest fixed-target comparison.

## Two tests, one difference

In each pair, keep A fixed and flip only bit 31 of Q between runs. Q is the stored operand. Under a falling carry-in, the correct outputs for the two runs are `7FFFFFFF` and `FFFFFFFF`. The following table uses hexadecimal words. In both physical placements, the timing targets are among bits 29 through 31.

| Choice | A | Q for 31 low ones | Q for 32 low ones | Detectable observations |
|---|---|---|---|---:|
| Original | 00000000 | 7FFFFFFF | FFFFFFFF | 0/8 |
| Earlier byte optimizer | 0F0F0F0F | 70F0F0F0 | F0F0F0F0 | 0/8 |
| Best target-aware ordinary exchange | 630F0F0F | 1CF0F0F0 | 9CF0F0F0 | 4/8 |
| Target-aware modular choice | E10F0F0F | 9EF0F0F0 | 1EF0F0F0 | 8/8 |

The two last rows follow from exact enumeration with a shared A and the earlier minimum distances in every byte. The ordinary optimum is an arithmetic comparison. We simulated the first, second and fourth rows. There are 3,430,000 optimal common choices of A under ordinary exchange and 1,715,000 under modular exchange, before taking the smallest. The workings and hand predictions for this example were public before the census. The inputs were designed around known paths.

### Why the last bit matters

Write `P = A XOR Q` and `G = A AND Q`. The integer identity `A + Q = P + 2G` means that fixing P and the low 32 bits of the sum fixes exactly the low 31 bits of G. At a bit with P equal to one, the inputs may exchange places. At most other bits the two inputs are equal and fixed. At bit 31, `00` and `11` may also be exchanged because the carry-out is discarded. The pairwise equivalence is checked for arbitrary old and new inputs and either carry-in by [Yosys SAT](invariants.v). Do not use this relaxation if the circuit exposes the carry, saturates, or uses signed overflow.

For the first original input, the top bit of each operand must stay zero under ordinary exchange. Requiring a common A then fixes Q's top bit at one for the other input. Both retained values match their answers. Four observations in this pair use that bit. The wider class makes all four observable without lowering the earlier worst-byte distances of three and four. This argument concerns returned words. Carry propagation and the modular result alone cannot certify that two routed electrical waveforms are identical.

## What each constraint costs

Each of the 198 active additions has a set of result bits selected by at least one of the 36 lane and timing-view combinations. Counting each bit once within an input gives 720 tests. Counting each nomination separately gives 6,885 observations. The remaining 243 slots have no selected path and receive no credit. The 6,885 observations reuse the same inputs and bits across views. They are a deterministic census.

| Rule | Exposed input and bit pairs / 720 | Exposed nominations / 6,885 | Unchanged whole sums / 198 |
|---|---:|---:|---:|
| Original | 378 | 3,494 | 33 |
| Swap all differing bits | 350 | 3,606 | 2 |
| Swap alternating bits | 363 | 3,498 | 2 |
| Earlier byte optimizer | 359 | 3,260 | 2 |
| Ordinary, keep each byte guarantee | 612 | 5,996 | 1 |
| Modular, keep each byte guarantee | 620 | 6,076 | 0 |
| Ordinary, optimize targets only | 649 | 6,454 | 1 |
| Modular, optimize targets only | 652 | 6,495 | 0 |

Most of the additional coverage comes from changing the optimization objective. Relaxing the high-bit constraint adds eight exposed pairs with the byte guarantees, three without them. In the modular class the guarantees cost 32 exposed pairs across 30 inputs. There are 68 remaining undetectable pairs even with no byte floor. At those positions the propagation vector has a zero below bit 31 and the required register value is fixed. A different stimulus class or a separate witness would be needed.

The two launch directions may use different preloads. Each active input shares its chosen operands with the inhibited addition and the two bypass controls. The reported applied policy uses the protected modular rule, with the common-A constraint on the two headline settings. Those two substitutions leave the panel counts unchanged. Across the full 792-command sequence a correct result word never coincides with its preload for this choice. The earlier six-match lower bound applied to the smaller exchange class and shared inputs across launch directions.

## Two checks of the optimum

[Search](search.py) enumerates at most 256 possible A values per byte. It computes the corresponding Q from P, checks generation, and counts visible target bits. For a fixed floor, the best achievable number of visible bits is the sum of the independent byte optima. The number of maximizers is the product of their multiplicities. Break ties by maximizing local distance and then minimizing the byte of A. The special two-input comparison instead uses the smallest common A after meeting the floors and maximizing the eight observations.

[The checker](check.py) reconstructs targets from the earlier timing archive, traverses subsets of the changeable Q bits, recovers A by subtraction and convolves the count distributions. It checks the full [input table](inputs.json) for floors zero through four, per-byte protection, impossible floors, multiplicities and ties. [The aggregate table](findings.json) includes the denominators at each floor. Every optimum here concerns known circuits and the stated objectives.

## What the routed gates returned

We applied 720 single-bit tests separately in each of two lanes on six layouts for each of three policies. A normal two-pulse transaction supplies the actual preload. With the clock stopped after capture, the [testbench](faults.sv) forces the routed register output to this preload, reads all 27 addresses forward and backward, releases the force and reads both ways again. Every read is checked against the predicted full bank. The [reader](observe.py) repeats the check from the raw bytes and reconstructs the individual target nominations.

Across 25,920 injections the normal, forced and restored scans contain 4,339,008 bytes. For each rule the two lanes and six layouts repeat the 720 tests twelve times. The response changed in 4,536 of 8,640 original injections, 4,308 with byte optimization and 7,440 with the applied rule. These counts measure the ability to observe the modeled fault through the actual logic. They do not establish which input might produce more faults.

A separate four-edge probe recorded 90,288 readback bytes and 7,531,920 settled pin readings on the new inputs. Relative to the original, 63,932 pin values changed. Across 228,096 checks the transition and side-stability classifications were unchanged. All 93,489 strictly selected cases retained support, including the eight headline observations. A settled gate test leaves open the effect on intermediate hazards, propagation time and capture.

## Reproduce

Start at the repository root with Python 3.12 or later. The first four commands use the checked-in, lossless records. The fifth additionally retrieves the raw [public archive](https://github.com/nazeeh111/Silicon-Verdict/tree/a7438c99c3a6927eb41dede17ee30ed9ac0399b5) and verifies the Q assignments against the six pinned netlists. The last two commands repeat the live simulation in an unused directory with the project Icarus toolchain and pinned library.

~~~sh
python3 -IB bench/carrytile/targets/check.py
python3 -Bm bench.carrytile.targets.search
python3 -Bm unittest -v bench.carrytile.targets.test_search bench.carrytile.targets.test_observe
python3 -Bm bench.carrytile.targets.archive
python3 -Bm bench.carrytile.targets.archive --fetch --netlists
python3 -Bu -m bench.carrytile.targets.drive --fetch --out build/retention
python3 -Bu -m bench.carrytile.targets.observe build/retention --netlists
~~~

The [frozen record](freeze.md) includes the Yosys command and negative controls. For the retained-bit simulations the compact replay stores one copy of each identical stream. It compares all 18 files separately against the public manifest. The raw branch preserves all six copies. The Mac and Linux builds of the primary layout returned identical normal bytes, injections, and pin reports.

## Do the new operands change timing?

In the [isolated transistor test](../../../characterization/transient/preload_exchange/), the modular input moved every nominated typical arrival by less than 1 ps. The same traces show another destination moving by almost 9 ps. See the full six-pin comparison before extrapolating from the nominations.

## Related testing work

[Chen, Wei, Lu and Gao](https://doi.org/10.1109/TVLSI.2007.893650) use register writes and observation through stores to test control faults in a soft processor. [Becker, Drechsler, Krieger and Reddy](https://doi.org/10.1109/EDTC.1996.494346) study test sets for robust path-delay faults in adders. Here the effect is specified at a result register after capture. We ask how many fixed target bits can reveal a retained value when preserving the two arithmetic outputs, propagation vector and stated byte distances. A full path-delay fault model would require additional excitation, propagation and timing assumptions.
