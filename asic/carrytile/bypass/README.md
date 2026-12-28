# Can a bypass check the same two writes?

[Status control and placement results](cross-results.md) · [First four layouts](results.md) · [Design plan](plan.md) · [Layout protocol](layout.md) · [Locked sources](projects.json) · [Coverage certificate](records/schedules.json) · [Mapped proofs](records/maps/proof.json)

**The existing bypass can match only 174 of 4,536 eligible pairs on the same input and carry direction.** The other 4,362 cases need at least one inverted copy. Version E gives the two physical lanes separate polarity controls. Integer evaluation finds the same-operand witnesses for all 4,536, using positions inherited from eight older layouts. These are stress cases for the new circuit. A fresh timing analysis must determine its own targets.

The [methods paper](../../../paper/visibility/) and the [earlier explorer](https://nazeeh111.github.io/Silicon-Verdict/contrast/) allow the two branches to use different operands. Their coverage and cost numbers answer that earlier question.

The [uniform input audit](population-results.md) compares naturally visible trials with the exact operand population. In one typical-corner layout, weighting carry lengths equally favored Neural by 111.439 ps while uniform operands favored Direct by 73.464 ps among inputs with eligible paths in both lanes. [Inspect the twelve placements](https://nazeeh111.github.io/Silicon-Verdict/retag/).

[Querying both end directions](direction-results.md) recovered all carry classes in all four 82% E layouts. In the original matched block at typical, rescoring the same inputs reversed the average order. Including the newly available inputs reversed it again. The earlier peak comparison is unchanged.

The [internal pin check](pin-results.md) follows 3,072 arithmetic paths. All matched-layout selections passed the strict Boolean screen. A stable-side condition excluded 36 reports on the tagged controls. Replacing those targets changed no winners.

## Can the two projects coexist?

The [paired kit](pair/) gives the two matched controllers distinct names, restores the original RTL and proves the renamed logic equivalent. A simulated selector alternates 2,400 transactions. All 259,200 baseline bytes matched. In a separate eight-transaction fault test, an extra edge changed no reply bytes. The clock monitor detected it. [Download and verify the kit](../../../docs/downloads.md#try-the-two-matched-controllers-without-cloning).

The [transaction proof](sequence_proof/) checks every read address within a fixed sequence. The [lane audit](lane_binding/) shows why correct bypass replies cannot identify the arithmetic graph. The [release audit](release_check/) keeps all four original physical layouts on hold. The [routed pair check](paired_views/) preserves the isolated geometry and all 6,144 directed timing slots under the two new top names. The selector still needs a carrier and integrated signoff.

## Why two bits are enough

Let `P = A XOR Q` and let k be its first zero, or 32 if all bits propagate. A changed sum bit below k is the opposite of the final carry. At k it equals the final carry. This holds for both carry values and follows from the carry recurrence. At a binary target, two correct answers can both differ from the preload only if the answers coincide.

Keep operands, initial carry, polarity bits, enabled methods and token fixed between branches. Set bit 4 if the target in physical lane 0 is below k. Independently set bit 5 for lane 1. Only the bypass selector changes. These bits are independent of which arithmetic program occupies each lane. They are ignored in addition. The held trials keep the same initial carry and inhibit its change. The matched control broadcasts a single bit in each lane, so it need only agree with the adder at the nominated positions.

| Lane 0 target | Lane 1 target | Bits 5 and 4 | Earlier six | Additional two | Total |
|---|---|---|---:|---:|---:|
| At stop | At stop | 00 | 129 | 45 | 174 |
| Below stop | At stop | 01 | 327 | 156 | 483 |
| At stop | Below stop | 10 | 456 | 138 | 594 |
| Below stop | Below stop | 11 | 2,499 | 786 | 3,285 |

A single programmable polarity can match 3,459 cases. The remaining 1,077 require opposite polarities. All four settings occur, so an operand-independent two-lane constant broadcast needs at least four configurations. This is a bound on that interface. It does not rule out a control computed from the operands. We leave the 216 comparisons with an absent target unavailable.

For example, take `A=E8E8E8BC`, `Q=E8E8E8A3`, initial carry one and positions 4 and 2. The low sum ends at `5F`. Both positions start at zero and finish at one. The ordinary bypass finishes at zero. In version E, settings `3F` and `BF` give the desired two writes on addition and bypass. Settings `7F` and `FF` inhibit the launch. Check the low bytes at addresses 0 and 4, preserve every other byte and keep the four traces separate.

## What it costs

All three variants were mapped with the same Yosys build, synthesis recipe and typical [IHP SG13CMOS5L library](../../../characterization/cmos5l.json). Published denotes the original D-series circuit. Tagged changes only the readback tag. Matched also changes the broadcast logic. Changing even the tag can alter optimization elsewhere. Each area was independently summed over cell types from the mapped netlist.

| Lane order | Published µm² | Tagged µm² | Matched µm² | Change vs tagged |
|---|---:|---:|---:|---:|
| Direct, Neural | 19,341.35 | 19,255.89 | 19,373.67 | +0.612% |
| Neural, Direct | 19,308.13 | 19,424.70 | 19,461.41 | +0.189% |
| Neural, Skip 8 | 19,626.33 | 19,602.74 | 19,691.61 | +0.453% |
| Skip 8, Neural | 19,609.92 | 19,629.96 | 19,657.25 | +0.139% |
| Direct, Skip 8 | 19,484.50 | 19,502.31 | 19,513.38 | +0.057% |
| Skip 8, Direct | 19,573.67 | 19,582.63 | 19,629.65 | +0.240% |

The [local forecast](https://github.com/nazeeh111/Silicon-Verdict/commit/a634d0c73821696c139d335c5834aff2f6689edc) fixed a 3% ceiling before mapping. GitHub synchronization followed the local commit. The six results fall inside that limit. They do not determine placement, routing overhead, skew, speed, energy or manufactured area.

Each [mapped netlist](records/maps/) was checked over all valuations of 142 state bits and 19 inputs. Both clocked state and 24 output functions agree with the reference. The checker also traces the delay chain, both enable gates and the 16 reference taps. Sixty-six negative controls across the 18 netlists produced mismatches as required. The checker normalizes the library prefix only after proving that the typical Liberty files match under that rename. This correspondence does not extend to routing layers or other processes.

## Why the fixed test count changes

The 190 pairs from the [byte study](../../../bench/carrytile/complement/margin.md) supply operand choices. The selector for each timing target can be chosen after a layout and corner are specified. To freeze one common schedule across targets, charge each row, complementary pair and selector separately. With two members, two initial carries, two branch commands and active and held launches, each unit costs 16 transactions. Each byte must still differ from every expected word by at least three bits.

| Frozen target set | Units | Commands per layout | Checks |
|---|---:|---:|---:|
| All eligible prior comparisons | 279 | 4,464 | 4,536 |
| Every ordered pair of changing sum positions | 714 | 11,424 | 74,784 |

For the fitted set, the four selectors occur on 27, 78, 75 and 96 different row labels respectively. A single pair works for each such combination. Three rows with no joint target remain mandatory controls. This matches the lower bound of 279. Target identities count in physical lane order.

For the position-independent case, group requirements by selector. Stop/stop needs one unit. With one stop target and one below, each low position must differ from the stop in some representative. For two low targets, their columns across representatives must agree somewhere. If only two representatives are available, the set of two-bit columns contains no complementary pair. It therefore lies on one edge of a square. One coordinate is already constant on the low positions. Consequently two representatives cannot improve on one in this last case.

A complete low byte cannot be constant because both bypass values must change at least three bits. For a stop in the first byte, enumerate the 256 stored values to decide whether a single unit is possible. The resulting lower bounds are one or two for an ordered mixed case, and one or three for two low targets. The [constructor](cover.py) reaches all bounds. Across the three all-below representatives, even column parity rules out complementary columns. The [independent checker](check_cover.py) uses integer sums, both constant words, both members and the complete set of ordered target pairs.

## Reproduce

Run from the repository root. The first group needs Python 3.12 or later.

~~~sh
python3 -IB asic/carrytile/bypass/check_cover.py
python3 -B -m asic.carrytile.bypass.cover
python3 -B -m asic.carrytile.bypass.corpus
python3 -B -m asic.carrytile.bypass.project
python3 -B -m unittest -v asic.carrytile.bypass.test_bypass
~~~

For mapping, install Yosys with ABC and fetch the pinned libraries if absent. Icarus Verilog is needed for the scan exercise. Choose empty build directories for a new pass. A proof on an archived mapping is distinct from reproducing the mapping with a different toolchain.

~~~sh
python3 -B characterization/library.py --fetch
yosys -Q -s asic/carrytile/bypass/contract.ys
python3 -Bu -m asic.carrytile.bypass.verify asic/carrytile/bypass/records/maps
python3 -Bu -m asic.carrytile.bypass.mapping build/new-control
python3 -Bu -m asic.carrytile.bypass.verify build/new-control --save
python3 -Bu -m asic.carrytile.bypass.simulate build/new-scans --maps build/new-control
python3 -Bu -m asic.carrytile.bypass.simulate build/new-scans --maps build/new-control --check
~~~

The SAT script proves the arithmetic identity and deliberately falsifies three incorrect control rules. The simulation bench records both 27-byte banks in both scan directions for each of four commands. It receives operands and control settings without the expected answers. The original and additional timing targets use the same six new lane assignments for simulation. They do not constitute eight new layouts.

To stage one optional layout use `python3 -B -m asic.carrytile.bypass.project --stage carrytile-matched`. The resulting project in `build/bypass/carrytile-matched` includes its own testbench and interface. Each member of the registered quartet passed 576 RTL trials, 16,704 byte checks and 18 guard checks. The [existing manual IHP workflow](../../../.github/workflows/recurrence.yaml) accepts the four names in [projects.json](projects.json).

**HOLD.** Old D-series firmware cannot validate the new status tag. The two E variants also require a polarity challenge and distinct image hashes. No hardware was operated. Neither a functional match nor a successful layout authorizes fabrication.
