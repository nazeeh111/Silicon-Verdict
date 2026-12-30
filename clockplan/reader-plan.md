# Does the planned comparison survive reading the clock?

This analysis uses the published typical-corner stage 108 adder tables, and is retrospective. We know the exact-delivery and bounded-delivery answers, the reader used in the earlier E comparison and the stated Virginia Tech sampling ceiling. We have no measurement of timing on this design. All rates below are modeling choices.

## Planned checks

At each setting count of one, two and three, maximize the uniform population of inputs that distinguish opposite winners on both assignments. Require identical stimuli, all four retention checks, both whole-word bypasses and the unrestricted controls. Preserve the complete 2⁶⁵ denominator. Compare both choosing new settings and transferring the previous setting list unchanged. At two settings also keep the previously optimized 47,901 ps request. Check at exact delivery and a ±25 ps delivery allowance. Each model threshold still has 25 ps uncertainty. For each row calculate the ideal sampled envelope and compare it with a conservative symmetric enclosure.

Check 16, 32, 64, 80, 100, 160, 320, 500 and 1000 billion samples per second and an ideal direct reading with no extra measurement error. The 16 rate is motivated by a [listed equipment ceiling](https://bricc.ece.vt.edu/equipment_facilities.html). The other rates are sensitivity scenarios. The ideal reader expands the inferred interval by 2 ps, following [the earlier rule](../bench/carrytile/common_pulse/transfer/sampling.md). The 2 ps term is a study assumption. No voltage calibration or actual input bandwidth is implied.

For each case take the complete reconstructed interval for every sampling phase at a request. Require it to lie entirely above or at the inclusive pass floor and below the strict miss ceiling. The periods in this study can serve different experiments. We do not require separately identifiable, ordered levels for bracketing one physical endpoint. Distinguishing two levels would require an additional disjointness test. The sample grid is distinct from the 1 ps clock programming grid.

Check the analytic bounds with direct evaluation of monotone inequalities. Cross-check selected schedules against raw rational envelope calculations, complete membership sets and a small independent enumeration over sample phases, including exact crossings. If the full model gives no useful input, report zero. Keep omitted controls, unobservable cases and unselected cases in the denominator.

No value from this analysis authorizes fabrication, instrument access or operation. A passing calculation on an ideal threshold does not qualify an internal clock path.
