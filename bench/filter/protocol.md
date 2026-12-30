# Can an incorrect prediction still save routing work?

Freeze before generating the routing results in this experiment. The [pairwise planner](../next_test/) counts comparisons. A router returns a number and costs a tool invocation. This separate test asks which **actual jobs** one could skip while guaranteeing the chosen design on a finite set of router seeds. It uses no fabricated data, board measurements or timing distribution for a future chip. The unit of effort is one successful placement and routing invocation, with no assumption that two jobs take equal wall time. Record runtime separately if available. All jobs are executed for scoring, even those a strategy would omit.

## New function and controls

Use the antisymmetric four-tap filter

$$y=a(x_0-x_3)+b(x_1-x_2).$$

Inputs are unsigned five-bit samples. A signed twelve-bit output is sufficient because $31(31+29)<2048$. Include four algebraic variants at every coefficient pair, ordered as below.

1. **Direct** uses four ordinary constant products, two positive and two negative. Let Yosys optimize the expression.
2. **Fold** uses two differences $u=x_0-x_3$ and $v=x_1-x_2$ followed by two products. This is a conventional expert baseline.
3. **Delta** uses $a(u+v)+(b-a)v$.
4. **Butterfly** uses $((a+b)/2)(u+v)+((b-a)/2)(v-u)$.

I use the two rewrites proposed by the coding assistant in this session as distinctive alternatives alongside the conventional designs. They use elementary identities. There is no claim of algorithmic priority or a causal effect of model identity. Keep every result, including ties and identical mappings. No manual netlist edits or design-specific synthesis settings. Require correctness of the combinational result across all $2^{20}$ inputs and a separate simulation of the registered serial wrapper. Any unproved or failed case disqualifies the complete claim until resolved. Preserve the issue and disclose any implementation corrections.

Use a twenty-bit input shift register, a bank capturing all twelve result bits and a registered parity output as the common harness. Take the CLK, RX and TX pins from [the existing iCEBreaker constraint file](../../fpga/icebreaker.pcf). This is a computational implementation test. Parity does not certify the result. The exhaustive internal check is necessary. No programming or hardware operation.

## Split and chronology

Sort all $3\le a<b\le31$ odd pairs by the ascending SHA-256 of `sv-filter-v1|a|b` in ASCII decimal, without a newline. The first six are development tasks. Use the next eight as the untouched reference set. Freeze four additional challenge tasks from the next eight using **only** disagreement between the three rankings by mapped LUT count, mapped carry count and unweighted combinational depth. Score each of the six unordered implementation pairs once if at least one proxy ranks it strictly each way. Select largest scores first, then earlier draw order. Do not pool these challenge tasks into the reference sample. If a task cannot be measured, report it by name and do not redraw it.

Use Yosys `synth_ice40` with the standard logic flow and no DSP request. Use nextpnr-ice40 UP5K SG48 with fixed pinout, frequency request 12 MHz and seeds **17, 53, 97**, single-threaded. The objective for each variant is the greatest reported required period among the three seeds, including harness paths. Derive period in ps as $10^6/f$ from the exact textual achieved MHz in the JSON. This avoids re-rounding. Compare exact fractions. Validate the actual critical-path classification using the reports. This tests a statistic of a digital timing model on those three placements. It does not test a measured frequency or a worst case over unobserved placements. Preserve raw report values and mappings for independent checks.

Before inspecting any reference or challenge **routing** result, publish the selected coefficient pairs, generated designs, synthesis receipts, training outcomes, feature values, all predicted priorities and this protocol in a Git commit. The plan and subsequently frozen prediction commits must both precede that step. Raw validation outputs may cover all functional inputs before the split. No use of held routing results for fitting, tuning or deciding which scores to show.

## Predictions

Use the mapped netlist of the whole wrapped design. Count SB_LUT4 and SB_CARRY cells. Define depth as the longest combinational path in cells from a source register, input or constant to a register input, ignoring route delays. Freeze an untrained order by ascending depth and a second by ascending LUT count. Break ties in original implementation order. Also retain Direct-first and Fold-first as conventional controls. Each of these starts seeds in declaration order.

Fit a residual correction on the six development tasks only. For each implementation relative to Direct at the same coefficients, use the log ratios of $1+$depth, $1+$LUTs and $1+$carries, and three indicator variables for the non-Direct implementations. Regress the log ratio of the objective periods **minus the log depth ratio** on these six variables by squared loss with unit ridge penalty, no intercept and no standardization. Add the fitted correction back to the log depth ratio to rank options. For each implementation try seeds by descending mean ratio to its own three-seed objective across the six development tasks. Tie-break by declared order. This ordering is a scheduling proposal only. Include a version with the corrected design order and the original seed order to separate the two decisions.

## Certifying rule and evaluation

Test both **zero excess** and **20,100 ppm excess**. With a permitted ratio $q$, evaluate the first design on all seeds, maintaining the best fully evaluated design with objective $U$. For each new design in the frozen order, stop buying its jobs as soon as an observed period $d$ satisfies $q d\ge U$. Otherwise finish it and update the incumbent on strict improvement only. A skipped value may be arbitrarily high or low subject only to positivity. The run must record enough information to prove the decision without access to skipped cells.

Independently replay each queried transcript, reject a deleted pivotal observation, and compare against the complete truth table of jobs. Report per task and policy the first-choice loss, selected loss, number of jobs and exact optimality gap to the cheapest *hindsight certificate*. With four designs and three arbitrary positive seed costs, the latter needs at least six jobs. The chosen design needs three readings to bound its maximum and each rival needs at least one to bound its maximum from below. The actual winner's three jobs and one worst job from each rival attain six. A universally valid fixed schedule needs all twelve. Include an adaptive order-free control that repeatedly probes a design of minimum current lower bound, ties in original order, querying seeds in declared order. Stop as soon as some fully measured incumbent is safe. Keep design and seed tie rules deterministic.

For each split show the paired difference in jobs against every control, sign counts, mean and maximum achieved excess, and the effect of omitting each reference task on the mean difference. Check ranking reversals between proxies and route objectives. Give exact finite-sample counts and avoid treating seeds or implementations as independent tasks. No inference of energy, yield, unobserved device transfer, laboratory validation or general prediction improvement is licensed by this study.
