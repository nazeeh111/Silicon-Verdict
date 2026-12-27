# What if a method has the same bias on every task?

**Historical data cut.** The [later census](../consensus/) resolved all 37 missing menus. They contribute zero to each paired total under every shared perturbation considered here.

This is a post-hoc sensitivity analysis of [the signed filter study](../remaining/). Each of the ten methods receives a single additive error in its predicted routed period, shared by all tasks, corners and pin assignments. The allowed error for method $j$ is $-r\le z_j\le r$. This differs from assigning a new error each time a method is used on a new task. The model is hypothetical. No measurement identifies a permanent physical offset for any architecture.

[Exact totals and witnesses](permanent.json) · [Computation](permanent.py) · [Direct check](check_family.py) · [Solver challenge](smt_family.py) · [Earlier group assumptions](README.md)

## Consequences

Across the combined 64 tasks, take the loss of the mapped winner minus the loss of each correction. A positive total in ps favors the correction. Tasks with the same selected method always contribute zero, whenever eligible. Only 27 complete menus were observed. The other 37 have mapped timings only. Their routed periods and post-route qualification remain unknown. Methods retain separate biases even if their mapped bytes coincide.

| Rule | Nominal total | 10 ps per method within each task | 10 ps per method across tasks | First tie across tasks (ps) |
|---|---:|---:|---:|---:|
| Arithmetic | −365.706 | [−550.511, −168.937] | [−525.706, −169.344] | 18.74717 |
| Filter | 32.223 | [−72.528, 126.289] | [−52.528, 106.289] | 4.027875 |
| Pooled | 108.457 | [8.457, 192.796] | [8.457, 192.796] | 10.8457 |
| Agreement | 0 | [0, 0] | [0, 0] | 0 |

For Filter, an adverse permanent bias of −10 ps for Folded, Digits and Contract, +10 ps for Weave and CSA, and zero elsewhere gives −75.308, +48.501, −48.799 and +23.078 ps on p0v6, p4v3, p7v3 and p7v4. Their sum is **−52.528 ps**. A method shared by two tasks cannot take both signs at once. At radius 10 ps the per-task worst cases for Filter cannot all occur together. For Pooled they can.

The follow-up alone gives +22.780 to +136.846 ps for Filter at radius 10 ps. The earlier p0v6 switch changes the conclusion when combined with the follow-up. None of the calculations changes the primary finding. Agreement selected the mapped circuit every time. We have no measured improvement on hardware.

## Exact computation

Index only tasks $t$ on which decisions differ. Write $a_t$ and $b_t$ for the two choices. For each method $j$, store

$$
A_{tj} = \max_c(T_{t,a_t,c}-T_{t,j,c}),\quad
B_{tj} = \max_c(T_{t,b_t,c}-T_{t,j,c}).
$$

This reduction works because the offset of a method is constant over all settings. The loss of $a_t$ is $z_{a_t}+\max_j(A_{tj}-z_j)$. For one chosen competitor in each task, sum the constants and sum the vectors $e_{a_t}-e_j$. Keep the largest constant $p_u$ per resulting slope $u$. Do the same for $b_t$ to obtain $q_v$. The two aggregate losses are maxima of affine terms, one per slope. At radius at most $R$, a competitor more than $2R$ below the row maximum cannot attain the maximum and may be omitted. Keep equality. Our stored range ends at $R=25$ ps.

The sharp upper bound on the difference of total losses is

$$
U(r)=\max_u\min_v \{p_u-q_v+r\lVert u-v\rVert_1\}.
$$

Exchange the two policies and negate for the lower bound. The outer maximum can be handled one slope at a time. Every second slope gives an upper bound on that branch by maximizing its linear difference over the box. Equality requires a simultaneous certificate.

### Why one integral assignment suffices

For fixed $u$, the second envelope is a sum of maxima. Let each task distribute one unit over its competitors. For its fractional assignment $x_{tj}$ let $m_j=\sum_t x_{tj}$, and let $h_j$ count tasks on which $b_t=j$. By linear programming duality, or minimax for a bilinear function of the assignment and the box, the upper value of this branch is the minimum of

$$
p_u-\sum_{t,j} B_{tj}x_{tj}
     + r\sum_j |u_j-h_j+m_j|
$$

subject to $x\ge0$ and row sums one. This is a flow problem. Send the task units along edges of cost $-B_{tj}$ to method nodes. For method $j$ charge the marginal cost of increasing $m_j$ from $k-1$ to $k$ in the displayed absolute value, using parallel unit-capacity edges to the sink. Those marginal costs are nondecreasing, and the breakpoints are integers. The flow representation differs only by an assignment-independent constant. An optimal extreme flow can be integral. Equivalently, a fractional cycle of edges strictly between their integral bounds permits two opposite adjustments and cannot be extreme. With integral balances any nonempty set of fractional edges contains an undirected cycle, including two parallel edges. Thus an integral optimum supplies one competitor per row, proving the formula. Grouping by slope loses no larger second constant.

The program checks attainability without relying on a solver's floating-point output. For each endpoint choose its active competitor $j_t$ on the second side. A positive coordinate of $u-v$ requires the high limit and a negative coordinate the low limit. For each competitor $k$ the active comparison also requires

$$
z_k \ge z_{j_t} + B_{tk}-B_{t,j_t}.
$$

Propagate these inequalities from the lower limits. Check the upper limits and substitute the resulting vector back into both complete losses. The report carries the attaining offsets, including a vector for the first possible tie.

### First tie and verification

Orient the comparison so its initial upper value is negative. For a given $u$, every line in the inner minimum must be nonnegative. A negative constant with zero slope makes that branch impossible. Otherwise the least radius is the maximum of zero and the individual crossing radii. Minimize over $u$. Results outside the 25 ps range would be censored. All nonzero contrasts here have an exact tie within range.

The independent checker enumerates the candidate tuples directly, retains no grouped optimizer state, verifies the inequalities on every branch and reads back the reported offsets against the original periods. It also proves that no smaller radius suffices by finding a strictly negative bound below the reported tie for every first-side tuple. For the combined arithmetic comparison the direct check covers 1,080 by 32 tuples. Grouping leaves 255 by 20 slopes. Counts depend on the data and the screening range. This approach can be exponential in the number of changes.

Run the checks in the repository root with Python 3.12 or later. Only the last command needs Z3 on the path.

~~~sh
python3 -Bu -m benchmark.sparse.polarity.bounds.family
python3 -Bu -m benchmark.sparse.polarity.bounds.check_family
python3 -Bu -m unittest -v benchmark.sparse.polarity.bounds.test_family
python3 -Bu -m benchmark.sparse.polarity.bounds.smt_family
~~~

The solver reads all corner comparisons. It checks both endpoints for attainment and strict violations at 0, 5, 10 and 25 ps, then checks a tie and the impossibility of any earlier tie. The five distinct nonzero comparison problems require 90 satisfiability queries. Repeated contrasts in the combined and follow-up sets are checked once. The solver never selects a circuit.
