# Four ways to compute the same byte

**The best circuit changed when the eight lanes exchanged roles.** The [prediction](plan.md) named Binary for both. Signed had the smallest worst-copy setup period in the primary layout. Binary had it in the exchanged layout. These are registered-path estimates on two routed one-tile implementations. The designs have no FPGA or die measurements.

The [programs and test protocol](datasheet.md) compute `Q ← 21A + 25Q` modulo 256. Each method has two independent copies on the same clock. A stopped read returns 16 bytes, including inverted and direct input echoes, two opposite-direction Johnson monitors and a command/status byte. The status and Johnson sequences check distinct aspects of a short transaction. They cannot prove the delivered waveform. Do not substitute an unobserved commanded pulse for the waveform.

## Cost of choosing a winner

Numbers are picoseconds. For each copy, take the largest period required over its eight registered data endpoints with the sampling command held. Take the slower copy of each method. Lower wins. Loss is the chosen period minus the best available one in the same layout and corner. Timing includes the 250 ps clock uncertainty. The earlier [four-way test](../../benchmark/portability/records/periods.csv) on this *same function* selected Binary by FPGA route estimates and Skew by isolated routed ASIC periods. The circuits, physical constraints and tools in those earlier tests differ from these feedback timing estimates. Compare decisions across experiments, never their absolute intervals as a speedup.

| Assignment | Library | Direct | Signed | Binary | Skew | Binary loss | Skew loss |
|---|---|---:|---:|---:|---:|---:|---:|
| Primary | Fast | 1,964.487 | **1,833.588** | 2,104.333 | 2,068.479 | 270.745 | 234.891 |
| Exchanged | Fast | 1,984.539 | 1,924.050 | **1,792.053** | 2,125.139 | 0 | 333.086 |
| Primary | Typical | 2,846.832 | **2,663.219** | 3,055.074 | 3,025.390 | 391.855 | 362.171 |
| Exchanged | Typical | 2,892.827 | 2,770.927 | **2,585.118** | 3,111.437 | 0 | 526.319 |
| Primary | Slow | 4,374.785 | **4,026.941** | 4,692.776 | 4,635.775 | 665.835 | 608.834 |
| Exchanged | Slow | 4,430.881 | 4,232.860 | **3,927.310** | 4,757.110 | 0 | 829.800 |

Three of six method pairs exchange order at every corner. They are Binary against each alternative. The changes against Direct and Signed survive independent opposing 25 ps perturbations per method at each corner. The change against Skew passes that screen only at the slow corner. This margin is a sensitivity analysis. It has no probability interpretation. The three corners share a physical implementation, and the copies share a clock and much of the environment.

The two local forecasts also differ. Signed beats Direct in both local comparisons on the primary placement but in just one after exchange. Skew beats Binary twice in the primary, and Binary beats Skew twice in the exchange. At typical the fastest worst-copy score clears the largest active reference requirement by 1,021.432 ps and 930.418 ps respectively. These checks concern the arithmetic byte in the registered timing model. The two physical layouts differ in mapping and interconnect as well as ordering.

## Which path changed

At typical, the primary Binary maximum is a bit 4 to bit 7 path in lane 13 with 15 combinational cell arcs. The exchange maximum is bit 1 to bit 7 in lane 11 with 12 arcs. Its requirement falls by 469.956 ps. Of the additive terms in [the timing report](records/accounting.json), the summed combinational cell increments fall by 470.985 ps and the summed net increments rise by 1.402 ps. The remaining clock, setup and sequential terms sum to −0.373 ps of change. A gate delay depends on slew and load. This accounting neither isolates a wiring effect nor proves a causal benefit from any single cell. The other three methods also change their limiting cell sequences.

## Why the selected path cannot be scored as a win

The frozen launch `A=205, Q=2 → 3 → 28` asked whether Skew is earlier on bit 1. Seven primary copies support the strict path rule. Lane 13 does not. At typical, the first local comparison favors Skew by 116.069 ps. The second pair has no qualified comparison. On exchange all eight paths qualify. The two local comparisons now favor Binary by 439.613 and 160.785 ps. The faster data paths finish 288.072 and 112.337 ps **before** the limiting 1,654.700 ps control requirement, so these comparisons fail the observation screen. At fast and slow the same copy is missing in the primary, and both exchanged controls still veto the comparison. Neither placement confirms the forecast. Static analysis also leaves the first successful complete byte unresolved.

All 32 hash-selected reference inputs remain in the record. None has both a single launch transition and a changing bit 1. The full input frame has 65,536 pairs and 2,048 single-launch transitions. Bit 1 has qualifying chains across all eight copies on 128 inputs in the primary and 256 in the exchange. Neither count is a count of feasible measurements. See [primary](records/four/chains.json) and [exchanged](records/exchange4/chains.json) for all bit masks as digests and populations.

## Evidence and reproduction

- [Frozen plan](https://github.com/nazeeh111/Silicon-Verdict/commit/8a6fff8776096b2bb221ad307db9731f94cc69a2), [source lock](inputs.json) and [timing inputs](https://github.com/nazeeh111/Silicon-Verdict/commit/64a111617bb4743bb92754367b778aecf800d7ac).
- [Outcome](records/outcome.json), [raw primary reports](records/four/four.json), [raw exchanged reports](records/exchange4/exchange4.json) and [path accounting](records/accounting.json). Raw OpenSTA text and JSON are losslessly packed in `responses`. Use `asic.accumulator.study.unpack`.
- The gate tests covered 100,864 byte reads per assignment, all mask settings and three bad controls. The selected-input and pin tests added 3,552 reads per assignment, 644 and 704 pin comparisons, a corrupted capture and an extra edge. Arbitrary-state checks covered all 124 state bits on the mapped and delivered netlists. The source test covered all 65,536 operands plus monitor and mask cases.
- A second calculation using clock arrivals, signed common-path adjustment, endpoint margin and data arrival reconstructed 2,817 timing checks. The largest absolute slack difference was 3.536 fs. The code uses 5 fs for consistency of printed terms and retains the original slack for ranking.
- [Primary rebuild](records/launch/four-comparison.json) and [exchanged rebuild](records/launch/exchange4-comparison.json) each compared 96 files across independent jobs. The original standalone layouts retain four density markers each. Read the [fill study](../../manufacturing/panels/single.md) before using either. Both remain on hold.

From the repository root, use Python 3.12 or later. The first three commands use retained records only. The remaining commands require an ordinary clone with history and fetch the public archives. Omit `--fetch` and pass `--raw` to the score command instead for an offline checkout with the evidence branches.

```sh
python3 -m unittest asic.fourway.test_fourway asic.fourway.test_score
python3 -m asic.fourway.score
python3 -m asic.fourway.accounting
python3 -m asic.fourway.score --fetch
python3 -m asic.fourway.delivery four --compare --fetch
python3 -m asic.fourway.delivery exchange4 --compare --fetch
```

The public jobs `feedback-compact` and `feedback-permuted` rerun the delivered-netlist logic and timing checks. Source simulation, formal analysis, timing, rule checks, schematic comparisons and rebuild identity each check a different condition. No file here authorizes a tapeout.

The [full common-input study](observability.md) follows all 818 shared word and bit pairs across the same two layouts.
