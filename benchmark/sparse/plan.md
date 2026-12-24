# Does the choice of expert survive arithmetic integration?

This protocol precedes our first inference from [Trace-RTL-1B, sparse v1](https://github.com/nazeeh111/Trace-RTL-1B/tree/20b727fbd486f38e4f83fda099e807757b1dd951/forge/SPARSE.md). We have seen its published examples and limitations and results of earlier, different models. The pinned checkpoint contains 1,000,503,121 neural parameters. A decision activates 1,287,121. The model proposes Boolean instructions inside a search. Training overlap with these functions is unknown. No claim of new arithmetic primitives or independent training holdout follows from this experiment.

## Finite population

Use all four counts `p = 0,1,2,3` of partial products and all eight phase masks `m = 0,…,7` in increasing order. Consume `3+p` independent bits in order, starting at signal zero. Each of the first p terms consumes two bits and ANDs them. Each remaining term consumes one bit. XOR term j with bit j of m. Request the low and high bits of the sum of these three bits, exactly, on every row. The case p = 0 is a full adder with phase choices. Products and inverted products model columns encountered in arithmetic reduction. The 32 tasks are a census of this grammar with just four structural families and strongly related polarities. Do not extrapolate counts to arbitrary DSP programs.

Compare four uses of upstream `shrink.reduce_batch`. Use normal `Policy`, `off` (dense scratch network), `shuffle` (route increased by 405 modulo 1,216) and `contract` (the nonlearned compatibility heuristic). Call these `sparse`, `dense`, `shift` and `contract`. Use CPU float32 evaluation with one thread, the original quantized residual files expanded by the loader, no second quantization, default scale and cache size 12. For each method call once per p with all eight masks in order, beam 12, seed 829, policy 1, extra 1, default bonus 0.55 and both per-task bound and iteration limit 7+p. The beam fixes the search rule, not the number of decisions or the compute cost. Record every returned program in order, visits and failures. Check the truth table independently and keep the **first** returned program. An empty list is a miss. An invalid solution, identity mismatch or software failure stops admission and requires a documented repair.

The primary generation contrast is the count solved by sparse alone versus dense alone within each family. Repeat against shift and contract. On common successes compare upstream charge (17 per XOR and 10 per signed AND, inversions free) and count equal programs, including ties. Report all 32 tasks per method, including misses, separately from paired results conditional on both succeeding. A second clean inference checks reproducibility. Preserve both results in case of drift and use the first valid run.

## Whole-word comparison

Repeat each selected program on **eight** independent columns of the same phase. Use a common final adder of the zero-extended low word and the high word shifted left by one. The result is the ten-bit sum of three unsigned bytes. Each input is an independent byte. Product means bitwise AND and phase means complement at width eight. Include these four controls on the same inputs.

* `direct` uses a widened three-term sum.
* `generate` uses propagate a XOR b, with carry (a AND b) OR (propagate AND c).
* `majority` uses the OR of all pairwise products.
* `split` uses (b AND c) XOR (a AND (b XOR c)) with sum a XOR (b XOR c). This session proposed the mapping as a fourth control using a familiar disjoint decomposition.

Use the same final adder for the last three. Prove against the mathematical sum before and after mapping and after routing. Include independent test vectors and negative controls. Identify duplicate programs and mapped circuits. Physically share a run only for byte-identical inputs to the corresponding deterministic tools. Preserve all labels when counting decisions.

## Choices to freeze before placement

Register all input bits and result bits in the same IHP SG13 CMOS5L cell fixture. Within a task use identical pins, constraints, floorplan and tool versions for all labels. Measure unit transport delay under a fixed set of input changes, then ideal typical setup requirement S from technology mapping with a 20 ns clock, 100 ps setup and 30 ps hold uncertainty. Report area separately. Fix stimuli, job list, constraints and tool recipe before screening. Save hashes, results, ties, failures and decisions before placing any design. Select the smallest S among the four controls, then repeat with sparse added. Prefer the controls on a tie, then ascending ASCII label. A search miss adds no option. Also choose among all valid methods using S and, separately, unit delay, with the same tie rule.

For each task sort unordered available label pairs by SHA-256 of ASCII `p|m|label1|label2` with decimal numbers and ascending labels. Draw the first three as a reference. From the rest take up to three with a strictly opposite ordering of unit delay and S, preferring the largest absolute log ratio of the two label ratios (compare rationally by folding around one), then the original hash. Keep shortfalls. Report this deliberately enriched subset separately and provide the entire pair census.

## Physical-design endpoint

Run opposite pin assignments for all qualifying implementations. Use detailed routing, nominal extracted RC and typical, slow and fast cell libraries. Require correct behavior, complete endpoint coverage and signal parasitics, clean route and antenna checks, passing electrical limits and setup and hold in all three views. Report every exclusion. Take T as the larger typical setup requirement of the two layouts. Repeat comparisons separately by side and cell view. Preserve exact ties and separately require gaps over 50 ps for an analysis with ±25 ps uncertainty per candidate. This tolerance is an assumption, without a probability interpretation.

The primary integration contrast per task is T of the conventional choice minus T of the choice with sparse available, in ps. A positive value favors adding sparse. Report unchanged choices, gains, losses and unresolved cases by p. A missing required result prevents that contrast. For each selection report 100 × (chosen T / best T − 1), using lower bounds if a known choice competes with unknown targets. Count pairwise reversals, preserved orders, ties and unresolved comparisons. Keep conventional versus sparse opportunity, standalone method ranking and expert ablations distinct. These results are software estimates. They cannot establish a manufactured speedup, model superiority or a reversal rate over independent chips.
