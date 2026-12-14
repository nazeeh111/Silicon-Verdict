# How many two-edge acquisitions cover the routed product positions?

The [gate experiment](../product/README.md) chose the smallest starting word at each usable position. Those 548 cases are known, as are the full bit counts. This follow-up is a deterministic engineering optimization on a public design. It has no independent performance outcome. Keep the original timing selections, predictions and [first-witness menu](../../bench/panels/catalog.json) intact.

## Objective and controls

Minimize distinct acquisitions per period, repeat, environment and chip. An acquisition supplies two 16-bit words U and V and one common mask F(U) XOR V, with F the product of the low and high byte. The first clock produces V. The second produces V XOR F(U) XOR F(V). Use exactly one launch bit, so V is fixed by U and the chosen bit. Read all six result words. Treat the six replicas as one coupled experiment. No claim of independent samples across outputs is permitted.

A primary requirement consists of one launch bit, one result bit and one of the three method pairs. It is feasible when a common U makes that result bit change along a structurally stable path in both copies of both programs under the unmodified routed gate graph. Use the existing strict off-path condition, including polarity, with no Boolean relaxation. Recompute all 16 × 65,536 commands from those gates. Demand exact agreement between a traversal from each result and a separate propagation from the launched input. Preserve every feasible requirement.

For an additional directed suite, distinguish the direction of the launched input and the direction of the result transition from V to the second state. Require each feasible combination. Report the number of infeasible combinations. Never count an infeasible direction as coverage. Compare separate-first, identical-command deduplication, deterministic greedy cover and an exact minimum for each objective. Greedy selects the largest number of unmet requirements per remaining command, breaking ties by smallest U within a launch group. The first-only schedule preserves the registered stimuli. The optimized schedules may change the path through a gate or its polarity.

## Evidence

Set cover is established in test compaction, for example [Flores, Neto and Marques Silva, 1999](https://doi.org/10.1109/GLSV.1999.757365). Here, distinct launch bits split the cover into independent subproblems. The directed case splits again by launch direction. Retain the full incidence relation in a compact, byte-addressable representation. Publish an upper bound using explicit U values, and independently check a lower bound from incompatible requirements or a complete infeasibility certificate. Report a bound if the proof does not close. Do not infer a minimum from the searcher's exit status.

Exercise the emitted acquisitions on the actual routed logic with settled-value gate, bus and negative controls. Coverage is conditional on the registered timing-independent predicates. Timing, electrical headroom, pulse delivery and die measurements require their own checks. Do not count a newly exercised position as an observation of an earlier frozen path. A reduction in commanded bursts does not by itself establish reduced wall time, energy, price or a faster implementation.
