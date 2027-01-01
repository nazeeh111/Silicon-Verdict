# Live robust queue protocol

Freeze this file before synthesizing or routing the new switchable circuits and before requesting any placements on the four reserve tasks. The [retrospective stress results](README.md) and [previous mapping study](../study.md) informed the method. This is a computational experiment using unobserved placements on known tasks and a separate function with new inputs. No measured hardware performance is an endpoint.

## Two groups

1. Reuse every remaining mapped antisymmetric filter without a released placement from the original pool of 22. These four tasks are 9–27, 11–15, 13–25 and 17–29. Use the four archived maps in the existing Direct, Fold, Delta and Butterfly order. They were screened on mapped metrics and are a selected group. Check the published maps, the existing timing manifests and the local inventory for prior reports before starting.
2. Generate six switchable filters. Use unordered odd pairs from 3 through 31. Omit the 22 original pairs and the six previously studied symmetric pairs. Sort by the ascending SHA-256 digest of ASCII `sv-phase-wire-01|a|b`, substituting decimal integers, with no spaces, leading zeros or newline. Use the first six. Retain all tasks, including ties, processing errors and failed preparations. There is no redraw.

For the new filters let the four unsigned five-bit inputs be w, x, y and z. Let u = w − z and v = x − y. The result is a **signed twelve-bit** integer equal to au + bv at phase zero and bu + av at phase one. The phase bit is an unrestricted fifth input. The absolute result is at most 1,860. Use the following four designs.

* Direct computes both four-product expressions and selects the output.
* Fold swaps the differences under phase control before the products.
* Delta computes a(u + v) and adds (b − a) times one selected difference.
* Butterfly combines the half-sum of coefficients times (u + v) and the half-difference times (v − u), reversing the sign of the second term when the phase changes.

Use the [RTL checks](../rtl/README.md) including full launch and capture equivalence, an independent integer check on all 2,097,152 inputs per task, and serial simulation. Require all maps and tool settings to be frozen in a verified public revision before the first new placement. Keep the original Yosys and nextpnr versions and pin assignments. No hardware operation.

## Decisions

Use iCE40 UP5K SG48, one thread, 12 MHz, seeds 17, 53 and 97 in that order, one unit for each successful placement with packed design, SDF and timing report. Use exactly one call per requested job. Include all clocked harness paths. [The timing model](README.md) defines costs. Require **zero excess** simultaneously for every common multiplier from 0.8 through 1.2 and every local wire deviation of at most 1% of the scaled delay.

Check for a guaranteed fixed choice after every report. A complete design qualifies if its upper stress envelope never exceeds the observed lower envelope of any rival. If several qualify, minimize worst nonnegative excess then take declaration order. If every candidate is already blocked by a complete competitor somewhere in the range, stop with an impossibility proof. In all other states, request the first unreported seed of a design chosen by the following rule.

1. Request unseen designs in declaration order.
2. If some complete design remains possible, consider all such rows and take the one with the smallest worst ratio to its observed rivals. Request its most limiting rival.
3. Otherwise choose the remaining possible design with the smallest observed nominal maximum.

Break all design ties by declaration order. Save the prefix and its decision, with the minimum supporting set of known jobs. Publish and verify the complete selection checkpoint **before** running any deferred jobs. Missing records, tool failures, disconnected expected arcs and mismatched timing require a hold. Preserve failures and verify earlier effects on resume.

## Audit and comparisons

Execute every deferred job in a separate audit. Independently replay the order, every prefix and the final guarantees. Verify causal stopping and minimum report counts at decision time and in the full table. Distinguish optimal evidence for the chosen conclusion from a policy that knows the outcomes in advance. For impossible cases, report the best fixed alternative and its worst excess on the completed panel.

On exactly the same tasks replay declaration priority, mapped LUT priority, mapped logic-depth priority, a nominal race and full enumeration. For priority baselines take the first incomplete design in priority order that is still possible or still needed to disqualify an active complete row. If this leaves no candidate, use the first incomplete row. For nominal race request the smallest observed nominal maximum among incomplete rows, scoring an unopened row zero. Use the same robust positive and negative stopping rules and the same seed order for all selective replays. Report route counts and the excess of untested first preferences. Report separately how often the first nominal scalar decision itself survives the full uncertainty test. Keep the groups separate. All runs including the audit are paid work. Do not claim throughput, model superiority, manufacturing yield or population frequencies.
