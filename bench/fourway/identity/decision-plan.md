# How many challenges protect the choice?

This is a retrospective experiment on the [known one-tile timing results](../../../asic/fourway/README.md). The [eight-challenge diagnostic](plan.md) and its logical simulations are already known. Identifying every enable line, including the two stuck alternatives, is stronger than choosing a single named method. Here we ask a narrower question about a potential metadata mistake. We have inspected the six published corner rankings before specifying this comparison. We have not yet computed the decision curves. This is a modeling exercise with no physical qualification or independent test set.

## Incoming data and adversary

Use both assignments, all three archived library corners and both radii, 0 and 25 ps per lane. Use all eight registered data endpoints in each lane with the sampling command held. Keep the worst endpoint per lane. The score of a named method is its slower copy. Costs are required periods in integer femtoseconds. Keep all controls separate.

The address scores stay fixed in the file. Only their attribution may be wrong. Compare (a) the two released label maps and (b) all 2,520 assignments with exactly two copies of each of the four labels on eight addresses. Include the released labeling in each set. These alternatives are possible interpretations of a data table. Changing the actual layout could change the delays. We do not model those changes here. Assume external evidence links arithmetic implementations to their effective enable bits. Without it, even perfect functional readback cannot verify the design identity.

Consider the same diagnostic channel as before, one erased mask result and one arbitrary substituted symbol per lane, with separate corruption patterns allowed between lanes. A true attribution is **confusable** if at least one record is compatible with both that attribution and the released one under these bounds. Use only the final held or updated byte per mask. Retain the physical rule against scoring a corrupted recording. These modeled corruptions are sensitivity tests for a choice made on the premise that the declaration could be correct.

## Objective and comparisons

Choose one fixed method before seeing the diagnostic outcomes, for each table and corner. For each alternative attribution take the largest possible difference between the chosen method's perturbed required period and the best perturbed method's period under the same attribution. Maximize over confusable alternatives. Minimize over the chosen method. Ties use Binary, Skew, Direct, Signed in order. Report worst-case loss, the loss of the original Binary forecast and a maximizing alternative. No probabilities or independence assumptions apply.

Count only diagnostic packets. Each includes all original preflight and monitoring overhead. The all-enabled reference is an additional packet. Compare all counts through six challenges under three menus.

* Any four-bit masks with repetition.
* Exactly two active enable bits per challenge with repetition. The total exposure of each method need not match.
* Subsets of the eight already issued challenges, without changing their order. Include all eight as a control.

Search all multisets modulo harmless row permutations and complementation where permitted. Report the shortest common schedule giving zero worst-case loss in all six rows at both radii. For each budget minimize the largest worst-case loss across the rows and radii, then the sum of those twelve losses, then take the lexicographically first representative. Allow method choice to depend on the table and corner. Also report the shortest single-table solutions. Verify optimality independently, including a replay of endpoint grouping and direct counterexamples at insufficient budgets.

Expect that four contrast masks suffice to distinguish the two released layouts and that six balanced masks suffice across arbitrary duplicated label maps. We suspect that even allowing arbitrary masks will not reduce the common six-mask requirement for the latter map set, since the two placements have different winners. Record the actual minimum, including a failed forecast if the guess is wrong. If ties in the underlying timing scores defeat zero loss, retain the best nonzero value. A shorter diagnostic of the label choice cannot replace the original full check for stuck enable lines, missing replicas, unstable scans, controls, or a device substitution.
