# Do the cut choices transfer?

**The registered improvement failed.** On 16 sample filters, the quantized policy beat the zero-weight mapper seven times and lost nine. Its mean regret was **0.2965 percentage points higher**. The second forecast, at least one reversal of the ideal-wire ordering, held on four filters. None of those four order changes exceeds a 25 ps error per alternative on both sides of the comparison. These are model outputs. No board or die was measured.

## Reading the trial

The [released CPU model](https://github.com/nazeeh111/Trace-RTL-1B/tree/4b6f5437986e57ada72abc386c2e08776866a7ef/cover) has 132 parameters. It scores cuts in a library-specific mapper. We reuse the resulting Boolean equations and resynthesize all methods for the same target. There is no claim about the release's guarded replacement workflow. The [carry study](../trace/) uses another model. The experiment follows a [predeclared sample and stress screen](plan.md), the [issued sources](issuance.md), an explicit [compiler sensitivity test](rounding/) and a [frozen score definition](method.md).

For each byte computation use the slower of two extracted register periods with mirrored pin assignments at the typical corner. Regret is the excess period divided by that task's best period among all seven labels. Give each task one vote. All percentages below are relative to those per-task minima.

| Implementation or selector | Sample best / 16 | Mean regret | Worst | Stress best / 8 | Mean regret |
|---|---:|---:|---:|---:|---:|
| Behavioral expression | 0 | 23.356% | 45.809% | 0 | 38.013% |
| Signed digits | 8 | 2.565% | 10.982% | 4 | 1.588% |
| Shared basis search | 1 | 17.643% | 40.236% | 1 | 14.395% |
| High-bit parity proposal | 7 | 2.567% | 14.139% | 3 | 1.168% |
| Mapper at zero weights | 0 | 21.836% | 43.087% | 0 | 37.454% |
| Floating-point policy | 0 | 22.023% | 43.787% | 0 | 36.985% |
| Quantized policy | 0 | 22.133% | 42.266% | 0 | 36.987% |
| Choose by FPGA estimate | 12 | 1.690% | 12.311% | 3 | 1.404% |
| Choose by ideal ASIC period | 13 | 0.129% | 1.453% | 7 | 0.023% |

The two selectors use the same seven pre-layout results with the declared tie order. In hindsight signed digits is the strongest fixed sample baseline. Its 0.0018 percentage point lead over high-bit parity is too small to treat as a robust advantage. The separate stress draw deliberately seeks area versus depth conflict. There the INT8 proposal won three and lost five against zero, yet lowered mean regret by 0.4672 percentage points. The two familiar add and subtract controls favored both learned covers. Neither the directed sample nor the controls enter the primary result.

### Where the order changes

Signed differences are INT8 minus zero, in ps. Negative means INT8 is faster in that model. All four sample flips occur on small margins. The other twelve tasks contain eleven strict agreements and one ideal-wire tie.

| Filter coefficients | Ideal | Extracted |
|---|---:|---:|
| 93, 101 | +0.008 | −9.259 |
| 75, 113 | −11.749 | +16.731 |
| 85, 101 | +1.571 | −38.622 |
| 101, 125 | −3.102 | +5.509 |

The unit-transition simulation favored INT8 on 14 sample tasks with two ties. Seven of those strict signs reversed at the extracted target. The FPGA estimate had nine strict reversals against the same target. The two orientations differed in four strict orders. The extracted timing corners agree in sign on these 16 tasks. Across all 336 within-task label pairs, ideal-to-extracted order gave 24 strict flips, 295 strict agreements and 17 comparisons with at least one tie. These overlapping comparisons do not constitute independent draws.

Allowing independent changes up to 25 ps in each final period leaves three strict wins, five strict losses and eight ambiguous sample comparisons for INT8. The mean difference can range from **−2.1440 to +2.7394 percentage points**. Leaving out one whole task gives −0.0318 to +0.6728 points. Both ranges cross zero. With the ideal predictions fixed, independently varying the final periods permits any number of strict reversals from zero through seven. This is an additional diagnostic after the outcomes. There is no reliable population improvement here.

### Evidence and failure boundaries

* The original screening round produced 294 covers on 98 graphs. All 98 graphs and 293 of the 294 source strings reproduced under the initial Linux compilation. A one-step rounding difference in a zero-weight tie changed one cover. [The second compilation](rounding/) recovered both variants and their full source hashes. The two versions give identical mapped netlist bytes, identical routed Verilog in both orientations, equal reported periods and equal qualification. This extra diagnostic contributes no primary votes.
* The 182 issued labels give 161 distinct RTL strings and 160 distinct mapped netlist byte strings counted within tasks. Keep every label. The matched program census comprises 11,927,552 RTL comparisons, 182 source proofs, exhaustive FPGA primitive checks, 546 FPGA routes, and 364 chip-block routes. The placed and pre-layout clocked proofs include an inverted-bit control. The registered nets have 24 flip-flops.
* Of 182 mapped programs, 78 had electrical flags before placement, totaling 210 violations. All 182 passed the stated route, timing and signal checks in both placements. The minimum modeled hold slack across all corners and orientations was 140.613 ps. We cross-checked 64,303 routed signal nets and 190,846 terminals across both panels. OpenROAD reported no route markers or antennas in these standalone fixtures. Every route logged DRT-0349 for unsupported enclosure rules without CUTCLASS and RCX-0514 for the deprecated ext_model_file option. The router skipped the affected rules. The extraction reports permit checking connectivity and timing under the pinned toolchain. This is insufficient for physical signoff. No chip-level rule deck, physical LVS, production qualification, energy characterization or independently measured speed is asserted for these placements.
* The CPU mapper study uses a different cell library at inference and transfer. It gives no guarantee about designs outside the finite frame, larger circuits, other compilers or other processes. It supports keeping several competitive conventional implementations through ideal timing analysis.

## Reconstruct the result

[Registration](https://github.com/nazeeh111/Silicon-Verdict/commit/9178311d2f2054710aae9ed9b7802131a7d85973) · [Input ledger](issue.json.gz) · [Frozen ranks](https://github.com/nazeeh111/Silicon-Verdict/blob/b16c73fbbdb013dac4973454ecaf37be1c1a13ee/benchmark/cutmap/predictions.json) · [All outcomes](verdict.json)

| Stage | Clean build | Raw records |
|---|---|---|
| Preparation | [50524924702](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50524924702) | [786ccaed](https://github.com/nazeeh111/Silicon-Verdict/tree/786ccaedb5e27b8f7a3486b4435b9044d6373d6e) |
| Left | [50527350329](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50527350329) | [fef703fc](https://github.com/nazeeh111/Silicon-Verdict/tree/fef703fcdbfbcbc6f2e8dc180c3bb09825262f94) |
| Right | [50527360992](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50527360992) | [577a704d](https://github.com/nazeeh111/Silicon-Verdict/tree/577a704d5312040ff0a16d30d1dc3d4e4b379f74) |

Use Python 3.12 or newer, starting in the project root. The first group is offline.

~~~sh
python3 -B -m unittest -v benchmark.cutmap.test_cutmap benchmark.cutmap.test_verdict
python3 -B -m benchmark.cutmap.issue
python3 -B -m benchmark.cutmap.contract
python3 -B -m benchmark.cutmap.verdict
python3 -B benchmark/cutmap/independent.py
~~~

A full clone also supports the chronology test below. The second reader imports only standard-library modules. It parses the clocked proofs and individual report endpoints, enumerates all 128 perturbation corners per task and independently computes ranks and regrets. The normal raw replay also reconstructs the FPGA primitives, segment sums, SPEF terminals, resistor connectivity and signal annotation. The raw archives are data. No code from those archives is executed.

~~~sh
python3 -B benchmark/cutmap/independent.py --history --fetch
python3 -B -m benchmark.cutmap.verdict --raw
~~~

Replace --fetch with --raw when the three archive commits are already present. For full acquisition follow [the tool instructions](issuance.md). Run `bash benchmark/cutmap/run.sh prepare` and the left and right variants in three clean working directories. The scripts require the existing forecast before placement. They do not authorize submission.
