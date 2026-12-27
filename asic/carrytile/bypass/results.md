# The order reversal did not transfer

[Forecast before layout](layout.md) · [Four registered designs](projects.json) · [Timing table](records/timing/comparison.json) · [All 7,680 paths](records/timing/endpoints.csv.z) · [Process check](process.md) · [Next test](crossed.md)

**Neural had the smaller modeled arithmetic period in all four E layouts.**
The registered forecast called for Direct to lead by more than 50 ps in
the original order and Neural to lead by more than 50 ps in the exchange.
The two original-order predictions missed. Both exchanged-order predictions
passed. These are setup calculations on issued, unfilled macro models.
There are no physical measurements.

## What a wrong selection cost

The table gives Direct minus Neural in ps. Positive values favor Neural.
Each score is the maximum required period across 32 data inputs to the
capture registers, with both directions of the carry launch. The two
maxima can require different operands. The common launch circuit, clock
and measurement logic contribute to each period.

| Assignment and bypass | Fast | Typical | Slow | Typical forecast cost |
|---|---:|---:|---:|---:|
| [Original, tagged](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52116987040) | +118.291 | +148.340 | +257.771 | 148.340 |
| [Original, matched](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52116993034) | +80.853 | +99.668 | +151.161 | 99.668 |
| [Exchanged, tagged](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52116998538) | +351.243 | +456.694 | +624.844 | 0 |
| [Exchanged, matched](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52117003363) | +148.617 | +216.317 | +354.824 | 0 |

The mean excess period of the forecast choice was 62.002 ps over the
four typical comparisons. The three library corners share each layout.
They give no die-to-die uncertainty interval. Printed precision in this
table identifies the calculations and is not a claim of picosecond
accuracy. The [earlier D experiment](../README.md) had gaps of −672.827
and +206.129 ps. Both the control logic and requested density changed.
The [crossed experiment](crossed.md) tests how those changes interact.

The primary reader verifies the SDC, prefix, fork, isolation gate,
launch polarity, tap correspondence, end register and timing reports.
The [second reader](review.py) separately parses the OpenSTA JSON for each
physical data bit, then reconstructs slack from arrival and required time.
Subtracting the printed decimal numbers directly disagreed by up to 4.1 fs.
Rounding each to binary32 and rounding their difference to binary32 agreed
exactly with the reported binary32 slack for every data path. We retain
all three printed values in seconds. The registered score uses 125,000,000
fs minus the reported slack rounded to the nearest fs. The 50,000 fs
threshold was unchanged.

For each of four layouts at three corners we checked 128 arithmetic
paths and 512 bypass paths (four selector settings). All 6,144 reported
bypass end directions agreed with their setting and physical lane.
Arithmetic timing used the zero inversion setting. Each run also checks
the unrestricted setup and hold reports, extraction coverage and 16 taps.
This does not establish that the selected paths can all be excited
together or that any device will capture at that clock rate.

[Original order archive](https://github.com/nazeeh111/Silicon-Verdict/tree/9328216c6ce0f26191be4718a60b48df5e63a791/audit/carryline-reports) · [Exchange archive](https://github.com/nazeeh111/Silicon-Verdict/tree/aab9653e4e25e1507b2595b47b1a892ef23e55bd/audit/carryline-reports)

## What the macro checks cover

All four builds used the 1×1 SG13CMOS5L flow. Each passed its ten
prechecks and the 576-trial checker with 16,704 byte comparisons and
18 guard checks. The [Boolean proof](verify.py) checked 142 next-state
and 24 output functions over 161 independent bits. The smallest reported
hold slack was 124.820 ps. The original macro LVS used black-box standard
cells. The separate device comparison below opens those cells.

OpenROAD started all four at 82%. [Placement records](records/placement.json)
preserve the floor and subsequent congestion adjustments. Each job emitted
the ABC combinational-network diagnostic, one PDN-1051 and seven DRT-0349
warnings. These were retained. The independent gate proof and the reported
electrical screens have separate scope.

## Detached fill and device checks

The isolated 27a decks reported one marker each for M2.j, M3.j, M4.j
and TM1.c on every issued macro. The fixed fill procedure cleared those
markers on all four **diagnostic copies**. Each reference schematic matched
both streams, while the wrong flip-flop and altered device-width controls
failed each comparison. The numbers below give excess M2 area above the
35% target in square micrometres and sums of extracted capacitor values
in fF. The last column deliberately changes how fill is interpreted.

| Layout and archive | M2 excess | Bare | Filler | Drawing control |
|---|---:|---:|---:|---:|
| [Original, tagged](https://github.com/nazeeh111/Silicon-Verdict/tree/608e9f1a18f7e36c7e3245095945f2f7ff7711a0) | 80.21346 | 18388.24840 | 18301.06499 | 22500.97945 |
| [Original, matched](https://github.com/nazeeh111/Silicon-Verdict/tree/028fe3e30a9c82d57b44bb6c2bc2b68fb6ea34fc) | 100.22906 | 17836.93433 | 17762.82345 | 21963.04954 |
| [Exchanged, tagged](https://github.com/nazeeh111/Silicon-Verdict/tree/1f9ee763df09303075fe54df5e2a7b02e9ff12c6) | 427.49921 | 17703.76311 | 17633.12183 | 21847.44681 |
| [Exchanged, matched](https://github.com/nazeeh111/Silicon-Verdict/tree/a027f80573528c3a7cb0d102b3a54cb073f659ad) | 309.87101 | 17627.35680 | 17550.80817 | 21859.48570 |

A sum of extracted capacitor entries is sensitive to the extraction
model and floating conductors. It cannot establish a switching energy
or a speed change. The deposited timing comparison uses the original
SPEF throughout. **HOLD** until power, boundary conditions, final fill,
integrated rule checks and timing are resolved and submission is approved.

## Reproduce

These checks use the retained tables and require no workflow credentials.

~~~sh
python3 -B -m asic.carrytile.bypass.review
python3 -B -m asic.carrytile.bypass.process_check
python3 -B -m unittest -v asic.carrytile.bypass.test_review asic.carrytile.bypass.test_process
~~~

To start again from public raw reports, use a clean checkout and the
project's [pinned toolchain](../../../.github/workflows/reproduce.yml).
The fetch options below use disposable Git storage. The process check
also reconstructs the detached streams, repeats the netlist proofs and
compares the raw extracted networks. Append `--solve` to repeat the
geometry search with the C++ toolchain. Running the actual decks again
requires the pinned 27a environment.

~~~sh
python3 -Bu -m asic.carrytile.bypass.review --fetch
python3 -Bu -m asic.carrytile.bypass.process_check --fetch
~~~

For fresh timing engine runs use the manual stages `feedback-lane` and
`feedback-lane-exchange`. For independent deck runs use `process-tile-carrier`
with each of the four [panel names](pins.json). Each run keeps its
own manifest. The first results above stay fixed.
