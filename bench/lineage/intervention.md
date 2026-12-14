# Can the monitor be moved out of the way?

This follow-up uses the two existing practice designs. The binary-counter layout of Sub and FIR57 already shows a potential control limit on lanes 5, 10, 11 and 13 in at least one corner. The first Add and FIR35 layout also exists. The earlier SV1 Johnson-counter experiment motivates this intervention. All four functions are development examples. The only open outcomes here are the two new layouts. Neither build enters an acquisition or ranking leaderboard.

## Fixed comparison

Use the locked [calibration](plan.md) and [second](../../benchmark/rehearsal/) project sources. Change only the edge monitor to the existing two-nibble Johnson version, leaving the candidates, copy order, recipe, 1×2 allocation, 20 ns target, 250 ps uncertainty, toolchain, nominal parasitic extraction and constraints unchanged. Rebuild once per vehicle. Include both outcomes even on failure. Retry infrastructure failures on the same input and retain their run identities. Do not switch recipes or select a layout using its score.

The arithmetic is unaffected by construction and the register-to-register step must match the independent byte oracle including all 400 state bits. The count must agree on reachable states from reset, including wrap and disabled cycles. Require a failing deliberately incorrect counter, the four routed faults, gate regression and firmware replay. Require a valid original archive, the process checks, standard-cell macro LVS, positive setup and hold, no fanout or unresolved annotation faults. This is an engineering diagnostic only. Passing these tests cannot qualify the stream for manufacture.

## Decision and sensitivity

The primary screen counts six-lane banks where every copy clears all control paths in all three views with command 0xd0 held. Let the shortest resolvable period for each control and candidate have an independent bounded error of ±25 ps. Require the lane period minus the maximum control period to exceed 50 ps strictly. Count a vehicle as complete only when both banks pass. Report the paired changes for both vehicles, the minimum signed gaps, all failing lanes and the same counts at 0 and 50 ps radius. A missing qualified implementation cannot support a positive conclusion.

Separately compare each textbook and each graph choice to direct synthesis. Require all four compared lanes to pass control screening and both within-copy period differences to exceed twice the radius in the same direction in all views. Report a common winner only then. Do not substitute the margin of a faster or differently placed endpoint. Compare new and old static decisions on the intersection eligible under both rules. Include the unrestricted view as a diagnostic. The transfer rehearsal keeps its original sources, forecasts and fixture tags.

A positive screen means only that these reports leave room for a measurement. Static paths may be impossible to activate or have different timing at the carrier. These layouts share no imposed cell placement. A monitor change can alter optimization, routing, slew and clock arrival throughout the macro. It is a comparison of complete design policies and cannot isolate the intrinsic speed of either counter. No device observation, voltage or temperature qualification or external participation follows.
