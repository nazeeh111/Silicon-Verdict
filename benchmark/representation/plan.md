# A test of equivalent presentations of unseen filters

## Question fixed before running these designs

Does an estimator of the discrepancy between an ideal-wire projection and a routed implementation pick a lower-cost program on new functions? Can a search over representations of a single mapped circuit compete with changing the arithmetic? This is a prospective software experiment. No chip or FPGA board is measured.

[Christian Pilato's study](https://arxiv.org/abs/2612.09567) and its [research software](https://github.com/soclab-polimi/open-eda-repro) distinguish reproducibility of a fixed specification from variation across equivalent inputs. We adopt that distinction. Our comparison holds a proved **mapped graph** fixed, independently crosses two serialization changes with bus orientation, and tests a choice among separate arithmetic programs. Names and ordering can influence algorithms. We assign neither a probability law to all relabelings nor an independent-device interpretation to these contexts.

Only earlier published results and a tool smoke test on the previously studied coefficients (3,5) informed this design. Do not examine mapping or route results for the new panel before their respective freezes. All membership, tie orders and rules below are fixed before dispatch. The reference draw is primary. A stress result cannot replace it.

## Programs

Return the low byte of xA + yB with two unsigned input bytes and each increasing odd pair 97 ≤ x < y ≤ 127. Previous development responses cover 65 through 95. The different input pairs (1,0) and (0,1) identify the function exactly in this frame. Use this order for methods and ties throughout.

1. Signed groups the nonadjacent signed digits of both coefficients, summing both signs separately.
2. Split factors out 64(A+B) and uses Signed on the positive residuals. It is the earlier high-bit proposal, now outside its earlier test range.
3. Direct lets Yosys infer constant multiplications from the literal expression.
4. Binary uses balanced positive shift and add terms.
5. Fold computes 128(A+B) minus the sum with coefficients 128−x and 128−y. Use Signed on the two deficits. This additional construction was proposed in the current GPT-6 Codex session. Its identity follows by expansion, and only the parity of A+B enters the high term. No claim of new arithmetic, independent design by human experts, or causal AI benefit follows.

Sort the 120 task IDs k{x}x{y} by SHA-256 of the ASCII string `sv-presentation-1|` followed by that ID. Use the first 24 untouched as an ordinary sample without replacement. For each remaining ID count strict pairwise disagreements between number of add/subtract nodes and the existing structural carry-delay proxy across the four shift-and-add programs. Take eight with the largest counts, breaking ties by the same hash order. No physical output is used in selection. Charge all 160 labels even when two sources or mappings coincide.

## Two freezes

First publish the full roster, all selected operations and RTL hashes, model and scoring rules before any new mapping. Verify each program algebraically and over all 65,536 input pairs. Use the prior Yosys miter, generic delay simulations and FPGA routes with fixed pins and seeds 11, 29 and 47. Keep the iCE40 estimate distinct from the ASIC projections. For each mapped IHP bank, prove the output after two edges with an independently generated arithmetic reference and a wrong-answer control.

Then publish predictions and all mapped input digests before any ASIC placement. Both primary selectors see the same five ideal-wire ASIC estimates. Ideal chooses the smallest. Calibrated adds the fitted discrepancy to each estimate and chooses the smallest corrected value. Use exact arithmetic, without snapping a predicted value to a clock grid.

Fit only on the 120 earlier tasks, combining the [32](../gain/) and [88](../split/) published panels. Retain Direct, Binary, Signed and Split from each, regardless of their ideal electrical flags. Confirm every selected label has a cost on both sides. No Fold outcome enters training. For each row let y be the larger of the two typical routed periods minus the ideal period, in femtoseconds. Use these eight features in order.

- Ideal period divided by one million femtoseconds.
- Count of ideal electrical violations clipped at 12, divided by four.
- Number of additions divided by eight.
- Number of subtractions divided by four.
- Number of explicit products divided by two.
- Number of shifts divided by eight.
- Maximum operator depth divided by eight, with shifts at zero cost.
- Maximum reuse count of an intermediate result, divided by four. Inputs do not count as intermediates.

Center the responses and features separately within each task. Choose w to minimize the summed squared residual plus 4 times its squared Euclidean norm. Use the uncentered feature vector to predict the relative correction. Subtracting a common per-task term cannot change the chosen program. The reuse column is constant within the training tasks and its fitted weight is exactly zero. Treat remaining systematic offsets as unidentified. This rule aims at decisions and does not predict calibrated absolute delays.

## Eight route contexts

Use the pinned LibreLane image and IHP five-metal library, fixture, floorplan, constraints and parasitic rules from the prior two-orientation experiment. The unaltered mapped netlist is the source for every presentation. For each orientation (left and right) run the full two-by-two crossing of these deterministic factors.

- Names. Within the set of unescaped Yosys automatic labels of the form underscore, digits, underscore, permute identifiers by sorting the original names against the SHA-256 order defined in the program. Keep named banks, ports, pin directions, constants and all connectivity. Preserve text outside the substituted tokens.
- Order. Permute the serialized cell instance statements by a fixed hash of the original ordinal. Keep the declaration order and each cell body. Preserve logical names except as independently specified above. If an identity permutation occurs, rotate once.

Keys include the task and the SHA-256 of the canonical netlist, so duplicate canonical netlist bytes within a task get the same substitutions. Report “changed graph” using these exact bytes as identity. Isomorphic graphs with different original serializations may have different digests and assignments. Prove inverse recovery of the exact base bytes and a forward match to the assigned treatment, then prove the transformed netlist before placement and the routed netlist afterward. Validate the pin constraints, clock tree, endpoint reports, extracted parasitics and controls. A change in the identity of a mapped cell alone is not a speed result.

## Endpoints

For method i define C(i) as the maximum of its **eight** typical extracted setup periods. Lower is better. The primary loss is 100(C(i)/min C − 1). Each estimate includes the same setup uncertainty. The maximum protects against just the recorded presentations and orientations. It does not cover future layouts or process variation. The other two library corners use the same routed geometries.

**Prediction.** Calibrated has strictly smaller mean loss than Ideal on the 24 reference functions. Report the signed difference (Calibrated minus Ideal) in percentage points, changed labels and graphs, wins, ties and losses, worst case and a leave-one-task-out range. Also give a descriptive 10,000-resample paired task interval, seed 97127, sorted positions 250 and 9750 starting at one. For a cohort of n tasks restart Python random.Random(97127) once and draw n indices with replacement using randrange(n) for each resample, in the original sample hash order (stress in risk order). Keep the two rules paired. Use the same algorithm on complete cases in their original relative order if needed. Count changes and wins per task. A win is lower Calibrated loss. Include the maximum signed difference and the maximum loss of each strategy. This is a fixed development continuation on a finite frame. It supplies no population guarantee. Score the eight stress tasks separately. Never count a library corner, lane or seed as a new task.

Report the five individual choices, Signed with Split and Signed with Fold using the lower ideal score, every fixed pair under the same rule, the lowest unit delay, the lowest mapped depth and the best median FPGA route. Preserve ties and counts. Include both strict order and tie changes of Signed versus Split and of all method pairs. Give within-graph ranges from the four serializations by side, distinguishing relabeling alone, order alone and their combination. Compare with the largest individual arithmetic-program losses and with a 25 ps per-score perturbation. Two programs are robustly separated over the finite contexts at that radius only if the slower cost exceeds the faster one by more than 50 ps in **every matched row**.

## Four-attempt search control

As a secondary experiment, compare using four left-side routes on Signed (base, names, order, both) against the four canonical labels Signed, Split, Direct, Binary and a second four-label set Signed, Split, Direct, Fold. Charge the four physical routes in all cases and report one versus four distinct mapping preparations. Choose the smallest typical left period inside each set. Break presentation ties in the order base, names, order, both. Use the program order above for method ties. Evaluate its exact same program and presentation on the right, including unfavorable results. Report the apparent left improvement over canonical Signed, its transfer to the right, and the excess on each side over the best of all twenty method-presentation combinations on that side. This is an after-the-fact evaluation of fixed rules on a complete table. It cannot change the choices made before routing.

## Failure handling

Keep the original ABI, library hash, pin directions, spacing and nominal 20 ns constraint. Count every attempted preparation and layout. Require all register endpoints, successful proofs, no geometry or annotation failures, nonnegative setup and hold at all three corners, no electrical violations after routing, and zero reported routing DRC and antenna counts for an eligible estimate. Require an empty issue list from the registered judgment.qualify audit in addition to the router's eligibility flag. An ideal-stage flag stays in the table. Each full-task headline requires all its methods and treatments to qualify. A missing task withholds the full cohort headline and permits an explicitly labeled complete-case diagnostic only. Never treat a failed route as a slow measurement. A failure before a tool starts may be retried with its reason recorded and frozen scientific inputs unchanged. Preserve post-start failures. Any further calculation after such a failure is a separate diagnostic. Retain negative forecasts, output digests, raw evidence and qualification flags. No submission, measurement or spending is part of this test.
