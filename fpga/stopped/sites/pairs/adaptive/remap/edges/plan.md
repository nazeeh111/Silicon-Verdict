# Does the driver's slow sequence still miss these cases?

24 December 2026 UTC. The published [five-input test](../guard-plan.md) compares one captured arithmetic edge per input through the actual serial protocol. Each record exercises the strict checker for that single transaction. The four earlier inputs were **not** the four stages of [the board driver](../../../../../driver.py). That procedure issues three slow trials of one, two and three arithmetic edges at the same A and Q, followed by a separate two-edge trial. The distinction could change a practical screening decision.

All single-edge results, all three exposure predicates and both [site translations](../ports/) are already known. This is a post-hoc extension on these same circuits. No multi-edge responses have been inspected for these intervention cases. The test is digital. Do not apply fault controls to a physical device.

## Prospective checks on these examples

For each original no-carry image and its corresponding Linux reroute, include the unchanged circuit and each of the three previously selected cases on its own image. Use macOS IDs (9, 11), (22, 0) and (26, 30) and Linux IDs (17, 28), (30, 0) and (22, 27). Keep the no-carry RTL, decoded images, label assignments and serial request protocol. Keep all lanes enabled, use uniform preload and no private write. Apply each inversion at every arithmetic edge in a burst, with no inversion during reset, preload, hold or serial control. Reset and reload before each trial. Retain the existing idle pulse and 17-edge reset controls.

Use the old five packet addresses, in order 79, 57, 107, 28 and 266. For each, call the driver to generate its four packets with tags starting at 0, 4, 8, 12 or 16. The fourth stage will run as an ordinary digital two-edge replay. Do not ascribe timing or calibration evidence to it. Continue after a failed comparison **only in simulation**, logging the first trial that would require stopping. Compare each separate address with its healthy control and report every later disagreement. Check the 16 return bytes and packet framing, CRC, status, counters, intermediate captures, control signals and command identity. Compare Icarus and Verilator and both build origins. Five processes per origin and engine, 20 trials per process and 296 wire bytes per trial imply 29,600 bytes per origin and engine.

* Both pair interventions should pass all three slow comparisons at each of the first four addresses. Their distinguishing sets depend only on A. Both should fail on edge count one at 266.
* The exchange single should fail on edge count two at address 79. The first edge produces 123, whose bits 0, 1 and 4 have odd parity. It should also fail on count one at 266.
* Healthy controls should always pass. Each fourth-stage result should equal the second-stage result in payload, independently of tags and counters. The two origins should match after relabelling.

## Design question

Over the complete input domain of the four calibrated dictionaries, count the minimum number of distinct operands needed to **detect an arithmetic deviation** with the three slow edge counts. Keep all classes distinguishable from healthy arithmetic under uniform preload and the shared single/pair model. Minimize worst-case operand count first. Use actual label weights and, separately, equal class weights to compare cost up to first arithmetic deviation. Where computation permits, minimize those costs among shortest lists. Predict fewer than three operands will fail because the original disjoint A requirements persist across repeated edges. Report any optimality gap.

This last question concerns only the eight arithmetic bytes. It does not authorize issuing a pulse after a failed hardware check, and does not certify the six unmeasured auxiliary byte functions on the entire input domain. A valid reduction must show why predicates can be evaluated on a healthy prefix and why any unmeasured state cannot change the answer. Verify with an independent replay. Out-of-channel observations, unsupported inputs, bad controls and stale image identity are grounds to withhold a diagnosis.
