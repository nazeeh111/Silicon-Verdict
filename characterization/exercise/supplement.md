# A supplementary stimulus design problem

The original 383 ordered pairs, feasibility results and static winners are public. This experiment uses them as development data. It cannot change the original comparison or authorize a test. Freeze the following objectives before searching for a smaller addition.

## What is worth exercising?

Use the held-command experiment. Keep the exact worst reported setup pin chain of each competing lane, corner and layout. The four-tile delay-mapped layout with an electrical violation stays out. Of the remaining limiting paths, target every one that satisfies the all-pairs stable-side condition and lacks a witness in the original 383 pairs. Count across copies and corners. The same physical input can serve more than one claim. The cost is the number of extra ordered operand pairs in a **common** schedule. There is no measurement of financial savings or device time.

Minimize that cost under two constraints, reported separately.

* Permit arbitrary changes to the two operand bytes. Each trial loads an old word, a new word, and the same broadcast commands as the held experiment. All four bytes range over 0 through 255.
* Require exactly one changing launch bit. This restricted version is simpler to interpret. The objective still counts complete pairs.

Keep all original trials unchanged. Require a concrete covering assignment and replay credited claims through the uncut netlist with controls, count, internal signals and external readback. Check infeasibility one below a claimed optimum using two independent SMT engines or give a combinatorial lower bound verified from the original masks. Report a gap if unresolved. Preserve a disjointness witness when possible. Do not infer impossibility of a physical effect from absence of a settled witness.

## A secondary question about ranking

The extra gate in the [path protocol](protocol.md) requires every maximum to be exercisable. A weaker, distinct question is whether the order **within a table of path scores** can be identified without exercising all maxima. Define a lower score per lane as the greatest required period among its eight reported endpoint paths that have a stable-side witness. Define the upper score as the greatest required period over its entire reported set. With no witnessed endpoint the lower score is absent. Keep the slower lane's lower score strictly above the faster lane's upper score by more than 50 ps, and require both lower scores to exceed the control maximum by more than 50 ps. Require both copies, all three corners, the original direction, electrical eligibility and prior static qualification at 25 ps. Compute this separately with only the original workload and with all certified endpoints. Preserve the original stricter test. These are bounds on a finite score statistic only. A modeled delay through a feasible path is not a lower bound on a physical failing period.
