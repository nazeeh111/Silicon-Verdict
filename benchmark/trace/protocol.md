# Does a learned carry construction transfer across technologies?

## Inputs that were already known

We reconstructed the [Trace-RTL arithmetic pilot](README.md), read its published test results and know the candidate definitions. Its network predicts pre-layout Nangate45 cost. The source reports a unique neural win among its non-neural comparisons on 32-bit addition with carry-in. The new observations are iCE40 placement estimates and isolated IHP SG13CMOS5L mapping and routes. We have run or started development checks on widths 20 and 68, both present in the source training roster. Neither is in an evaluation group.

The [separate CPU cut study](../cutmap/plan.md) uses another checkpoint, another generator and different tasks. No board test, fabricated circuit or external ranking is involved. The upstream CPU and carry projects and this evaluation share an owner. This provides no independent replication.

## Population before EDA

Evaluate all 14 public operations. Keep the 11 original decisions for each, including ordinary synthesis, ripple, fixed strides 2, 4 and 8, the source's KS and Brent recipes, its structural heuristic, ridge, random choice and neural ensemble. Keep their original labels even if a generated graph differs from a standard textbook circuit. Add one Codex-assisted hand-coded comparator called Stagger. At each new carry it takes the largest aligned power of two capped at 16 and at the index available. This is a fixed rule, with no separate human expert claim. Compare all distinct programs. Identical RTL bytes share measurements and are restored under each proposing rule in the policy table. Run no additional searches after seeing a route.

The primary transferred case is the upstream 32-bit carry-in win. Ask whether the raw neural proposal still saves cell area versus direct synthesis and strictly beats all fixed non-neural candidates in area in **both** IHP pin orientations, with complete setup and hold checks. Report every other case. This is a test of a prior observation. It does not treat a historical selected maximum as a random draw. We do not run or weaken the packaged Nangate45 admission rule on a different technology.

### Prospective cohort

Fix another 24 tasks with no widths shared with either the training set or the published evaluation. Use the following ordered groups. The plain and controlled operations are modulo $2^n$ on unsigned bit vectors. FIR3 and FIR5 compute $A+3B$ and $A+5B$ modulo $2^n$ for two successive samples. These are two-tap filter kernels with fixed coefficients. For filters, feed the learned addition graph the current sample and a partial product formed by shift and add. The unstructured baseline exposes all three terms to synthesis together. Applying the pilot outside the supported task list is a new use of the learned proposals.

| Operation | Widths |
|---|---|
| Addition | 17, 33, 49, 65 |
| Subtraction | 19, 35, 51, 67 |
| Addition with carry-in | 21, 37, 53, 69 |
| Selectable addition or subtraction | 23, 39, 55, 71 |
| FIR3 | 10, 18, 26, 34 |
| FIR5 | 14, 22, 30, 38 |

Give each task a SHA-256 draw of `sv-trace-2026-1/` followed by the operation code, a hyphen and the decimal width, e.g. `sv-trace-2026-1/fir3-10`. Within each row, take the two smallest digests as the reference arm. This samples the fixed row independently of performance. It cannot represent all real circuits. From the remaining two take one stress case with the larger number of pairwise disagreements before target routing, as defined below. At ties take the lower digest. Keep the unchosen one as a separate remainder. Evaluate all 24 and never pool the reference and adversarial arms as a prevalence estimate.

## Measurement

Use the same source bytes at all stages. Perform a two-state SAT equivalence proof and require failure of a one-bit mutant. Exercise directed carries, alternating values and fixed pseudorandom inputs in both the parallel interface and a serial shift and capture simulation. Prove the registered mapping and each final routed netlist over arbitrary initial states with reset inactive, allowing launch and capture. Keep sources and numerical records, including failures.

In addition to checking the RTL, simulate the generic Yosys gates with uniform one-tick propagation. Count the last tick at which any output changes after each consecutive vector transition. Require all outputs to settle to the independent oracle. Use the largest observed tick count as a simulation proxy. Compare four estimates with lower preferred values.

1. Maximum simulated settling time in ticks.
2. Generic topological depth before technology mapping.
3. Worst required setup period of the mapped ASIC over the three ideal-wire library views.
4. Negative median clock frequency from routing the serial FPGA fixture at seeds 11, 29 and 47.

For the stress draw, count a distinct source pair once if at least one of these estimates strictly prefers each alternative. Record ties and all six pairwise proxy comparisons. These stages cannot use target routing results for new tasks. Publish stress decisions, all task-level predictions, model parameters and exact implementation hashes **before** starting any held-out physical routes.

The ASIC wrapper uses one launch register per input bit and one capture register per output bit, with an additional launch register on controlled operations. Pin orientations mirror the data buses. Footprint is fixed within a width class. Use a 20 ns reference, 100 ps setup and 30 ps hold uncertainty, fixed I/O conditions, identical power and clock recipes, one thread per router, and OpenRCX parasitics. Retain TT, FF and SS libraries on a common RC extraction. Check all endpoint reports against the expected widths and signed margins. Keep antenna, electrical limits, signal annotation and detailed-router markers. An isolated comparison block has no shuttle signoff status.

## Primary selector experiment

For each program let $A$ be placed cell area from the LEF sizes, including wrapper registers and buffers. Let $T$ be the largest setup period over three views. The cost $C$ is the larger of $A T$ on the two orientations. Always form each product on the same layout. Use ideal mapped cell area and worst ideal period to define the pre-route product $P$. The primary learnable error is $C/C_d-P/P_d$, where subscript $d$ denotes direct synthesis on the same task.

Use the prior 14 tasks as the calibration set. Give each task equal total weight and each of its unique programs equal weight within that task. Regress the error on four relative features with no intercept. Use mapped area, mapped worst period, generic depth and inverse median FPGA frequency, each divided by the direct value and shifted down by one. Round these four features and the residual target to the nearest millionth with ties to even. Fit ridge regression with exact arithmetic. Minimize the mean per-task squared loss plus the penalty times squared coefficient norm. Candidate penalties in tie preference order are infinite (no correction), 1, 1/16, 1/256 and 1/4096. Hold out all operations of one width together. Choose by the lowest mean leave-width-out relative decision loss over the 14 tasks. Refit that choice to all 14. Score future candidates by $P/P_d$ plus predicted error. Break equal scores by the frozen method order. No authoritative physical label may come from these models.

The prospective primary comparison is mean fractional regret $C_{chosen}/\min C-1$ on the twelve reference tasks, fitted versus uncorrected product. Also compare every fixed policy, the fastest FPGA, simulation and ideal-timing choices, and all other arms. Report paired changes, ties, wins, worst case and an uncertainty analysis that keeps each task intact. This is a fixed benchmark. Sampling labels, orientations, implementation copies and simulation seeds do not create independent process samples. If availability changes or the original objective is unsupported, report that outcome explicitly.

## Exclusions

A primary numerical decision requires a complete set of proofs, simulation, mappings and both sets of re-read reports. Preserve electrical flags and include numerical comparisons in a separate diagnostic when a complete design has a flagged route. A stricter engineering interpretation requires no detailed-router or antenna marker, complete signal annotation, no missing timing checks beyond the named supply ports, no electrical limit violation, nonnegative hold and a positive required period within 20 ns for every view. If a tool or data failure prevents fitting the stated model, do not fit a different subset as if it were the same experiment. Preserve unsuccessful runs. Retry an infrastructure interruption on the same inputs. Document any necessary engineering correction and its scope before collecting affected outcomes.
