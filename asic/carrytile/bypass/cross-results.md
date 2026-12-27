# A status digit changed which adder won

[Registered comparison](https://github.com/nazeeh111/Silicon-Verdict/tree/c54800e4c9ba64ed34e01e910ea3ae1b01d4fe22/asic/carrytile/bypass) · [Frozen numerical predictions](crossed.json) · [Decisions and costs](records/crossed/choices.csv) · [All three corners](records/crossed/results.json) · [Independent checks](test_cross_score.py)

**With the 82% placement request, Direct won in both D layouts. Neural won
in both tagged E layouts.** The sign changed at all three library corners
in both lane orders, with both sides of every reversal exceeding 50 ps.
The two 32-bit arithmetic expressions were unchanged. In the synthesizable
RTL only one status literal changed from hexadecimal D to E. The broadcast
bypass was unchanged. This comparison concerns setup estimates of four
complete routed blocks. No device has been measured.

The [source test](test_cross_score.py) checks the entire RTL after reversing
the single substitution. The configuration is byte-identical for that
comparison. The checker, title and instructions also changed, as required
to test and identify E. The flow was allowed to resynthesize, place and
route every block. Internal cells, wires, clock paths and routing density
can all move. The experiment cannot identify the cause as extra delay on
an individual status bit.

## Three controls, two requests and two orders

Each entry gives the maximum Direct arithmetic period minus the maximum
Neural period at the typical corner in ps. Negative favors Direct.
The left and right entries in each column correspond to different physical
lane orders, indicated in the header. Asterisks identify the six new
configurations. The other six supplied the earlier observations.

| Control | 76%, original | 76%, exchanged | 82%, original | 82%, exchanged |
|---|---:|---:|---:|---:|
| D, broadcast | −672.827 | +206.129 | −579.938* | −167.020* |
| E, tagged broadcast | −63.409* | +430.382* | +148.340 | +456.694 |
| E, lane inversion | +11.688* | +202.561* | +99.668 | +216.317 |

The +11.688 ps gap is inside the predeclared 50 ps sensitivity band.
Its fast and slow counterparts were +17.529 and −5.976 ps. All three
count toward decision cost, while none supports a strict reversal.

All 12 placements share the process record and clock constraint digest.
There are 12 netlist digests, 12 SPEF digests and 12 GDS digests. The
76% requests were clamped to 80% except for the original-order tagged
control, clamped to 81%. All 82% requests began at 82%. The
[previous placement logs](records/crossed/previous/placement.json),
[first four E layouts](records/placement.json) and
[additional six](records/crossed/placement.json) retain the subsequent
routing adjustments. These are settings of the placer. They do not
measure final metal coverage.

Raising the request in the exchanged D layout moved the gap by −373.149 ps.
The same intervention in the exchanged tagged layout moved it by +26.312 ps.
Their difference is +399.461 ps. For the original lane order the analogous
difference is +118.860 ps. A common density correction misses these
interactions. One run per cell does not support a population estimate of
sensitivity to seeds, fabrication variation or measurement noise.

## Which choice was less costly?

The [procedure](crossed.md) was public before any of the six new builds.
The numeric rules use just three prior gaps per corner and order. Each rule
must choose a winner. The loss is the excess modeled period of that choice
over the smaller of the two periods, including close calls. All figures
below refer to the same six held-out typical-corner comparisons.

| Rule | Mean absolute gap error (ps) | Wrong choices | Mean loss (ps) | Worst loss (ps) |
|---|---:|---:|---:|---:|
| Original D76 | 331.299 | 2 | 29.785 | 167.020 |
| Transfer by control | 134.306 | 2 | 38.405 | 167.020 |
| Shared placement shift | 525.943 | 4 | 160.201 | 579.938 |
| Midpoint | 258.010 | 2 | 29.785 | 167.020 |
| Always Direct | — | 3 | 107.439 | 430.382 |
| Always Neural | — | 3 | 135.061 | 579.938 |

**The primary decision comparison was a structural tie.** One can see
this from the frozen predictions alone. The midpoint and original rules
made identical choices on all six configurations, also at the two
sensitivity corners. No outcome could have shown a cost advantage of one
over the other. The midpoint reduced the numerical error of the original
prediction on this panel, and the control-only rule had the lowest
numerical error. That rule nevertheless incurred 51.721 ps more total
loss than the original across the six. One true typical gap fell outside
the segment between the two explanatory predictions. The segment is not
a statistical confidence interval.

The paired changes were chosen after observing the initial discrepancy.
They test transfer to new configurations of these two adders. They cannot
establish generalization to a new arithmetic family or measured hardware.
An additional study should count differences between the proposed
actions before selecting a primary decision test and retain a separately
drawn reference panel. The original comparison and its tie remain fixed.

## Reproduction and provenance

Use a clean checkout, Python 3.12 or later, and the commands below. The
first two commands work offline. The last checks the raw three-corner
reports, including required and arrival times on every data path, against
the retained records. It fetches the pinned libraries and the three
archives into project and temporary storage respectively.

~~~sh
python3 -Bu -m asic.carrytile.bypass.cross_score
python3 -Bu -m unittest -v asic.carrytile.bypass.test_counterpart asic.carrytile.bypass.test_cross_route asic.carrytile.bypass.test_cross_score
python3 -Bu -m asic.carrytile.bypass.cross_score --fetch
~~~

The [build registry](records/crossed/pins.json) identifies all six source
kits and evidence trees. The timing archives cover
[D82](https://github.com/nazeeh111/Silicon-Verdict/tree/f6d9be9c59065b2ab38c581c3bad3c5b681c158e),
[tagged76](https://github.com/nazeeh111/Silicon-Verdict/tree/30398dd762f9532586a5c06dbc983e121f8fb2a1)
and [matched76](https://github.com/nazeeh111/Silicon-Verdict/tree/3e2ca604e3c52183c7b6735f458a7594cf285138).
An [earlier timing runner](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52133272660)
stopped when the library host returned HTTP 503 before analysis. The
[replacement](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52134781174)
used identical projects, libraries, tools and workflow. The [intervening
revision](https://github.com/nazeeh111/Silicon-Verdict/compare/073ac7ca4b9a8216752f71effc28a8c7798e345f...1a6089eff09c3af9a8e98867da4190637488630c)
concerned a paper and distribution checks.

The unfilled macro reports are independent of the [detached fill
experiments](results.md). No DRC or extraction result is transferred from
one configuration to another. All designs remain on **HOLD** for fabrication.
