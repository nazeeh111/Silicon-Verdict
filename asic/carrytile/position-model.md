# Can one position adjustment explain the three paired comparisons?

This secondary analysis was designed **after the three timing jobs completed**. Their high-level status, standard-cell areas, routing checks, hold slack, proof results and the preceding eight-lane experiments were known. We wrote this question before reading out the single-tile score tables. It is an exploratory diagnostic. The [original ranking predictions](plan.md) remain the prospective tests.

A rank reversal can arise from a common cost for occupying one lane. To test that explanation allow a separate unknown additive offset for each layout, an unknown score per program, and one common offset for occupying lane zero. Fit each library corner separately. Use exactly the maximum arithmetic period across 32 bits and both polarities in each of the twelve program occurrences at that corner. Include the instrument in the period. Suppress no outlying bit.

Orient the three pairs as Direct minus Neural, Neural minus Skip 8, and Direct minus Skip 8, even when the earlier member occupies lane one. Write the two oriented differences on each edge as d+ and d−. Their half-sum m cancels a common position cost. Their half-difference r would be the same for all three edges if the model were exact. Also, m on the first two edges would sum to m on the third.

Report the smallest maximum absolute error per program occurrence needed to fit the model, in exact rational femtoseconds. Compare this error to the 25 ps perturbation used for ranking. This is a sensitivity threshold, with no probabilistic or process interpretation. Report all three corners, including any that fit. Describe the program and slot scores that realize the minimum. Also compare a restricted model with no slot term. A common offset for each layout is allowed in both.

## Verification rule

For a candidate position cost s, a per-occurrence tolerance z allows a program difference on edge e within 2z − |r_e − s| of m_e. All three radii must be nonnegative. Their sum must cover |C|, where C is m on the first edge plus m on the second minus m on the third. Thus minimize the maximum of half the largest position residual and the quantity (|C| + Σ|r_e − s|)/6.

Sort the three r values. Let H be half the range, M the midpoint, and L the distance of the median from M. Take s from M toward the median by the smaller of L and the nonnegative part of (|C| − H + L)/4. Beyond either end of this segment neither objective can improve. Along it the two terms are (H + x)/2 and (|C| + 2H + L − x)/6. This covers tied positions, zero spread and a zero cycle. Recover a primal fit and check all twelve residuals. Require a second solution obtained by enumerating vertices from the original oriented inequalities without using this formula.

The model can fail with no change in the winning design. A failed fit cannot identify the mechanism. Synthesis, buffering, route context and clock insertion may all change. No uniqueness or priority claim is made for a minimax regression identity.
