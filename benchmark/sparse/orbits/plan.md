# Can a truth-table weighting rule transfer beyond addition?

[Prior observation](https://github.com/nazeeh111/Silicon-Verdict/tree/1d825c4158e1e557ecf18c05d2ec32fb492b840e/audit/sparse/records) · [Arithmetic protocol](../plan.md) · [Diagnostic](../diagnosis.md)

This is a new search experiment. Before defining it, we observed that a trained sparse policy missed all eight phase variants of a three-input full adder. Reweighting the rows rescued all eight, even with only one variable weighted. The model, cost and truth rows of this development example are known. No test search for this experiment has run. Neither disjointness from model training nor statistical independence of the test cases is established.

## Test set

Use every class of pairs of nonconstant Boolean functions on three inputs, excluding output literals, equal or complementary outputs and pairs jointly independent of any input. Identify pairs up to a **common** permutation and negation of the three inputs, independent output inversion and exchange of outputs. Remove the full-adder class, including every phase variant and output order. Give each remaining class one vote. This exhausts these classes, not every way to present a class and not the population of real circuits.

Bit r of an eight-bit integer is the output on assignment r, with input 0 least significant. Normalize each output v by taking the lesser of v and 255−v. Within a pair sort the two normalized codes. The least pair over all input transformations names the class. For each class draw one presentation from its sorted list of distinct normalized pairs by indexing with the first 16 bytes of SHA-256 of ASCII `sv-orbits-v1|a|b` (decimal class name), interpreted big-endian modulo the list length. Use bits 0 and 1 of byte 16 (zero-based) for output inversion and bit 2 for exchange. Record the entire frame before testing. This reproducible draw cannot identify an average over all presentations. No rerolls.

## Frozen intervention and controls

Do not supply any extra signals. All eight assignments appear at least once. The output remains exact for each occurrence. The primary experimental input writes rows 0 through 7 in order, making three copies of each assignment with input 0 equal to zero and one copy when input 0 equals one. This was the smallest imbalance tried in the adder diagnostic. The matched control writes each row twice. Both have 16 rows. The weight is part of the solver input only.

Use the [same pinned model](../upstream/release.json) on CPU and upstream `shrink.reduce_batch` with three live signals, bound and limit 10, beam 12, seed 829, policy 1, extra 1, bonus 0.55. Batch eight classes in increasing class order with a final short batch if needed. Run sparse, dense scratch, shifted routing and nonlearned compatibility search on both 16-row forms. Also run the sparse policy on the original eight rows with beam 12 and 24, and on the opposite imbalance (one copy for zero and three for one) with beam 12. Keep every program in upstream order, the first for scoring, every miss, all calls and expert visits. Prove each returned program on all eight original assignments and check it against its expanded specification. Record failures and any repairs, without relaxing the rules for a difficult case.

## Decision

Compare **sparse weighted versus sparse uniform**, beam 12, in the first valid execution. The primary outcome is the difference in number of classes with a first program attaining the true minimum cost. Report gains, losses, both and neither. A miss fails this test. Compute exact target costs independently of inference, with signed AND cost 10, XOR cost 17, free fanout and inversion, and no search-depth limit. Prove matching lower and upper bounds and expose a witness for every class. If a minimum is unproved, report the uncertainty and no complete primary score.

Also report solved counts, first costs on common successes, paired changes in the other searches, and total evaluated states. As a secondary strategy keep the cheaper of the ordinary 8-row sparse result and the weighted result at beam 12. Prefer ordinary on ties. Compare with ordinary plus uniform, and ordinary alone at beam 24. Report fallback frequency and costs. Two searches of equal beam need not visit the same number of states. Mixing results may help through diversity alone. No method adapts to the test outcomes.

No physical metric is collected here. Neither search cost nor a change in coverage establishes a gain in silicon. A failed transfer is an admissible and useful outcome. Any subsequent training or selection using these records requires a different test set.
