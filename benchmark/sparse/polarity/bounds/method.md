# Comparing two maximum losses with shared calibration offsets

Suppose we have $n$ candidates and $m$ settings. A choice is made before the errors are revealed. For each entry in the complete table let

$$
P_{jc}=T_{jc}+z_{g(j,c)},\qquad l_h\le z_h\le u_h .
$$

A label denotes one additive error shared wherever it appears. The box is a deterministic assumption. The label assignment need not split into a candidate label and a setting label. All choices and eligibility decisions are held fixed.

For candidates $a,b$ define

$$
R_a(z)=\max_{k,c}(P_{ac}-P_{kc}),\qquad
U_{ab}=\max_{z}(R_a(z)-R_b(z)).
$$

The sharp interval is $[-U_{ba},U_{ab}]$. Both ends are attained by compactness. All values in between occur by continuity. This formulation permits relative changes in which competitor is best. Moving the two choices independently while holding their competitors fixed can overstate or understate the difference.

## 1. Fix a comparison of the first choice

For choice $a$, collapse comparisons having the same ordered pair of labels $(p,q)$ by keeping only the largest constant $w=T_{ac}-T_{kc}$. Its term is $w+z_p-z_q$. Form the analogous list for $b$, with weights $v_{ij}$.

The two maxima over the box and over the first list commute. For one term with $p\ne q$, move $z_p$ to its upper bound and $z_q$ to its lower bound, one at a time. Increasing the term by $\delta$ in either move can increase the maximum for $b$ by at most $\delta$, since every coefficient has magnitude at most one. Neither move decreases the objective for this term. For $p=q$ the term is constant and neither endpoint is fixed.

Let $[L,H]$ be the resulting box. The remaining problem is to **minimize** $R_b$ over this box. The value for this first term is its largest attainable value minus that minimum. Take the maximum over the first list. This argument does not require any other error to be at an endpoint.

## 2. Certify the minimum of the second loss

Make one directed edge $i\to j$ of weight $v_{ij}$ for each comparison in the second list. At level $t$, the condition $R_b(z)\le t$ is equivalent to

$$
z_j\ge z_i+v_{ij}-t\qquad \text{for every edge }i\to j.
$$

For an open walk $W$ from $i$ to $j$ of $d>0$ edges and total weight $v(W)$, summation gives the necessary inequality

$$
t\ \ge\ \frac{v(W)+L_i-H_j}{d}.
$$

For a closed walk the endpoint offsets cancel exactly, giving $t\ge v(W)/d$. Include loops. These are classical path bounds for a system of difference constraints. The cycle mean is a special case. [Karp](https://doi.org/10.1016/0012-365X%2878%2990011-0) gives the cycle-mean characterization. The analogous box-constrained optimization appears in [Krivulin, Theorem 4](https://arxiv.org/pdf/1403.0268).

The maximum of these lower bounds is attainable. Subtract $t$ from every edge. There are no positive-weight cycles. At each vertex take the largest lower bound at a starting vertex plus the weight of a walk ending there, including the empty walk. Removing a cycle cannot reduce this candidate. A simple path suffices. The open-path bounds keep this value at or below the upper limit, and appending one edge proves every edge inequality. Thus the least feasible $t$ is exactly the largest bound. With $V$ labels, it suffices to test open paths through $V-1$ edges and closed walks through $V$ edges.

## 3. Reuse the walks across all first terms

The graph and weights of the second list are fixed. The first term changes at most **one lower** bound, raising $L_p$ to $u_p$, and **one upper** bound, lowering $H_q$ to $l_q$. No endpoint changes in the opposite direction.

While scanning walks, maintain four kinds of maxima and one attaining walk for each.

| Entry | Start limit | End limit | Index |
|---|---|---|---|
| Original box including the closed-walk bounds | $l_i$ | $u_j$ | Global |
| Raised start | $u_i$ | $u_j$ | $i$ |
| Lowered end | $l_i$ | $l_j$ | $j$ |
| Both changes | $u_i$ | $l_j$ | $(i,j)$ |

Closed walks need only the original entry. When $p\ne q$, use the largest of the global entry, the start at $p$, the end at $q$, and the joint entry at $(p,q)$, ignoring absent entries. Each bounds the new minimum from below. Every open walk receives its exact changed value in one of the four classes. This proves equality. A loop in the first list uses only the original entry.

[The implementation](model.py) keeps the largest weight at each exact walk length and endpoint for each starting vertex. Let $M=nm$ and let $E$ count collapsed second-list edges. With expected constant-time dictionary operations and counting exact arithmetic operations, the walk computation takes $O(V^2 E+M)$ steps before expanding the proof. The saved paths share prefixes. Writing the full proof may take $O(MV)$ further steps. These bounds do not include bit complexity.

When no vertex has both an incoming and an outgoing nonloop edge, there is no open path of two nonloop edges. Single edges and loop bounds suffice. Generation, including reconstruction of the offsets, and verification of those emitted single-edge proofs then both take $O(M)$ operations. For a general proof, verification takes $O(M+W)$ operations for total supplied walk length $W$. The portable file writer also sorts keys for reproducible serialization. In particular this holds for product labels $g(j,c)=(f(j),h(c))$, since every nonloop has the chosen source group at its start and a different source group at its end. The [earlier verifier](../../fir/certificate.py) checks pairs of comparisons on these groups directly. The operation counts describe algorithms, and imply no measured speedup.

## 4. Verify without repeating the optimization

The [portable proof](crossing.proof.json) contains a feasible assignment and one walk per first-list term in each direction. The [checker](check.py) reconstructs the losses at the given assignment. For every possible first term it sums the weights of the supplied walk, applies the endpoint correction or closed-walk bound, and verifies that the term cannot give a higher value. It needs no search over unprovided walks. The same argument with the choices exchanged supplies the other endpoint.

## Limits

The argument permits arbitrary repeated labels but requires each period to use exactly one label with coefficient one. It does not cover a vector of coupled slopes, a covariance matrix, missing settings, or a rule that can change its choice after seeing the perturbation. A Cartesian product of task uncertainty sets is sufficient for sharpness of both summed endpoints. For each endpoint, equality requires and is guaranteed by simultaneous attainment of that side’s per-task extrema. For example, two identical contributions equal to the same bias $d$ in $[-1,1]$ have sum range $[-2,2]$ even though they share the bias. The [shared two-channel check](sensitivity.py) instead varies a common difference over all tasks at once. All examples are computations on synthetic or pre-silicon tables.
