# A follow-up on the unresolved one-percent cases

The [registered experiment](plan.md) is complete. The [published result](https://github.com/nazeeh111/Silicon-Verdict/tree/fcd77f6a7bd1d0e038aa71f260457073c9d0ac59/manufacturing/toggles/shared) has 18 open inputs on Mixed and 25 on Swapped. We saw their nominal margins, linear terms and interval widths before choosing this refinement. Preserve those results. This follow-up concerns all and only these 43 inputs. It is a diagnostic, with no new prediction of success and no selection by the new scores.

At one percent, use the same projected graph, endpoint identities, independent keys, stimulus, layout orientation and score. Generate every needed pin trace with the alternate byte-loading bench and check against the original logic planes. Reconstruct shunts, cancel identical connected islands and unchanged fixed edges, and solve the remaining anchored systems exactly. Require agreement with the saved nominal endpoints and the nominal gradient support. Keep all narrow margins, including any ties.

## Constructive test

Write $L$ for the nominal loser, $W$ for the nominal winner. Use the nominal gradient sign to pick a common perturbation $u_*=-r\,\mathrm{sign}(g_L-g_W)$ on each key, using zero on a tie. Evaluate the margin by solving both perturbed networks exactly. A strictly negative value demonstrates a reversal. A positive value alone proves no stability.

## Transfer the voltage displacement

Let $s$ be a reference perturbation in the box, initially zero. On each anchored island let $z_L,z_W$ denote edge drops at the two corresponding minimizing potentials for $s$. Write $c_L,c_W$ for the original edge weights. Every absent branch has zero weight and still has a well-defined drop. Define

$$
 q=c_L-c_W,\qquad \alpha=c_Lz_L-c_Wz_W,\qquad
 g=c_Lz_L^2-c_Wz_W^2.
$$

For an arbitrary $u$ in the box, take the actual displacement $y$ of the minimizing **loser** from its reference solution and set $d=By$ on edges. Apply the same displacement on the winner as a trial potential. This is feasible because the free labels agree and fixed terminal changes are zero. The winner's minimum cannot exceed its trial score. Subtract the trial score and use stationarity at both reference solutions, which cancels $\sum_e(1+s_e)\alpha_e d_e$. Hence the margin at $u$ is bounded below by

$$
 m_s + \sum_e \left[(u_e-s_e)(g_e+2\alpha_e d_e)+(1+u_e)q_e d_e^2\right],
$$

where $m_s$ is loser minus winner at the reference solution. Relax the drops independently to $-D_e\le d_e\le D_e$. Minimize each summand over both endpoints of the allowed $u_e$ interval, then each quadratic over that drop interval including any interior minimum. The first minimization is exact at fixed drop because the expression is affine in $u_e$.

## Enclose possible displacements

Let $a_i>0$ be the nominal total weight from free vertex $i$ to fixed terminals, including ground. Let $F_i$ be the sum over incident loser edges of $c_e |z_{L,e}| \max |u_e-s_e|$. At a vertex of largest absolute displacement, the mutual terms have its sign. Therefore

$$
 \|y\|_\infty \le \max_i F_i/[(1-r)a_i].
$$

Use the bound within its own component. If $M_j$ already bounds each neighbor's displacement, also bound the displacement at $i$ by

$$
 \frac{F_i+(1+r)\sum_{j\ {\rm free}} c_{ij}M_j}
      {(1-r)\sum_{j}c_{ij}}.
$$

Intersect such bounds. Take the sum of the endpoint bounds on a mutual edge, the free bound on a fixed-to-free edge and zero on fixed edges. Never round a lower endpoint up or a magnitude bound down.

For every unresolved input, compare the lower bound with the direct upper witness. Keep a strictly positive lower bound as stable, strictly negative feasible upper as reversible and everything else as open. For further tightening one can re-center at $s=u_*$, intersect per-component bounds with the [original projection estimate](plan.md), or subdivide an island's parameter box while retaining **all** branches. Include small exhaustive discrete controls, a case with an absent edge, numerical order checks and a second reader of the evidence. Report which steps were actually needed. Do not infer physical performance, a distribution of errors or a process limit.
