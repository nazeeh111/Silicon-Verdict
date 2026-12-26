# Can the control fields improve the three-operand screen?

26 December 2026 UTC. This analysis follows the [first-stop experiment](../precheck/). We already know every path of that experiment, including its 53 passes and 3,782 total trials. The [arithmetic calculation](../costs.json) alone gives 3,822. We have inspected the fan-in graphs, tried propagating alternative next-state functions and explored a lower cost relaxation. The proposed bound is a post-hoc claim about four digital images. No new sensor, pilot sign-off or held-out test is involved.

## Comparison class

Keep the four macOS builds, 3,170 equally weighted labels and identical operands across all four images. A label is a healthy control, one shared primitive output inversion or an unordered pair. Give a label one continuous execution of the [original protocol](../trial-plan.md). Inversion applies to every use of those outputs between acknowledgement of the all-lanes arithmetic command and removal before sealing. All other commands, the physical-pin test procedure, nominal replies and first-rejection rule stay fixed. Runs must have valid clocks, reset, communication and readout on the unmodified image. Do not score aborts, artificial losses or a failed positive control as detections.

A screen has one ordered list of addresses in 0 through 65,535. Each requires separate one-, two- and three-edge comparisons in order, unless the run stopped. Use all eight arithmetic bytes and all control fields. Minimize the number of addresses for a screen rejecting **at least 3,117** of the labels, then the sum of the number of comparisons performed over the 3,170 runs. The same list and order apply until rejection, independently of layout, label, or timing of the nominal replies. Require the four healthy controls to pass. Also ask whether any additional label could be rejected, even with a longer list. In both classes report the separate requirement of detecting the same 3,117 labels as the original screen. This changes the scope of the lower bound if some of the other 53 can be detected.

## Active interval

Assume the settled command boundary of the transition tables while the switches are active. Specifically, the fitted 22 receiver outputs include an armed bit at one, command 47 and six zero bits at zero. The token is free. The operand is stable for the arithmetic burst. The burst begins from a correctly broadcast Q. Compare with the same wire and clock inputs in the nominal run. Outside the active interval the intervention is off. Require a receiver edge after deactivation before any further command, with the preceding boundary still in force at that edge.

Also examine a narrower class. In the unmodified execution require the following three receiver bits, in the displayed order, **to differ from 110** at every sampling edge from assertion through the first receiver edge after deactivation.

| Image | Net names |
|---|---|
| Original | n1118, n1119, n1121 |
| Exchange | n1145, n1147, n1146 |
| No carry | n1143, n1144, n1145 |
| No carry, exchange | n887, n888, n886 |

Exploration of the decoded equations found those conditions. They are candidate sufficient conditions, not a proposed architectural register map. No extra constants on other registers are permitted in the symbolic check. In particular, do not assume the eight temporary readout bits in each model agree while the switches are active. Check the chosen nominal schedule at the pins with passive probes. Require agreement with the original healthy responses. Publish any failed guard, wire discrepancy or solver failure. No extension to unstated legal states by assuming they are unreachable.

## Predictions to test

* In the narrower class all 53 observed passes remain indistinguishable from healthy for any list. Allow differences in up to eight receiver registers during selection, prove no other differences including at the output pins and prove full state agreement on the first inactive receiver edge. Use a second Boolean check against the decoded equations and verify sensitivity to a deliberately weakened guard.
* For both classes, a subpopulation with no direct route to a control register or output pin supplies three disjoint necessary test sets. For the 2,246 arithmetic failures in this subpopulation, predict a minimum total cost of 2,434 with three operands. Independently check the finite search over all addresses, permitting repeats.
* Where the 53 passes are forced, the other 871 labels outside those two populations may optimistically fail at the first trial. Predict a sharp 3,782 total. Where only 39 passes are forced, report the weaker bound separately. Keep the stated coverage target when analyzing the weaker class and allow for trading undetected labels between populations.

This is a two-state, zero-delay circuit test. It determines neither defect rates nor a safe hardware test sequence. The stopped driver must still reject an abnormal preflight. HOLD for any physical interpretation.
