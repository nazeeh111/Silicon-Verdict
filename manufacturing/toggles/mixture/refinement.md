# Locate the integer turnover after the registered screen

The [original 30 comparisons](counts.md) and their eleven undecided ranges are known. The respective counts of [retained directions](reader.py) for those ranges are all one. We will try to classify every intervening integer with the same layouts, weights, perturbation box, common vector held fixed throughout a sweep, and strict endpoint convention. This is a post hoc proof refinement on known data. It does not change either forecast. An unresolved sign remains open.

## Fixed conditions and inputs

Read the first [Mixed](mixed.json) and [Swapped](swapped.json) certificates in `651c07d076efff9502c9922236a11ee5f348ce28`. For each row with an open integer require a positive uniform lower bound and exactly one launch in the retained list. Independently check that every other launch is strictly safe through the previous reversing count using the original sufficient inequalities. Work only inside that bracket. An integer adversary exists if a single fixed perturbation produces a strictly negative total East-minus-West margin at that many repeats of the remaining word. Require a strictly positive lower bound at the preceding integer for exact identification. Include a zero or ambiguous interval in the gap.

For a component, replace the 65,536-dimensional voltage vectors with coefficient columns acting on terminal Gram matrix $H=\sum_w x_w x_w^\top+k x_* x_*^\top$. Here $x_w$ is the signed terminal change for one registered launch. This is an exact sufficient statistic for every squared drop, including cross-terms. Recompute both nominal scores for the retained components from the pinned weights and states. Match the previous certificates before relying on a perturbed score.

## Variable edges

The box factors across disconnected groups of floating vertices. Shared terminals are clamped to fixed launch voltages, so summing component minima does not relax any shared variable. Treat identical components by uniform scaling at $+r$ and purely fixed edges by the sign of their aggregate difference. Retain second-order effects on every other component.

Consider a face on which some common multipliers are already fixed. At a feasible reference $v$ on that face, solve the anchored equations for each layout. Write $a_e=(1-d)c_{Ee}$ and $b_e=(1+d)c_{We}$, $q_e=a_e-b_e$, $J_e=a_e\|z_{Ee}\|^2-b_e\|z_{We}\|^2$ and $\alpha_e=a_e z_{Ee}-b_e z_{We}$ in the weighted terminal norm. For each remaining $u$ bound the changes $x_e$ in East drops and $y_e$ in West drops relative to East's changes. That is, $z'_E=z_E+x$ and $z'_W=z_W+x+y$.

Use the anchored maximum principle on the East change equation with edge forcing at most $a_e |u_e-v_e|\,\|z_{Ee}\|$. The West relative equation has edge forcing at most $|u_e-v_e|\,\|\alpha_e\|+|q_e|(1+u_e)\|x_e\|$. Sum incident bounds, divide using lower anchors and tighten row by row. Use the same inputs for all launches. Choose directed arithmetic and save enough data for an independent check.

Bound the derivative of the minimized difference with respect to each free $u_e$. It equals $a_e\|z_{Ee}+x_e\|^2-b_e\|z_{We}+x_e+y_e\|^2$. If its sign holds throughout the current face, fix that variable at its minimizing endpoint. The face still contains a minimizer. Iterate. Use the displacement and derivative bounds to enclose any remaining variation, with subdivision if needed. Re-evaluating a specific feasible corner gives an upper witness, never by itself a lower certificate. For a lower estimate, using the East displacement as a trial displacement on West also yields the valid expression

$$
 \sum_e \left[(1+u_e)J_e+2(u_e-v_e)\langle\alpha_e,x_e\rangle+(1+u_e)q_e\|x_e\|^2\right].
$$

This uses stationarity of both reference solutions. The same inferred direction must be feasible at every launch in the workload. The fixed endpoints may differ between model conditions. No measurement of manufactured silicon, a particular activity distribution or actual error correlations is inferred.
