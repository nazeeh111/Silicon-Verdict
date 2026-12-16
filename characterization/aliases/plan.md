# Can identical path predictions hide different captured bytes?

This is a follow-up to the [single-tile common-interval study](../../asic/fourway/observability.md), using the original routed netlists and their own SPEF. We have already seen the SDF and conditional OpenSTA results, the older, different two-tile waveform study and the lists of equivalent probes. No one-tile transistor transient has been scored. Use the same 124-register sequential model and the 19 external ports of each one-tile design. All conditions are **numerical experiments**.

## Frozen inputs

The widest common bit-3 comparison (lowest word on ties) uses A 61 and preload 0. Its exact 16 path descriptions including side assignments occur on 48 input words. Test that word, the previous A 205 target and the lowest word with the most toggled capture bits in the group. Select a single ramp and input separation for both assignments. The selections use the previously disclosed results. There is no new held-out arithmetic function here.

| Key | A | Preload | Launch | Capture | Toggled bits from launch |
|---|---:|---:|---:|---:|---:|
| short | 61 | 0 | 1 | 26 | 4 |
| original | 205 | 2 | 3 | 28 | 5 |
| full | 77 | 114 | 115 | 140 | 8 |

At typical the joint intersection for the two method comparisons, after the control ceilings, is 1,654.700 to 1,908.552 ps. The midpoint rounds to 1,782 ps. Setup includes 250 ps of uncertainty, absent from ideal PWL sources. Thus 1,532 ps is the **primary** test of a transition at the adjusted midpoint. Also test 1,782 ps for the unadjusted result, a short 1,250 ps diagnostic and a 5,000 ps functional control. The last two high widths are each half the selected separation capped at 1,000 ps. Hold A and command across both edges. Use a full-scale 250 ps linear clock ramp and 50 ps other ramps, with the same initialization sequence on every run. Use typical devices at 25 °C and 1.20 V for this registration.

1. At 1,532 ps, the bit prediction for every word and layout is that both Binary and both Signed copies pass bit 3 and both Direct and both Skew copies fail bit 3. Test the two comparisons separately. Count the full agreement requirement across the six layout and word pairs. Do not count ambiguous or invalid cases as correct.
2. Predict that at least one *fixed* lane on a fixed layout will show a different **whole-byte pass/fail** on two of the three stimuli at 1,532 ps despite identical conditional bit paths. Also test this at the other separations and report differences in the observed bit even if the word prediction fails. Distinguish wrong binary data from an unclassified rail. Report first passing grid points with all later settings correct for both copies. Report holes rather than assuming monotonicity. A comparison is trustworthy only with a valid wide control.
3. At 5,000 ps require every sample correct. Add mask-zero clocked idle and each of the four single-method masks on the short word only, keeping the exact clock and controls. Integrate the single modeled rail over a fixed window from 250 ps before launch through 3,000 ps after capture. Report both numerical settings and the signed difference from idle only if controls and all expected words agree. This includes state, logic, active monitors and clock. Each method has two copies. It excludes input drivers, readout beyond the cut and pads. Neither per-gate energy, a physical measurement nor a method ranking follows from the difference.

## Readout and failure policy

Use both ngspice 46 settings with KLU, direct gmin startup, an explicit recording mask and the pinned PSP models. Use maximum steps of 8 and 4 ps with relative tolerances 0.0001 and 0.00002. Keep complete console and voltage data at all retained samples for the input clock, 124 clock pins, 124 Q pins, eight bit-3 D inputs and rail current. Keep the same coupling and cut-load rule as the registered SV5 analysis. Print the circuit sizes. Use no device randomization. Failed solvers have no outcome. Retain their receipts and any reruns.

Require five ordered rising and falling crossings at half rail on every clock, exactly one pair per input pulse, a correct full preload after arming and a correct first update before capture. Read Q 500 ps before launch, 100 ps before the second input rising edge and 2,500, 2,750 and 3,000 ps after it. At each time test both bracketing samples and the linear interpolant. Require both numerical settings and all late samples for a resolved bit. Use the existing −10% to 20% and 80% to 110% rail windows. Require all 60 non-arithmetic bits correct at the end, including the command, echoes, XORs, toggle and Johnson monitors. Retain bad controls, disagreement, nonbinary or missing signals as explicit exclusions and report the fraction usable. Require agreement between this full readout and an independently written arithmetic and controller oracle. The sensitivity of identical case analyses to other activity is a hypothesis. Even a positive result could arise from reconvergence or a different path becoming limiting.

A pulse applied at a block input bypasses the package, carrier and actual shuttle. Read no performance into these synthetic intervals without further tests. No hardware, spending or fabrication is authorized.
