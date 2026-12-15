# Do the two guarded inputs survive the resistance change?

The [subsequent cross-build check](history/builds.md) rejected two of the six fixed choices at the same clock radius. The resistance comparison below uses a single executable.

**Both preserved all three original midpoints on this layout.** The more precise reports moved 4,780 of 4,800 slacks between the two networks. None of those changes reverses a register sign or invalidates the two selected input tests. A scaled control loses two fixed periods for one input. The limits describe the models in this experiment. No chip frequency is qualified.

[Plan](sensitivity.md) · [First extraction audit](README.md) · [Timing run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49483819633) · [Raw reports](https://github.com/nazeeh111/Silicon-Verdict/tree/7b5daca648764a77d01d2e5b1f44220752d14b3f/audit/openrcx/reports/resistance) · [Decisions](records/resistance/decisions.json) · [Print precision audit](records/resistance/rounding.json)

## Fixed clock settings

Test subtraction, bit 7. Active holds A = 0 and moves B from 0 to 2. Stored holds A = 128 and moves B from 0 to 4. Direct lanes 2 and 7 should keep the old bit. Prefix lanes 3 and 6 should capture the new bit. Intervals are open. A 25 ps clock radius is already included, with zero extra data reserve. A positive margin is the smallest remaining distance from the original midpoint to any old-data, new-data, active control, duty or same-edge limit. A negative value measures a failed bound. All numbers are in ps on the reported model grid.

| Input | View | Fixed period | Joint open interval | Margin, Nominal | Margin, Default | Margin, Scaled |
|---|---|---:|---|---:|---:|---:|
| Active | FF | 1354.3745 | (1324.631, 1384.118) | 29.7435 | 29.7605 | 9.9685 |
| Active | TT | 2035.567 | (1973.738, 2097.310) | 61.829 | 61.743 | 29.819 |
| Active | SS | 3237.5875 | (3132.406, 3342.670) | 105.1815 | 105.0825 | 53.5125 |
| Stored | FF | 1084 | (1082, 1086) | 2 | 2 | −12.878 |
| Stored | TT | 1637.5 | (1622, 1653) | 15.5 | 15.5 | −6.446 |
| Stored | SS | 2598.5 | (2548, 2649) | 50.5 | 50.5 | 14.262 |

Each network uses its own static timing analysis (STA) jointly with the original delay annotation (SDF). The open interval column intersects the Nominal and Default decisions at that corner, excluding the separate Scaled control. For each row we compute the largest required new-bit or active-control delay and duty floor and the smallest old-bit limit across all views, then move the ends inward by 25 ps. The same-edge check must separately exceed 25 ps. Direct constraint evaluation agrees with the intersection. For Stored, the original SDF sets both endpoints in every corner. For Active in TT and SS, the Nominal STA sets the lower endpoint and the Default STA sets the upper endpoint.

The Scaled control multiplies all nominal R and C entries by 1.25. For Stored at TT the new interval (1643.946, 1653) still exists, but the fixed period misses it. At FF the lower limit 1096.878 exceeds the upper 1086. A new period cannot repair this ordering. We count failures on the fixed grid and do not choose a replacement.

## Full analysis

Each network returned 690 exact signed pin queries, covering 537 paired requests with reuse. We reproduced all 27 original full-register reports and diagnostics and all nominal signed paths byte for byte. For each network we checked 400 register endpoints in each combination of three views, two commands and setup or hold. There are 14,400 checks of correlated quantities. The largest Default versus Nominal slack shift is 1.4441 ps. The magnitude exceeds 1 ps in 94 comparisons. The limiting signed data paths and all pass decisions match. Under Scaled, all 4,800 slacks shift, 172 signed paths change and every register sign remains unchanged.

| Network with original SDF | At 0 ps | At 25 ps | At 50 ps | At any tested radius with 250 ps added reserve |
|---|---:|---:|---:|---:|
| Nominal | 2 | 2 | 1 | 0 |
| Default | 2 | 2 | 1 | 0 |
| Intersection | 2 | 2 | 1 | 0 |
| Scaled | 2 | 1 | 1 | 0 |

Counts are successful selections out of 24 (six selectors on four tasks). Each must pass at every corner with a potentially different period at each corner. Selections can repeat the same comparison. Scaled is a sensitivity control. It does not estimate process variation.

## Why two printed maxima differ

A separate retrospective comparison pairs each of the 9,600 unscaled detailed readings with its earlier image-build output. All ordered data-pin lists match. The coarse writer reported 1,193 changed slacks. The detailed writer reports 3,587 additional changes. The 83 checks with a coarse change of 10 ps give changes from 0.0213 to 1.3127 ps in the detailed build.

For each printed positive slack, find its two neighboring representable decimals at the writer's precision. Average the value with each neighbor to obtain an outward closed interval of inputs that could round to that value. Use unequal steps at a decade boundary. For 9,472 pairs the coarse and detailed intervals intersect. The other 128, all under held controls, are incompatible with a change of printing precision alone. Both builds and reporting paths differ. The comparison cannot identify the source of those differences. Neither sensitivity exercise resolves the response to floating metal.

## Replay

~~~sh
python3 -m bench.lineage.outline.response.study
python3 -m unittest discover -s bench/lineage/outline/response -t . -v
python3 -m bench.lineage.outline.response.study --fetch
python3 -m bench.lineage.outline.response.precision --fetch
~~~

The default recomputes the decisions from the stored limits, validates the nine complete pulse reports and reconciles held minima, registers, qualification flags and warnings. The pinned summary covers the recorded result. Deriving the individual path values, network contents and counts requires the raw replay. The last two commands retrieve immutable Git objects and reparse the reports. For a later offline pass, replace the first `--fetch` with `--raw` and omit the second. To regenerate the timing reports use the pinned build and the feedback-resistance stage in the [workflow](../../../../.github/workflows/reproduce.yml). HOLD remains in force.
