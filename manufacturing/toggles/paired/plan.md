# When can shared terms be removed before a solve?

This is an analysis **after** the [original outcomes](https://github.com/nazeeh111/Silicon-Verdict/commit/60706306f733bf60500f0d499fa8c9b3642cb525). It cannot rescue a failed forecast. All labels are known. We counted connected groups before this plan. There are 124 nontrivial groups on each primary layout, of which 107 to 114 have identical coefficients in a given pair. The exchanged layouts have 136 such groups, 120 identical. We also know the relative perturbation that erases the fitted rule's only error. We have not evaluated the paired screens or the distribution of those perturbations.

## Scope and score

Keep the [original network projections and all input words](../plan.md). Compare all three primary pairs and the exchanged pair. For each pair report the number of changing words with a certified sign, any mistakes and abstentions. Keep the 256 motionless controls separate. Declare one layout optimal only when it strictly beats **every** other one. Preserve unresolved words, overlapping bounds and ties. The threshold to revisit is a majority of the 65,280 changing words. The new method is a deterministic post-study calculation. There is no new learning split or physical evidence.

Write the internal block as $A=D+K$. Here $K$ is the mutual-edge Laplacian, $D$ is diagonal with the summed weight from each floating vertex to externally fixed voltages, and $B$ gives its weights to the active terminals. Check that $D>0$ and the two layouts have identical labels, pin ordering and $K$. All calculations below are specific to that situation. Let

$$ H=D^{-1}B,\quad F=KH,\quad W=A^{-1}F. $$

For signed terminal changes $x$, $Hx$ is the voltage after removing mutual edges. The optimum in the original problem is $(H-W)x$. Since the excess over the minimum is the quadratic norm of the voltage error, the full score is $S=U-x^\top F^\top W x$, with $U$ as registered. Compare the following in order.

1. Use the published separate lower and upper bounds as the reference. For a paired bound, remove every identical component of the residual $S-L$ from the comparison. No component has a negative residual. Unmatched components contribute between zero and their share of $U-L$.
2. For non-identical components, enclose columns of $W$ without inversion. On each component every entry of $A^{-1}f$ lies between the minimum and maximum of $D^{-1} f$. Also use $W=H-A^{-1}DH$. Intersect the two initial enclosures and perform 0, 1, 2 and 4 simultaneous Jacobi updates, intersecting at every iteration. Bound the difference between the two corrections $F^\top W$ by interval arithmetic. Intersect decisions with the first screen.
3. Also use the paired identity below for quadratic forms, with $\Delta$ meaning first minus second. Intersect that enclosure with the preceding ones. Count how many **additional** strict signs and winners it proves. If it adds none, report zero.

$$
x^\top \Delta(F^\top W)x =
x^\top \big((\Delta F)^\top(W_1+W_2)-W_1^\top(\Delta D)W_2\big)x .
$$

4. As a strong comparator, solve the **changed** components exactly with dense rational arithmetic and leave the common ones out. Check the projected forms and every resulting order against the original full scores, independently of the new certificates. Count all components including singleton stars and separate out the ones needing a coupled solve. Report coefficient counts for repeated queries. Structural counts do not establish a speedup.

Use rational coefficients and directed integer rounding on signed monomials. Verify both product signs, strict inequalities, overflow limits, exact identity cases and the response to corruptions. Compare each surviving interval to an independently derived exact reduced form at coefficient level or a separate exact per-word solve. Do not use a full-score value to decide a cheap screen.

## Sensitivity beyond arithmetic

In a second calculation perturb every printed capacitor independently by a factor in $[1-\rho,1+\rho]$, with $0\le\rho<1$, fixed graph and fixed terminal changes. This is a deterministic stress model. Neither process variation nor rounding of the extraction is calibrated by this choice. Report the smallest, 5th percentile and median radius of loss of a unique optimum among changing words using nearest ranks. Evaluate strict robustness at 0.001, 0.01, 0.1, 1, 10, 100, 1,000 and 10,000 parts per million. Enclose any unresolved threshold count. Also check the chosen fixed fill for the complete uniform distribution. A shared factor on all candidates could never reverse a strict ordering. Opposite coherent scalings across candidates are allowed in this stress test.

The new screens may help identify inputs at which to compare extraction models. They do not resolve layout integration, fill legality, absolute accuracy or laboratory access. A correct word-specific winner does not permit changing a physical layout per clock cycle.
