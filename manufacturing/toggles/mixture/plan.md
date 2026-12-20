# How many extra launches can change a fixed layout choice?

This is a follow-up sensitivity experiment on the [two translations](../shift/) and [matched edge bounds](../shared/). Their results are known. In particular West wins both complete uniform workloads under one percent common fractional errors. Its separate-error limits at uniform weights are about 76 and 52 parts per million. We have not evaluated the combined perturbation or launch-repetition thresholds. These are predictions about saved models only.

## Question before the calculation

Use both Mixed and Swapped, each with the same 65,536 distinct launches as before. Start with one occurrence of every launch. Allow an arbitrary multiset of up to $k$ extra launches from this same list. Each launch is an isolated transition with the registered mask and initial state. Repetition replays that launch from its prescribed initial state. No claim covers a free-running sequence of words.

Choose either West or East once per assignment. Minimize the **sum** of the full quadratic scores over the resulting workload. Keep the nominal choice West. For each condition find the largest certified $k$ retaining a strict West win for every allowed workload, and a small $k$ admitting a strict East win with a specified workload and a single fixed perturbation. Report both endpoints and any undecided integers between. Separate nominal load, common error alone, differential error alone and both together. Report the number of extra launches and their fraction of the resulting workload. A tie is insufficient for either strict claim.

For a projected edge $e$ in layout $j$, use the weight $c_{je}(1+u_e)(1+v_{je})$. Use the same keys and zero convention as the shared analysis. Allow independent choices within $|u_e|\le r$, $|v_{je}|\le d$. Fix both vectors for the entire workload. Evaluate all combinations of $r$ in 0, 1,000 and 10,000 ppm and $d$ in 0, 25, 50, 75 and 100 ppm. No probabilities or process error distribution are assumed. The units describe separate fractional radii on two multipliers. A 25 ppm differential radius lets one layout move up by 25 ppm and the other down by 25 ppm.

**Forecast.** At one percent common error and 25 ppm differential error, West will retain its strict win in both assignments through 16,384 extra launches, or 20 percent of the final workload. One inconclusive assignment counts against this forecast. Also test the prediction that a single word repeated at most 262,144 times can reverse each nominal choice with zero error. Count both tests separately. No held-out circuit or new physical validation is implied.

## What must be true of the computation?

1. At any fixed perturbation, the sum is linear in the launch multiplicities. A worst multiset uses one launch for every extra occurrence, or none. Test the initial workload and the repeated alternatives. This also covers fractional mixtures with the same mass budget. It does not permit changing the error vector between occurrences.
2. By monotonicity and positive homogeneity, for every fixed common vector the worst differential multipliers are $1-d$ everywhere on East and $1+d$ everywhere on West. These are attainable simultaneously. For zero common error use score intervals alone. Cross-check uniform limits with the published separate results.
3. Write $m=(1-d)S_E-(1+d)S_W$ for the nominal margin after these two multipliers. Let $g_{je}$ be the nominal weighted squared drop on the edge. Sum scores and drops over the workload **before** taking the norm $D=\sum_e|(1-d)g_{Ee}-(1+d)g_{We}|$. Matching components identical in both projections can have a nonzero contribution for positive $d$. Include that contribution. Check that the bound at $d=0$ agrees with the registered support. Retain a conservative screen using the triangle inequality to discard launches that cannot be limiting.
4. From the [anchored-network argument](../shared/plan.md) the worst margin lies between
   $$
   m-rD-\frac{r^2}{1-r}(1-d)T_E,\qquad
   m-rD+\frac{r^2}{1-r}(1+d)T_W,
   $$
   where $T_j$ sums the scores involving floating vertices in the nonidentical components. On identical components the residual in this margin is nonnegative. For the adverse witness set the common factor to its maximum uniformly across those components. Their voltages then do not change. On retained edges use the sign opposite to the aggregate gradient. When an interval straddles zero, a zero perturbation with zero support credit is permitted. Preserve the witness or a deterministic reconstruction with a digest.
5. Count all 65,536 possibilities in both assignments. Give denominators and input identities. Use directed bounds and integer comparisons. A separate reader must check the population, both boundary claims and the model controls. Include a tiny exact example testing simultaneous versus per-launch perturbations, a differential perturbation on identical edges, changes to the selected launch and a broken receipt. Never label an open integer as optimal.

These are capacitance scores conditional on the signed simultaneous-step model. They do not establish a physical energy ranking, transistor delay, process distribution, optimal chip or permission to submit.
