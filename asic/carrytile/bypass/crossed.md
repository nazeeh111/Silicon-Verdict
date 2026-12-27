# Which change carries the ranking?

## Evidence available at registration

The [D-series](../README.md) and four [E-series builds](pins.json) are
known. The Direct and Neural adder sources stayed fixed. The D control
uses status D and a broadcast bypass. The E tagged control changes the
status to E. E matched also adds the two independent bypass selectors.
D used a 76% requested placement density and E used 82%. Actual placement
settings can vary by design. The E timing traces were already seen in
[job one](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52121767559)
and [job two](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52121782408).
Only the original order changed winner. No result for the six new
configurations was used to select the rules below.

## Complete the design

Cross both physical orders, all three controls and both density requests.
For each of the six known projects change only the two ASCII digits of
the requested density in the configuration. Preserve every byte of the
logic, test, interface, pin assignment, clock and remaining configuration.
Run the same public 1×1 SG13CMOS5L macro flow once per missing cell. Record
both the requested and initial targets, the feasible floor, routing
updates, final netlist, DEF, GDS, SDC, SPEF, reported warnings and
errors. A clamped request is still a result. Identical realized inputs or
outputs do not generate replication. Compare the tool revisions and
netlists before attributing anything to a changed request.

Require the original D or E checker, every precheck, the corresponding
all-state proof, the full unrestricted electrical and timing screen and
the 64 data endpoints plus 16 taps for each direction on each branch.
For ranking, use the same noninverted bypass setting and arithmetic
queries with both carry polarities. Report the maximum arithmetic period
for each implementation over the 32 bits and both polarities. Failures
stay in the denominator. No tuning, replacements or best-of-run choices.
Interrupted infrastructure runs may resume at identical inputs only.
These are circuit models. This test does not estimate process variation.

## Forecasts and scoring

Use the gap Direct minus Neural in femtoseconds. At each corner and lane
order let x, y, z denote the known gaps for D76, tagged82 and matched82.
Two simple explanations fit those observations exactly.

* Under a control-only explanation, transfer each control's gap to
  the other density. This predicts x, y and z respectively for D82,
  tagged76 and matched76.
* Under a shared placement effect, transfer the displacement y − x
  between requests. This assigns the whole D-to-tagged shift to
  placement. The predictions become y, x and z + x − y.

The primary discrepancy estimator takes the midpoint of these two
predictions, separately for every order and corner. Adding half the
estimated shift to one prediction minimizes maximum absolute error
over the segment between them. The segment is a sensitivity analysis.
A real layout can lie outside it. No fitted weight or clipping is
permitted. Keep half-femtoseconds exactly. Also evaluate fixed Direct
and fixed Neural choices, and the uncorrected original D76 prediction
for all six.

Choose the smaller required period (Direct at exact ties). Charge the
difference from the smaller realized period. Primary endpoint is the
mean excess period over the six new typical-corner layouts with every
selection charged, including small gaps. Predict that midpoint cost will
be at most the uncorrected D76 cost. Report ties as ties. Also report
mean absolute gap error for numeric predictors, largest incurred loss,
interval misses, signed margins, and how often decisions reverse with
both gaps strictly larger than 50 ps. Retain fast and slow results as
sensitivity checks on the same six implementations. If a build fails
there is no complete-panel success.

For each control report the gap at 82 minus that at 76. For each request
report tagged minus D and matched minus tagged. Difference of differences
tests whether a single shift fits both. These are local, paired changes
of entire hardened designs. The allocation of internal gates, buffers
and routes may all change. Avoid attributing the change solely to an
individual gate or to the nominal density number.

The [registered inputs and numerical predictions](crossed.json) govern this
study. The public workflow builds and checks macros only. **HOLD** for
submission and hardware.
