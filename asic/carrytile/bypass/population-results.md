# Visibility changes the sample

[Analysis plan](https://github.com/nazeeh111/Silicon-Verdict/blob/3e3d8e1e38b850c036bf30af01ca674e72fa7972/asic/carrytile/bypass/population.md) · [Exact fractions](records/population/summary.json) · [792 classes](records/population/classes.csv) · [Independent checks](test_population.py)

**The weighting of carry lengths can change the apparent winner.** In the
original matched layout at typical, averaging the 66 carry and length
classes with equal weight over the rankable ones gave Direct minus Neural
of +111.439 ps. Uniform operands instead gave −73.464 ps over the rankable
population. Retaining only simultaneous visible arithmetic writes shifted
the latter to −91.933 ps.

These are three averages of the same selected-path scores. They answer
different questions. The [registered worst-period test](results.md), which
can use different inputs for the two maxima, gave +99.668 ps for this
layout. None of the four values is a measured chip period.

The [follow-up with both endpoint directions](direction-results.md) recovers the missing classes and separates the effect of rescoring from the change in population. The original one-direction results here remain fixed.

## How many trials enter each comparison?

Take independent uniform 32-bit A and Q and both starting carry bits. A
trial is rankable only if each lane has a reported endpoint transition
consistent with the input. Of those, a trial is visible if both selected
answers differ from the preload Q. Joint exposure also requires the same
two writes on the bypass at the same operands and carry. The two matched
designs use separate lane inversions. Tagged denotes the E-level broadcast
control. All four layouts began at 82% placement density.

| Typical corner | Rankable / all | Visible / rankable | Joint / rankable | Mean gap, uniform (ps) | Mean gap, visible (ps) |
|---|---:|---:|---:|---:|---:|
| Original, tagged | 43.750% | 28.308% | 3.571% | +42.707 | +59.849 |
| Original, matched | 37.500% | 40.736% | 40.736% | −73.464 | −91.933 |
| Exchanged, tagged | 31.250% | 36.514% | 5.000% | +3.329 | +25.669 |
| Exchanged, matched | 37.500% | 46.427% | 46.427% | −316.876 | −334.432 |

A missing endpoint does not mean the adder fails. Each direction query
retained one timing path per endpoint. A different path might be active.
Endpoint direction is necessary for that report to describe the transition.
It cannot show what happened on every internal pin.

## Why the correction is exact for these scores

Write P = A XOR Q. For any fixed P, each Q still occurs exactly once, since
A = P XOR Q. If k is the number of low ones in P and c the incoming carry,
the sum starts at 1−c for each bit below k and at c for the stop when it
exists. Only these bits change. In each lane take the largest period among
reported transitions consistent with those facts, before checking Q. Keep
the higher bit on ties. The two paths and their scores now depend only on
(c, k) for that layout and corner.

A missed write is distinguishable on both targets exactly when Q has
the specified initial value at each distinct nominated position. If the
targets coincide they require the same value. Thus one half of the
class remains in that case and one quarter remains for distinct positions.
Weighting each visible trial by 2 or 4 respectively reconstructs the class
count and every sum of a class-constant score. The code verifies equality
of the exact integer numerators and denominators in all 12 layout and
corner combinations. Evidence for different corners comes from the same
four placements.

If a conditional timing failure depends on Q within the class, this
argument no longer reconstructs its rate. A fixed broadcast can also
make joint exposure impossible for a whole class. No reweighting can
recover missing observations with zero inclusion probability.

## Cost of using the unconditional winner

The unconditional worst-period comparison picked Neural in all four
typical layouts. Charge the additional modeled period of that choice
above the smaller rankable score for each input. The first two columns
use the exact population. The last three use a common 4,096-input
stream specified before this calculation. Each entry is in ps.

| Typical corner | Exact | Exact visible | Sample | Sample visible | Sample reweighted |
|---|---:|---:|---:|---:|---:|
| Original, tagged | 50.366 | 45.473 | 56.538 | 50.274 | 55.432 |
| Original, matched | 170.809 | 183.798 | 169.585 | 185.845 | 175.079 |
| Exchanged, tagged | 44.015 | 30.586 | 43.941 | 24.766 | 36.370 |
| Exchanged, matched | 318.207 | 335.701 | 318.499 | 338.686 | 321.391 |

The correction moved the sample mean closer to the exact mean for
three of four typical layouts. In the original tagged case it moved a
0.092 ps error to 5.066 ps using the displayed precision. Keep this
counterexample. The exact identity does not guarantee lower error on a
finite sample. Sample counts (rankable, visible) were (1808, 470),
(1534, 608), (1311, 475) and (1534, 698) in table order.

## Reproduce offline

~~~sh
python3 -Bu -m asic.carrytile.bypass.population
python3 -Bu -m unittest -v asic.carrytile.bypass.test_population
~~~

The test enumerates both carries, all operands and all ordered changing
positions at widths 1 through 5. It also selects the two physical targets
again by integer addition for every input in the fixed stream. The
[generator](population.py) checks each chosen bypass direction against the
reported mask. The arithmetic branch uses the zero-mask score throughout.
The denominator of the exact distribution is 36,893,488,147,419,103,232.
Use integer readers for large counts. **HOLD** for measurement and fabrication.
