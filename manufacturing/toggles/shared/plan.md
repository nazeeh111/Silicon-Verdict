# Can correlated parameter errors cancel in a layout comparison?

This is a follow-up after reading the nominal and independent stress results for Mixed and Swapped. No score for the new shared perturbations has been evaluated. The [original independent box](../paired/plan.md) allows equal capacitors in the two candidates to move in opposite directions. Both shifted assignments lose every one of their 65,536 unique winners by 1,000 ppm in that box. Retain this result. Its adversary may be a poor description of shared extraction error.

## Scope and fixed decisions

Use both west and east projections, corresponding source terminals and floating labels, mutual connections and every signed launch in the [transfer test](../shift/plan.md). Keep the placement fixed. No new layout, solver training, manufacturing distribution or refit of any policy. Require positive anchored diagonals, exact label correspondence and the same floating adjacency. Report a failed check if either comparison is unavailable.

Allow one dimensionless fractional error $u_e$ per unordered terminal pair. In the two layouts, multiply **both** weights with the same projected edge key by $1+u_e$. Match each active-source pair, each source-to-floating pair and each floating pair by endpoints. Represent the remaining shunt to the clamped set as one edge per vertex. An edge absent from one side has weight zero there. This is a specific sensitivity model on projected network elements. It need not describe any manufacturing process. For every $e$, take $|u_e| \le r$ with the same bound, independently across keys. In particular, the two cases of a common factor for all edges and independent errors for every candidate bracket this scenario.

For **each assignment**, predict that the shared certificate below will prove more than 90% of the fixed strict orders at 1,000 ppm. Also predict that at least one input in each admits a witnessed strict reversal at 1%. Evaluate the old grid of 1, 10, 100, 1,000, 10,000, 100,000, 1,000,000 and 10,000,000 ppb. List all denominators and include a distinct unresolved category. A positive lower bound certifies robustness. Strict negative upper bounds on suitably chosen perturbed margins witness reversibility. Ties never certify. An uncertain sign counts against the corresponding claim.

## Enclosure

At the nominal minimizer let $z_e$ be the drop and $g_e=c_e z_e^2$. The score is $S=\sum_e g_e$. If the free-potential changes are $y$, let $B$ map them to edge differences. With $C=\mathrm{diag}(c_e)$ and $U=\mathrm{diag}(u_e)$ the minimum after perturbation is exactly

$$
 S'=S+\sum_e u_e g_e-R,\qquad
 R=b^\top[B^\top C(I+U) B]^{-1} b,\qquad b=B^\top C U z .
$$

On disconnected anchored islands solve separately. Common components with the same incident weights and anchors give exactly identical responses for all common perturbations and can be dropped from the difference. Fixed-source edges have no remainder. Write $T$ for the nominal sum of the terms involving floating nodes on the remaining components. Cauchy--Schwarz, or projection in the $C$ inner product, gives $0 \le R \le r^2 T/(1-r)$. This applies to changes in all free voltages, including coupling among fill vertices.

Let $a$ be the winning layout, $b$ the loser, $m=S_b-S_a$ and $D=\sum_e |g_{b,e}-g_{a,e}|$. Use common variables, with a different sign allowed at each matched edge. The minimum margin over the box obeys

$$
 m-rD-\frac{r^2 T_b}{1-r}\ \le\ \min (S'_b-S'_a)\
 \le\ m-rD+\frac{r^2 T_a}{1-r}.
$$

The lower end controls all perturbations. For the upper end use $u_e=-r\,\mathrm{sgn}(g_{b,e}-g_{a,e})$. Use endpoint arithmetic throughout, so an uncertain sign of a particular gradient term is included in the enclosure of its absolute value. Combine with the valid independent sufficient bound as a fallback. Check every certified independent decision is preserved. No sampling inside the error box.

Also evaluate the **single layout chosen for the uniform workload** of the same 65,536 inputs. Apply the previous formula after summing edge energies over words and before taking absolute values. In this calculation, one physical perturbation applies to every transaction. Do not sum the separate worst-case losses as if those changes could vary between words.

## Independent checks

Check the signed difference polynomial equals the earlier exact difference coefficient by coefficient. Compare every evaluated margin with the earlier per-word interval. Require outward rounding and bounded integer accumulation before ingesting data. Verify the inequality on small coupled circuits with adversarial and exhaustive discrete perturbations. Directly recompute at least one reversal per assignment if any is certified. Use the smallest input certified reversible at 1%, plus the input with the smallest independent radius and a representative stable input, for direct rational controls. Hash and retain all response bounds. Do not infer energy, timing, physical error correlations or process robustness outside these explicit boxes.
