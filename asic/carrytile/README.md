# One tile, two adders, six placements

**Direct led Neural by 672.827 ps at the typical corner. After exchanging the lane assignments, Direct trailed by 206.129 ps.** Both comparisons cleared the same block electrical screens. Conventional Skip 8 was faster at all twelve opportunities. These are required setup periods from routed IHP models including the instrument. They do not measure chip speed.

[Interactive one-tile lab](https://nazeeh111.github.io/Silicon-Verdict/one-tile/) · [Offline viewer and data checks](viewer/) · [Study plan](plan.md) · [Source and pin protocol](interface.md) · [Scores](records/comparison.json) · [Stimulus study](packet-plan.md) · [Detect missed captures](../../bench/carrytile/preload/) · [FPGA replay](../../fpga/carrytile/) · [Reproduction](#reproduce-the-evidence) · [Paper](../../paper/)

## The cost of carrying a choice across placements

Each 1×1 design places two independent 32-bit adders next to the same kind of 140-stage input line, a common launch register and 16 reference taps. The first address selects the low result bytes. Its physical location can change. The two members of a comparison exchange program order and repeat hardening from source. We score each program by the slowest arithmetic bit over rising and falling launches. All 142 registers share the clock.

The entries are first minus second, in ps. Negative favors the first method. Each cell shows the original and exchanged assignments in that order. Direct is inferred arithmetic. Neural comes from a [small Trace-RTL experiment](../../benchmark/trace/). Skip 8 is a conventional carry-skip adder.

| Methods | Fast | Typical | Slow |
|---|---:|---:|---:|
| Direct − Neural | −446.051 / +128.096 | −672.827 / +206.129 | −1,066.468 / +375.976 |
| Neural − Skip 8 | +1,019.565 / +658.844 | +1,470.660 / +946.187 | +2,328.420 / +1,418.314 |
| Direct − Skip 8 | +707.658 / +562.210 | +990.368 / +814.765 | +1,512.732 / +1,305.366 |

Choosing the typical-corner winner of the first row for the exchanged layout costs 206.129 ps. The reverse transfer costs 672.827 ps. Both gaps exceed the [declared 50 ps sensitivity threshold](plan.md). The first row changes sign in the opposite direction to the [eight-lane repeat](../carryjoint/). The blocks have different contexts, widths of the register banks and physical realizations. These contrasts do not identify a causal effect of the address itself.

An [exploratory fit](position-model.md) allows an arbitrary offset per layout and one common offset per lane. Even the best fit needs a maximum per-score residual of 116.859 ps at the fast corner, 175.429 ps at typical and 294.069 ps at slow. Independent enumeration of the feasible vertices checks the [closed form](minimax.py). The three cell corners share the same layouts and do not form independent samples of manufacturing variation.

## Could the two programs see identical inputs?

The [common-input audit](common-results.md) found a simultaneous witness for all four maxima in five of nine comparisons. At the typical corner, Direct and Neural require opposite initial values at the most significant bit. With a common falling carry and complementary operands, the closest matched comparison still reverses, from a 571.063 ps advantage for Direct to a 247.511 ps deficit. The [direct port simulation](direct-observations.md) checked 228,096 path cases on the six routed netlists. This conclusion concerns only the paths included in the timing reports.

## Did shorter tests still exercise every selected path?

The [test plan](packet-plan.md) and all [1,010 bus transactions](records/packets/selection.json) were public before computing their internal pin responses. The analysis counts a full reload, a separate arithmetic and bypass trial for every operand pair and a read of all 19 meaningful addresses. A second implementation derives the bus contents from the actual byte writes and predicts all transitions using integer addition.

| Input schedule | Clocks | Operand pairs | Direction hits | Strict hits | Cofactor hits |
|---|---:|---:|---:|---:|---:|
| Broadcast both words | 10,730 | 145 | 11,971 | 11,671 | 11,971 |
| Private words | 9,840 | 120 | 9,083 | 8,900 | 9,083 |
| Ordered, share compatible bytes | 8,986 | 120 | 11,231 | 10,997 | 11,231 |
| Minimum-cost assignment | 8,930 | 120 | 10,245 | 10,029 | 10,245 |

The best baseline chosen separately for each layout and launch polarity uses 8,966 clocks. The assignment saved 36 (0.40%), with five strict wins and seven ties. [The lower bound](optimality.md) applies under this fixed protocol. Clock counts exclude host communication and equipment settling time.

A hit is one scheduled operand pair at a given endpoint, library corner and launch direction. Repeated hits of the same endpoint contribute to these totals. For **coverage**, count each of the 6 × 3 × 2 × 64 endpoint cases only once per policy. All four schedules cover 2,304 cases if a changing side input is allowed only when both Boolean cofactors still convey the requested transition. All four cover 2,256 under the stricter requirement that every side input remain stable. For the other 48 cases the symbolic check found no stable arithmetic witness over the entire broadcast input space. The [findings](records/pins/findings.json) retain all 48, including their direction, strict and cofactor masks. Neither rule establishes analog path delay.

Across 96,960 operand and endpoint combinations, the direction prediction matched the cofactor test at every bit. Of the 42,530 predicted hits, 933 failed the strict test. Both logic aliases and the routed cell networks returned all 19,190 expected bytes per model. The 540 consecutive reference intervals were positive under separate and shared SDF rounding bounds. The smallest lower endpoints were 303 and 465 ps respectively. These are bounds on arithmetic rounding in the timing files. The pulse source, packaging and environmental variation still need characterization.

## Reproduce the evidence

Run these from the repository root. The first command works with an isolated Python interpreter and the files under this directory. The next commands regenerate the schedule and check the stored reports, including negative controls.

~~~sh
python3 -IB asic/carrytile/read_pins.py
python3 -IB asic/carrytile/check_common.py
python3 -B -m asic.carrytile.direct
python3 -B -m asic.carrytile.packets
python3 -B -m asic.carrytile.pin_archive
python3 -B -m asic.carrytile.judge
python3 -B -m unittest discover -s asic/carrytile -t . -v
~~~

For an independent download add `--fetch` to `pin_archive`. With the [pinned tools](../../.github/workflows/reproduce.yml), the `feedback-tile-pins` workflow runs a complete pair for each of `carrytile`, `carryrace` and `carrybase`. The jobs for [Direct and Neural](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50667235499), [Neural and Skip 8](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50667250733) and [Direct and Skip 8](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50667263279) contain the original Linux reproductions. Their logs can expire. The [manifests and compressed reports](records/pins/) retain the input and output hashes and archive commit IDs. The two Direct and Neural simulations were repeated locally. All eight report files matched the Linux bytes.

## What changes under metal fill?

[Pairing the two diagnostic fills](../../manufacturing/loading/tile-results.md) gives opposite signed changes on 303 of 2,801 result wires. Only 17 change by at least 0.01 fF in both directions. These numbers describe an extracted capacitance model. Run `python3 -IB asic/carrytile/read_loads.py` to recover the signs and magnitude sweep from raw columns.

## Does placement change that conclusion?

A [78% placement request](density78/) reproduced the original Direct and Skip 8 layouts. Both requests hit an 80% starting floor. A [new 82% pair](density82/) moved 139 and 142 state origins respectively. Skip 8 retained the shorter modeled period in all six comparisons. Separate detached copies met the working Metal2 target with 420 nm edge clearance. Their aggregate capacitor sums fell while 192 of 948 data nets gained modeled capacitance. The original timing applies only to the unmodified streams.

## Manufacturing status

[All six layouts were rechecked on the dated 27a PDK fork](../../manufacturing/panels/tile_edge/). The alternate exchanged baseline reached 35.047802% Metal2 coverage at 400 nm from the tile edge. All 19 identical-geometry extraction comparisons retained their exported SPICE text. These detached layout checks do not establish integrated timing or clearance to carrier routes.

**HOLD.** Preserve the [preregistered design inputs](registered.json) and the original layout hashes in [records](records/). The [standalone device and metal tests](device-plan.md) are separate from the shuttle precheck. Generated diagnostic copies must stay out of the proposed delivery. Check the [updated carrier experiment](../../characterization/shuttle27/expanded/) before relying on the older placement snapshot in the plan. No project has been booked, submitted, fabricated or powered as part of these tests.
