# Can the first clock crossing move the rail estimate?

**HOLD. Synthetic fixture only.** Two artificial current profiles give the
same reported energy at the midpoint of the first clock crossing. One
profile is insensitive to the crossing position. For the other, moving
the crossing within one sample interval can change the paired result by
**0.028125 pJ** in either direction. The fixture allows 0.010 pJ per
pair. This tests a sensitivity missing from the flat-current rehearsal.

From the repository root, run the [diagnostic](check.py) and its tests.
Both work in memory without equipment, input paths or capture files.

~~~sh
python3 -B -m bench.carrytile.rail_check
python3 -B -m unittest -v bench.carrytile.rail_check.test_check
~~~

The diagnostic rebuilds both [E pretests](../selector.md) with energy
enabled and one reference input. For each layout it checks all 190 events,
including guards and references. It changes only the 144 sweep traces and
requires the [reader](../collect.py) to return exactly the original
observations. The synthetic traces themselves differ. The [tests](test_check.py)
pin the two plan hashes.

Each layout contributes 72 active and held pairs matched by input, arm,
repeat and requested period. All 28 pairs with an active word error stay
in the calculation. All 72 stressed pairs have possible differences
outside the illustrative allowance. These are deliberately constructed
cases. The counts give no estimate of how often this occurs on a device.

| Whole rail, active minus held | Midpoint (pJ) | Range under stress (pJ) |
|---|---:|---:|
| Addition | 2.216500 | 2.188375 to 2.244625 |
| Masked addition | 2.216500 | 2.188375 to 2.244625 |
| Bypass | 1.209000 | 1.180875 to 1.237125 |

## How the midpoint hides the change

The [fixture](../fixture.py) places the first rising edge between 196500
and 197000 ps. The [integrator](../../trace.py) uses their midpoint and
interpolates power linearly. The window runs from 3500 ps before the
crossing to 198000 ps after it.

At 193000, 219500 and 395000 ps, add 150, −25 and 50 microamps respectively
to the fixture current. The two boundary samples create clipped triangles
of extra power. The middle sample removes exactly their combined area at
the midpoint. Let *x* be the fraction of the 500 ps interval elapsed at
the crossing, from zero to one. The change in one integral, in picojoules,
is

~~~text
0.0375 (1 − x)² + 0.0125 x² − 0.0125
~~~

The maximum is +0.025 at zero. The minimum is −0.003125 at three quarters.
Checking just the two ends misses the minimum. The diagnostic derives
these extrema directly from the power samples with rational arithmetic.

If the active and held crossings can move separately, subtract the held
maximum from the active minimum for the lower bound and reverse those
choices for the upper bound. Identical shifts cancel in this example.
Nothing requires that cancellation across separate records. Averaging
repeats cannot guarantee a smaller worst case.

## What this bounds

This is the effect of shifting a fixed window over interpolated samples
on this uniform grid. The [existing allowance](../analysis.py) doubles
the declared per-window uncertainty. A future uncertainty budget would
need to show whether it already covers alignment before combining errors.
The diagnostic makes no assumption about unobserved power between samples
beyond the interpolation model. It leaves timebase error, bandwidth,
voltage and current calibration, and sampling noise unassessed. There is
no lane or individual adder attribution, measured model input or device
evidence here.
