# One footprint, two measurement choices

This is a **pre-silicon engineering experiment**. It addresses observability per two-tile macro. The chip, carrier, operating conditions and instrument response remain unconfirmed. All references to periods, lead times and margins on this page concern model outputs.

## What prompted the test

On the original DELAY 4 build, the conservative register timing limit of the counter overlaps three candidate lanes at all three library corners. The two-tile Johnson follow-up cleared that screen in the initial model. The smallest positive gap at the slow corner is just 6.377 ps. This is not a calibrated resolution. An earlier launch register becomes the limiting reference. Changing a monitor also remaps and moves the other logic.

An optional injection mux offers a second experiment if a board cannot deliver an informative pair of clock pulses. With command 0xff and enable high, a transition on UI0 selects the second preloaded word into each candidate. It requires independently calibrated relative input-to-clock timing. The end-to-end lead time includes the input buffer and mux. Never invert it into a frequency.

## Fixed two-tile follow-up

Use the same two-tile SG13CMOS5L pinout, gate library, clock and flow. Hold ABC at AREA 0 and vary two RTL choices in a 2 by 2 design.

| Monitor | Original launch path | Alternate select path available |
|---|---|---|
| Binary up-counter | plain, new | phase_two, previously observed |
| Johnson pair | ring, new | dual, new |

This decision rule precedes the three new routing runs. Treat the design search as adaptive. The previously observed phase_two result is development data. Retain the original DELAY 4 builds, the failed two-tile DELAY 4 placement, and both four-tile phase runs as supplementary controls. A four-tile delay-map fanout violation remains disqualifying even though the action succeeded. No yield or model-generalization inference follows from these few placements.

For periodic operation hold command 6 in broadcast across the short pair, with reset released and enable asserted. Analyze clock-to-clock paths in that condition. Also preserve unrestricted register paths. For select timing hold command 0xff, enable and reset release high, analyze UI0 to each D pin and subtract the external 4 ns input allowance. Report only the lead relative to the capture clock. The path states describe opposite operating modes. A control held constant by case analysis must be proved stable at the hardware interface before using that result.

## Declared comparison

Check arithmetic and control correspondence, pin and timing coverage, no unresolved electrical faults, and precheck before calling a variant a candidate. Keep these gates independent of comparative scores. Compare direct with each of two alternatives in each of two functions, following the fixed pairings (2,7), (3,6), (4,5), (8,13), (9,12) and (10,11) from SV1. Each pair needs the same strict order in both copies. No winner is selected from one convenient copy.

For a hypothetical symmetric uncertainty radius u per path, require both absolute copy gaps to exceed 2u and the smallest candidate time in all four involved paths to exceed the slowest control by more than 2u. Use integer femtoseconds for strict tests. Also require the direction to agree across the three library corners. Count informative contrasts separately for the two physical endpoints. Show u = 0, 10, 25, 50 and 100 ps. These are sensitivity settings. They are not instrument measurements, manufacturing distributions or confidence levels.

The primary engineering metric is the **number of robust periodic contrasts at 25 ps** under the held command. Compare the four two-tile cells on that metric. Break ties by the corresponding separate phase count, then by larger minimum setup margin over the controls, and finally fewer cells. Report the maximum feasible radius for each contrast. A rank is a screening recommendation only. Full-cell verification, qualified operating and equipment limits, all-in price and user approval remain separate. A periodic decision remains unresolved if the board cannot reach the short pair. No amount of phase coverage can fill that gap.
