# Single-select experiment on the combined two-tile layout

This is a separate exploratory endpoint. Prior evidence includes the aggregate static select and clock timing, exercise results on the held-clock paths and negative interim SDF clock margins for the reference and Johnson-only layouts. This plan precedes the new common select search. The only injection-capable macro with an archived independent rebuild in the three-layout pool is **dual**. There is no substitution of another layout if results disappoint.

## Timing contract

Hold UIO at 0xff, UI[7:1] at zero, reset released and enable high for the test. Prime both operands using the original slow protocol. Then the only changing data input is UI0 rising. Deliver one clock edge and read with the clock stopped. At a sufficiently early select transition all final words should be captured. At a sufficiently late transition the old results should remain. The endpoint is required select lead in picoseconds at the macro pins, with setup uncertainty. The interface may skew board-plane crossings relative to these pins. This quantity is neither a periodic launch interval nor the reciprocal of a maximum frequency.

## Locked choices

Apply the [same-bit search](plan.md) to all four comparisons in dual. For every task, launch bit and initial word, preload a second word with one changed bit. Verify the full old and new functions. Require a Boolean single-switch certificate from the same external UI0 edge to the same observed output bit in all four copies. Model the held commands, preload state and local launch Qs explicitly. In this endpoint the Qs themselves do not switch. A changing select can create reconvergent uncertainty even when data inputs match. Keep the conservative side-pin criterion.

The SDF file score starts at UI0, sums the listed data delays, setup and 250 ps uncertainty, and subtracts the propagated capture clock latency. No launch clock or external 4 ns arrival delay belongs in this sum. Use the published held-select reference maximum separately in each library corner. Retain the same minimum pairwise gap, control gap, tie breaks and 25 ps sensitivity as the clocked study. Neither SDF envelope is a probability interval.

Publish the search result before independent OpenSTA replay. For each proposed transition constrain the path's stable sides and require the exact ordered chain of pins and polarities, with a UI0 start and the correct capture D. Remove the SDC external 4 ns arrival allowance. Check both copies across three corners. Retain the original search ranking and every exclusion. Replay the planned pin changes, slow controls, counter and complete arithmetic values in the functional model with a deliberate negative control. Absence of a single-switch certificate leaves a case unresolved. A physical trial would require separate calibration, approvals and a lab freeze.
