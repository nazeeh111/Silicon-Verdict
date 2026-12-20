# Can a stopped read tell which arithmetic circuit ran?

[Initial question](https://github.com/nazeeh111/Silicon-Verdict/blob/29dfffdaf690dd93c7eb0ee9084a3a47b8390b86/bench/fourway/identity/plan.md) · [Schedule](schedule.json) · [Logic proof](logic.json) · [Clean carrier simulation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50630287198) · [Cost of a label error](decisions.md)

**An all-enabled test cannot tell the two designs apart.** The two placements use the same byte function and differ in the distribution of enable bits and arithmetic methods. Partial masks reveal the effective enable line for each register. A substitution of an equivalent arithmetic implementation on the same line can remain invisible for every command. A ranking by circuit name therefore needs a separately verified mapping between the physical layout and its labels.

## An eight-challenge check

The device [protocol](../../../asic/fourway/datasheet.md) implements $Q\leftarrow(21A+25Q)\bmod 256$ at byte positions 6 through 13. Set $A=205$ and preload 2. After zero, one, two or three updates the byte holds 2, 3, 28 or 141, respectively. After two pulses, read 28 as enabled and 2 as held. Each packet includes the usual reset, complete one-, two- and three-edge slow checks, rearming, monitor checks and repeated reads. Only the final two-edge state supplies a diagnostic symbol. The packet's layout byte is a host assertion.

Each column below is a challenge. Hexadecimal mask digits set the low four bits of the capture command. The lowest bit selects Direct, then Signed, Binary and Skew.

| Response | 3 | 3 | C | 5 | A | 6 | 9 | C |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Direct | 28 | 28 | 2 | 28 | 2 | 2 | 28 | 2 |
| Signed | 28 | 28 | 2 | 2 | 28 | 28 | 2 | 2 |
| Binary | 2 | 2 | 28 | 28 | 2 | 28 | 2 | 28 |
| Skew | 2 | 2 | 28 | 2 | 28 | 2 | 28 | 28 |
| Always held | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| Always updating | 28 | 28 | 28 | 28 | 28 | 28 | 28 | 28 |

Allow one erased result at a known ordinal and one arbitrarily wrong byte in another position, per lane. Two words can share a damaged record exactly when they differ in at most three positions. Erase one difference and split up to two others between the two candidate explanations. Conversely the erasure and the two substitutions can hide at most three differences. Distance four suffices. A response must differ from both constant alternatives at least four times, so **eight is a lower bound**. This schedule attains it. Each method appears four times and each packet enables two methods. All six different balanced masks occur. The last two masks of the inventory must be a complementary pair. Of 30,240 distinct orders, 1,872 have a longest equal-bit run of two, and none has a shorter maximum run. We take the lexicographically first optimum.

| Diagnostic | Packets | Minimum distance | Different words among six | Reads |
|---|---:|---:|---:|---:|
| All enabled | 1 | 0 | 2 | 256 |
| Each method alone | 4 | 1 | 6 | 1,024 |
| Shortest robust | 8 | 4 | 6 | 2,048 |
| Every mask | 16 | 8 | 6 | 4,096 |

The actual simulated pass includes the all-enabled reference and eight challenges. It costs 180 project edges, 2,304 reads and 2,493 driver actions per site, before selection and the carrier controls. The [decoder](signatures.py) passed all 97,974 allowed combinations, including every wrong byte value. A missing packet, bad control, mismatched byte or scan disagreement still **withholds the entire pass**. A diagnosis is for fault isolation only. The guarantee assumes correct packet ordinals. A single wrong mask may change several lanes at once. No probability or independence model is used.

## An identity control

The [logic reader](formal.py) regenerates both locked RTL inputs. After replacing each arithmetic instance by a formal common function and each enable by the same enable, all control and state logic coincides. Icarus checked all 65,536 operand pairs for all four functions. Yosys proved equality to the byte expression and separately established whole-module equivalence after changing just lane 6 from Direct to Signed with its Direct enable unchanged. The first equivalence run mistakenly paired three unrelated local groups named n2, n3 and n4, leaving 24 internal bits unproved. Distinct instance names in the comparison prevented those unintended matches. The top-level y6, q6 and outputs were retained. The corrected run discharged all 983 equivalence cells on the local toolchain. No measured device or speed inference enters the proof.

## Two densely populated digital fixtures

This experiment uses the **earlier 384-tile carrier**. The organizer [changed the grid](https://github.com/TinyTapeout/tinytapeout-ihp-27a/commit/73ee85b216df5b258818d6c47f979b5ff3204c77) on December 20. The results below are a historical validation of the frozen fixture. Do not use its addresses to request or operate the newer carrier.

The [dated map](../../../characterization/shuttle27/space/) suggests 14 one-tile addresses on two branches. These addresses are unassigned to this study. The first synthetic fixture repeats the primary block six times on selector branch 21 and the exchanged block eight times on branch 23. The second reverses both roles. The public ROM and factory-test positions remain separate. The test never assumes retention while a site is disabled.

The [Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50630287198/job/156227311354) checked both upstream generators, then the two assignments in RTL and routed functional models. Across 56 site cases the 129,024 stopped bytes agreed with the expected controls and roles. The 14-site source substitution control produced 32,256 additional bytes identical to the corresponding original. Each of the five runs checked all 1,024 addresses, 320 active positions, wraparound, 256 ROM replies and 256 factory transfers. The test checks disabled inputs, clocks and bidirectional drive, and rejects planted short, extra and misaddressed transactions. The first development harness connected a register to a bidirectional pad model and did not elaborate. Inserting a driven wire repaired the harness.

The [original local readings](observations/) use the same source, scan order and input controls. The two independent local sessions used the pinned template expansion. The public job ran the upstream generator. Each of the five folders includes the successful payload, two pulse faults and a deliberately empty misaddress payload paired with its fatal diagnostic. The combined digest binds the byte streams, role decisions, design input hashes and program. Platform-specific simulator termination lines and the generator selection itself are outside that digest. The offline reader validates those files separately. To check the recordings run `python3 -B -m bench.fourway.identity.evidence`. Add `--fetch` to check the pinned GitHub job and its public digest.

The misaddress injection is detected with internal probes available in simulation. A readout alone cannot distinguish two addresses that implement the same response. This distinction matters on an actual board. No circuit was operated, no reservation is held and there is no qualification of waveforms, packaging, density, power integrity or measurement uncertainty.

## Replay

Run the first five commands from the repository root. The final commands use fresh directories, Yosys, Icarus and the public [carrier dependencies](../../../characterization/shuttle27/README.md). The existing manual [carrier workflow](../../../.github/workflows/carrier27.yml) runs this test under the `identity` option.

~~~sh
python3 -B -m bench.fourway.identity.signatures
python3 -B -m bench.fourway.identity.reader
python3 -B -m bench.fourway.identity.decision
python3 -B -m bench.fourway.identity.verify_choices
python3 -B -m unittest -v bench.fourway.identity.test_identity bench.fourway.identity.test_choices
python3 -Bu -m bench.fourway.identity.formal build/logic-identity
python3 -B -m characterization.shuttle27.inputs --fetch
python3 -m pip install -r build/carrier27/sources/mux/py/requirements.txt
python3 -Bu -m bench.fourway.identity.carrier build/selector --native
python3 -Bu -m bench.fourway.identity.evidence --native build/selector
~~~

Use a dedicated environment for the upstream generator. The functional runs write raw bytes, output logs and digests for independent analysis. In each case `fault-0.bin` contains the 14 observations in [site order](../../../characterization/shuttle27/space/slots.csv). Each contiguous 2,304-byte site contains nine groups of 256 bytes, the all-enabled reference first. Every group has eight pairs of identical 16-byte stopped scans, in order before and after one slow edge, two slow edges, three slow edges and the diagnostic pair. The address fault stops before reading, and each pulse-count control retains the first site's output.
