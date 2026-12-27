# Can the state change on the first launch be justified?

An independent reader of the [ordering protocol](ordering.md) identified
a necessary qualification. A gap between early carry and late control
signals does not prove that all 142 registers sampled the same old state.
The 12 ordering calculations and all functional bank results are known.
This additional protocol fixes the sampling checks before evaluating them.

## Scope of the inference

In the ordering test, assume a settled reload, stable C1 command and
payload, a single valid clock pulse, inactive reset, a coherent sampled
state and the prescribed isolated Q changes. A combinational cell with
a constant Boolean output for all admissible inputs is assumed not to
pulse. A stable step on one effective input must propagate to its
settled output within the printed bounds. The uncertainty reserve is a
bound on relative timing, applied once to a time difference.

Retain the original calculation and test the sampling assumption
separately. The launch command is present throughout the edge and remains
unchanged until after all hold apertures. No other external inputs move.
Setup, recovery, pulse widths and initial settling remain prerequisites.
No test below establishes the safety of a clock setting.

## Binding of every active and held input

Rebuild the path metadata from the original signed timing files and
reconstruct all other inputs on the traversed cells. Reject a dropped side
pin. Decode the exact program stream whose digest is bound to each probe
archive. Verify all C1 command and data bytes for the 36 endpoint shots per
layout, including the held additions with selector zero. Start with
unknown register contents and apply the three resets and every intervening
write to the routed logic. Verify all 142 pre-launch bits and each next
state in active and held trials. One wrong bit or missing input invalidates
the corresponding interpretation.

## Sampling screen

Use the same four layouts, three corners and SDF envelope with 0.5 ps
outward allowance per printed quantity. Include propagated clock paths.
Use the larger of the rise and fall hold limits, floored at zero.
Compute a conventional earliest clock-to-Q plus minimum combinational
delay from each launching register to each possible D pin. Compare it
with the latest capture clock plus the hold limit, both without relative
uncertainty and with the same 250 ps reserve. Intervals are independent
even along a shared portion of clock tree. Verify that every queried
register, wire and arc has its expected timing record.

Also test a more conservative argument in which an unproved register
can change immediately when its first possible clock arrives. It may
drive either rail. A register is certified only if no such event can
reach its D pin by the end of its hold aperture. In each simultaneous
round replace a newly certified source by its normal clock-to-Q lower
bound, or remove it if correctly sampling would leave it unchanged.
Assume a correctly sampling flip-flop without a Q change never pulses.
The union of expected switching registers over the active and held
probes is sufficient for this iteration. Stop when no register is added.
A partial fixed point leaves the premise unestablished by this rule.

Report the all-register count, margins and remaining uncertainty per
layout and corner, preserving both reserves. An unsuccessful screen is
inconclusive. The functional observations and their sufficient ordering
test stay separate from the new hold check. Neither substitutes for a
device measurement or a complete min/max timing review.
