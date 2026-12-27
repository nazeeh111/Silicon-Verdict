# Certifying the sum of wrong-way timing gaps

Take two fixed lists of strict mapped nominations in one task. An edge $(i,j)$ means the mapped period of $i$ was shorter. Write $y_i$ for the larger routed typical period and $x_i=y_i+z_i$, with $|z_i|\le r$. A shared map gets one coordinate however many comparisons use it. Positive and negative lists $P,N$ contribute

$$
F(x)=\sum_{(i,j)\in P}[x_i-x_j]_+-\sum_{(i,j)\in N}[x_i-x_j]_+ .
$$

This is a sum over hypothetical pairwise choices. One cannot read it as the delay of a circuit. On the original source lists cancel exactly shared nominations first. Parallel edges can remain. The additional distinct-map analysis cancels identical oriented map pairs. Independent task boxes permit adding extrema. Find the upper bound first. Swapping the lists and negating gives the lower bound.

## Affine envelopes from unit flows

For an occurrence subset $S$, define $d_S=\sum_{(i,j)\in S}(e_i-e_j)$. A sum of positive parts is the maximum of $d_S^T x$. The exact upper bound is

$$
U(r)=\max_{S\subseteq P}\min_{T\subseteq N}
  \{(d_S-d_T)^Ty+r\|d_S-d_T\|_1\}.
$$

**Derivation.** Fix $S$ before maximizing over the box. Let $D$ be the matrix whose columns are the signed endpoint vectors of the negative edges. For fixed $x$ the contribution of their negated losses is $\min_{0\le f\le 1}-(Df)^T x$. Interchange the maximum over the box with the minimum over the cube by [bilinear minimax](https://msp.org/pjm/1958/8-1/pjm-v8-n1-p14-p.pdf). For $h=d_S-Df$, the resulting objective to minimize is $h^Ty+r\|h\|_1$. An unrestricted exchange with a minimum over *subsets* would need justification.

Append one root vertex. Each original edge in $N$ carries a flow in $[0,1]$ at zero cost. Route the imbalance $h_i$ on two oppositely directed edges between vertex $i$ and the root, paying $y_i+r$ for one unit sent to the root and $-y_i+r$ for one received. Require net outflow $d_S$ on the original vertices and zero at the root. The simultaneous flow in both directions can be removed without increasing total cost, because the round trip costs $2r\ge0$. Capacity $|P|+|N|$ on each new arc covers every possible imbalance. The minimum therefore equals that of the continuous cube problem.

All capacities and balances are integers. Any fractional extreme flow would have an undirected cycle of nonintegral edges. Every incident vertex of a fractional edge needs at least two such edges by balance. Parallel edges count. One can add or subtract a small circulation on the cycle without leaving the feasible set, contradicting extremality. A minimum exists at an integral extreme point. Thus $f$ may be binary, proving the formula. This argument also applies at $r=0$.

[The solver](envelope.py) groups repeated incidence vectors, keeps every intersection of candidate lines in the radius window and removes collinear knots. All intercepts are integer fs, slopes integer and radii rational. A min or max of affine lines is affine between consecutive intersections. There is no midpoint approximation.

## Independent proof by nested cuts

The [second reader](cuts.py) never uses the flow formula. At a fixed radius and a fixed positive subset $S$, split the real line at the values $y_i\pm r$. Each scalar assignment gives level sets $A_s=\{i:x_i\ge s\}$. Between successive endpoints the set must contain vertices whose lower limit is above the open interval and must exclude those whose upper limit is below it. The branch value is the integral of

$$
d_S^T 1_{A_s}-\sum_{(i,j)\in N}1\{i\in A_s,\ j\notin A_s\}.
$$

This is the level-set representation of the directed cut, a special case of the [Lovász extension](https://arxiv.org/abs/1111.6453). The linear part sums to zero on the full set. Each negative arc contributes minus a directed cut. Its set function is supermodular, as is the sum.

Enumerate admissible sets on each interval and take the union of maximizers. This union attains the optimum by supermodularity. As the level rises, the required and allowed sets both shrink. For lower and higher optima $A,B$, respectively, $A\cup B$ is feasible at the lower level and $A\cap B$ at the higher level. The inequality for their sum forces equality. Choosing the largest optimizer at the lower level therefore gives $B\subseteq A$. The resulting nested sets reconstruct feasible scalars by starting at the smallest endpoint and adding each occupied interval's length. The checker substitutes those scalars back into the objective.

To verify **all real radii**, refine each supplied curve at 0, 25 ps and the positive half-distances $|y_i-y_j|/2$ inside the window. Between these points the endpoint order cannot change. For a fixed $S$ the allowed sets and their cut scores stay constant on corresponding level intervals. Each interval width is affine in $r$. The optimal branch is affine throughout, including at the endpoints by continuity. At both ends require no branch above the reported value and one common attaining branch. Both conditions then hold on the entire interval. A check of values only at the listed knots would miss erroneous chords. Sum the local curves on their joint refinement and check the first tie by exact interpolation.

A [third check](challenge.py) asks Z3 for any real radius and feasible shifts outside a reported bound. The direct positive-part expressions avoid relying on either analytic proof. It checks the two sides on each of the 37 original paired tasks. The separate [map-cap analysis](impact.py) uses both analytic methods. No probability distribution on offsets, independence across comparisons or sample of real clock errors is assumed.

The calculation is practical here because each list contains at most three edges per task. Both methods are exponential in the small local comparison graph. General differences of submodular functions are a broader problem, as discussed by [Orfanides, Hoheisel and El Halabi](https://arxiv.org/abs/2506.07952). No general efficiency or priority claim follows.
