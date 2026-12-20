# Is there enough room for rectangular dummy metal?

**Three of twelve fixed layouts cannot attain 35% Metal2 coverage in their own extents with this class of rectangles.** The remaining nine upper bounds do not decide feasibility. A shared shuttle die has a different extent. These are conditional geometric bounds and confer no clearance for fabrication.

[Filled copies and controls](diagnostics.md) · [Question and scope](plan.md) · [IHP rule results](../devices/drc/) · [Initial Linux sweep](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49025961874) · [Exact counters](records/manifest.json)

All figures in the table are percentages of each block. The first four columns measure the GDS conductor union. No layout uses TopMetal1. The last numeric column rounds an upper bound **up** to four decimal places. Each decision uses integer areas before rounding. The cap accounts for geometry and the filler size and spacing rules. We have not clipped it at the separate 60% maximum global density limit.

| Design | M1 | M2 | M3 | M4 | M2 upper | Rectangles alone |
|---|---:|---:|---:|---:|---:|---|
| [sv1](records/sv1.json) | 37.623 | 18.204 | 17.219 | 16.601 | 34.9277 | insufficient |
| [counter_two](records/counter_two.json) | 37.650 | 18.596 | 18.506 | 17.463 | 33.4193 | insufficient |
| [dual](records/dual.json) | 37.422 | 16.237 | 14.783 | 12.285 | 37.7603 | inconclusive |
| [toggle_area](records/toggle_area.json) | 37.318 | 14.763 | 11.995 | 10.328 | 40.6550 | inconclusive |
| [toggle_delay](records/toggle_delay.json) | 37.535 | 18.958 | 20.318 | 20.441 | 32.7956 | insufficient |
| [practice](records/practice.json) | 37.642 | 14.475 | 11.349 | 10.044 | 41.8485 | inconclusive |
| [plain](records/plain.json) | 37.593 | 14.383 | 11.429 | 10.062 | 42.0826 | inconclusive |
| [ring](records/ring.json) | 37.521 | 14.636 | 11.914 | 10.145 | 40.9754 | inconclusive |
| [phase_two](records/phase_two.json) | 37.535 | 15.986 | 14.006 | 11.972 | 38.2013 | inconclusive |
| [phase_four_area](records/phase_four_area.json) | 41.107 | 7.007 | 7.976 | 9.077 | 66.8330 | inconclusive |
| [phase_four](records/phase_four.json) | 40.383 | 10.423 | 14.236 | 11.423 | 55.9121 | inconclusive |
| [accumulator_area](records/accumulator_area.json) | 36.320 | 14.955 | 17.605 | 12.683 | 40.2975 | inconclusive |

## What the computation proves

1. Every candidate fill rectangle has grid-aligned sides between 200 and 1,000 steps. Each step is 5 nm. Every area element of the rectangle lies in a 200 by 200 step grid square contained in it. Such a square must itself clear every existing Metal2 polygon. This is a necessary condition even when the chosen filler is much larger.
2. Compute all square origins in the outline. For each conductor rectangle, a candidate origin is forbidden when the sum of the squares of the two separated-axis gaps is **less than** 84². Gaps on overlapping axes are zero. Equality is allowed. The forbidden integer pairs are downward closed, so it suffices to add one exclusion rectangle for each maximal pair. [grid.cpp](grid.cpp) sweeps those origins column by column, retaining the last covered column of every row. The resulting union contains every possible legal filler. No supersampling or random trials are involved.
3. Cut the union through the interior of each grid row. A component of length L containing k nonempty filler segments can cover at most min(1000k, L − 84(k − 1)) steps. Distinct rectangles crossing that line must leave at least 84 steps between them. The two linear bounds cross at (L + 84)/1084. Taking the larger value of the minimum at the two nearest integers gives a valid upper bound. A run shorter than 200 cannot contribute. Sum over components and rows, then do the same for columns. Take the smaller of the two total areas. They are separate bounds on one set of rectangles. We do not charge the same gap twice.
4. For SV1 there are 200,121,572 possible lower-left corners. Their squares cover a union of 10,973,464,775 nm². The vertical cuts limit joint fill to 10,602,906,850 nm². With 11,541,434,675 nm² of conductor, the result is at most 22,144,341,525 nm² of the 63,400,579,200 nm² block. The threshold is 22,190,202,720 nm². At least 45.861195 µm² is still missing. We have made no straight-line extrapolation to the completed die.

The [manual](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.doc/doc/SG13CMOS5L_os_layout_rules.pdf) specifies the grid and rules Mn.j, MFil.a1, MFil.a2, MFil.b and MFil.c. The bound concerns non-touching rectangular islands, like those in the [PDK fill macro](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.tech/klayout/tech/macros/sg13cmos5l_filler_Metal.lym). It does not address connected shapes, angled filler, rerouting or a replacement layout. The macro looks inside a seal ring. These blocks have none. No custom fill geometry was put in a submission archive.

**Reference correction.** In the [archived plan](plan.md) the section numbers for Metal2 and fill point two sections too far ahead. In the pinned [SG13CMOS5L manual](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.doc/doc/SG13CMOS5L_os_layout_rules.pdf) revision 0.1, section 3.1 covers the drawing grid, section 5.15 gives the 35% global minimum in Mn.j, and section 5.16 gives MFil.a1, MFil.a2, MFil.b and MFil.c. The archived protocol and its digest stay unchanged. The numerical limits are the same.

## How to check

The [stream reader](stream.py) parses this restricted GDS subset in integer nanometres, including via instances and asymmetric path ends. [KLayout](compute.py) reads the same immutable GDS independently, checks an empty symmetric difference for all Metal2 polygons, and decomposes the union into disjoint rectangles. We check unaltered area, absence of pre-existing fill, slits and keep-outs, and the actual [density-deck boundary precedence](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.tech/klayout/tech/drc/rule_decks/density.drc#L514-L538). The disjoint decomposition is a precondition for the C++ routine. Never use it on overlapping raw boxes.

The first command below requires only Python and a C++17 compiler. The second also needs KLayout's Python package 0.30.14. The SV1 inputs are in the checkout. The third reads every archived GDS by its Git identity. Omit `--fetch` in the offline bundle clone.

```sh
python3 -m manufacturing.density.fixtures
python3 -m manufacturing.density.compute --design sv1 --check
python3 -m manufacturing.density.compute --fetch --check
```

[The workflow](../../.github/workflows/fill-bound.yml) runs in a fresh Linux environment. The small-window test uses an independent per-square distance test, paints the full union and enumerates each permitted segment count. It exercises exact spacing, near tangencies, runs above the maximum side, clipped boundaries, full and empty domains and invalid input.

## Consequence for integration

Let q be the fraction of the final density domain occupied by the block, with inside coverage r. Reaching 35% globally requires outside coverage of at least (0.35 − qr)/(1 − q) for 0 ≤ q < 1. For a fixed local upper bound, substituting that bound is optimistic. Crossing the boundary, changing the fill policy or rerouting requires a fresh check. Local 800 µm windows, power grid, matching, parasitic coupling and the other masks remain separate integration constraints. Get an explicit fill and signoff plan from the integrator and repeat DRC, LVS, extraction and timing on the assembled design.
