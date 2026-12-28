# Does a clock schedule survive a change of timing query?

## Scope and known results

This is a retrospective study using the E matched layouts at the 82% placement request. The [one-direction selector pretest](../../selector.md), its [registered grid analysis](../), the [two-direction OpenSTA tables](../../../../asic/carrytile/bypass/records/directions/), and [pin checks](../../../../asic/carrytile/bypass/pin-results.md) are known. Nothing here is a held-out layout, a measured operating limit or a change to the primary readback protocol. Keep every device decision on **HOLD**.

Freeze the following comparisons before scoring the transferred grids. The original analysis of 396 cases had 41 ranked pairs and 288 without a pair. At the 25 ps illustration it needed 36 distinct settings for two separating levels on 33 cases, or 18 for one level on the same cases. Its 20-setting grid admitted 35 cases. Blanking the unranked cases can change the answer to an input-weighted question.

## Freeze the inputs

Use revision [f441344c](https://github.com/nazeeh111/Silicon-Verdict/tree/f441344c2dc3dfd6150480e62851f9c7ffa2c3b1). Preserve all selected targets, selectors, original operand triples, pretest and layout identities. Bind the exact source tables.

| Object | SHA-256 |
|---|---|
| Original grid record | `256cfefc02ec60dc2df002824da19c221617088a51c243c86349797828f827d9` |
| Population classes, one reported direction | `244fcc81f1d00a0a7fef13497e452246c444d64b4ddec4a97e7bcf7cb4492361` |
| Population classes, both reported directions | `828c137e56e43c62608edc5ca77bda1f520b146a828514e9632618b515fc7d07` |
| Both-direction slots, uncompressed | `b3479999fc9d973020a91026cb5386c00d87e8a930ea12739484df5bb2ad2327` |

1. On the two matched physical assignments and three library corners keep the prior two targeted and first 64 unfiltered triples in each. Do not replace targets after changing the query. Recalculate the eligible maximum arithmetic period in each lane, using the direction implied by the two integer sums. For a tie take the larger output index. The selected write must differ from the stored word Q. Keep hidden, absent and within-margin results separate. Retain the 50 ps strict ranking margin. Count changes of selected bits, loss and gain of ranked cases and sign changes on cases ranked both ways, separately for targets and references. Check how many new nominations remain compatible with the programmed bypass mask. A different polarity requires a changed pretest. The scoring endpoint is zero-mask addition only.
2. On the 18-, 20- and 36-setting grids above, compare the original and new number of covered ranked cases under the corresponding one-, one- and two-level requirements. Report separately how many of the previously covered cases survive, with and without an unchanged sign. Distinguish losses from gains elsewhere. Also compute the minimum for the individually feasible new cases under each rule or establish joint incompatibility. Use the earlier checker. No tuning or dropping difficult cases.
3. Separately use the full uniform population of the two 32-bit operands and initial carry, 2^65 triples per configuration. The 66 carry classes are disjoint. Keep the class count, joint exposure, predicted order and timing windows. A class with d distinct nominated bits exposes its pair on a fraction 2^(−d) of its inputs. Missing or invisible endpoints, and signed gaps within ±50 ps, earn zero. This distribution is a benchmark, with no proposed relation to real workload frequency.

## The fixed-budget problem

First consider the original query, then both directions. For each query compare two sufficient rules using the [fixed integer timing model](../plan.md). Set g = 25 ps request tolerance, a = 25 ps independent static prediction uncertainty per method and zero additional per-lane perturbation. Check g of 5, 50, 100, 250 and 650 ps as sensitivity cases at the same a. Hardware feasibility is outside the optimization. A nonzero variable lane error can invalidate a single shared-period sign.

A nominal integer period t separates a pair under every modeled error when t − g is at least the faster forecast plus a, and t + g is strictly less than the slower forecast minus a. Use at least one such period for simultaneous order under the common threshold model. For the stronger criterion require at least two periods. Across the whole grid require adjacent levels at least 2g + 1 ps apart. Use only positive requests above g. An individual clock or measurement failure still invalidates a pretest according to its original gates.

**Primary metric.** Give each of the six layout and corner combinations equal weight. Maximize the arithmetic mean of the exact fractions of all input triples that are ranked, exposed and covered in their own configuration by the same set of periods. Give each triple at most one unit of credit in each configuration. Preserve the six separate fractions and their minimum. The optimized mean does not bound the worst configuration. Compare counts with the attainable denominator even for individually impossible intervals. Never pool these input weights as die replicates.

* Use four nominal levels for the main comparison. Solve for the best free placement and the best equally spaced placement, allowing any valid integer start and separation. If several optimal free grids exist, use the lexicographically earliest increasing tuple. For uniform schedules prefer smaller spacing then smaller start. Repeat both under both queries, for both rule demands and each listed g. Transfer the original-query schedules unchanged to the expanded query. The primary comparison is the difference in expanded-query objective between the transferred and reoptimized four-setting schedules. Retain contrary results.
* Repeat free placement at two and eight levels for g = 25 ps. Keep redundant settings in the budget. Permit unused levels to lie outside the scored windows. These settings count as paid probes and cannot be used as equipment commands. At four levels the existing 66-case protocol with two repeats, six arms, controls and guards would require 3,970 events per pretest. The full-population calculation itself requires no acquisition.
* Score the new schedules on the original 396 fixed trials as a diagnostic. Do not report a predictive win on a fresh sample. Grid transfer changes a tool query without changing the netlist or route. It is separate from a test for learning across chips.

Supply exact integer objectives, a derivation of the search reductions, independent checks of signs, coverage and optimality, and exhaustive small counterexamples. Report adverse outcomes, dependence on the query and inert commands for replay. No rule changes the HOLD on hardware or provides an estimate of the physical ranking reversal rate.
