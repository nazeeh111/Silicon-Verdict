# How to verify a sharp error limit

[Use the tool](README.md) · [Original model and subset bound](../proof.md) · [Archived proof checker](proof.py) · [New panel checker](panel.py)

## A threshold with two witnesses

Use the [matched terminal box](../proof.md#from-terminals-to-wire-responses). A vector x contains the steps of the free terminals. Entries lie in the closed interval [−1, 1]. The two extractions share that vector. At x = 0 the tree difference is C. For general x it is C − t · x. The departure of observation i from its reference has magnitude |aᵢ · x|. The target t is the sum of all clock rows in the whole-tree study. A supplied panel may specify another linear target.

For a set of rows A define its limit as

~~~text
E(A) = min maxᵢ |aᵢ · x|    over |xⱼ| ≤ 1 and t · x = C.
~~~

With no rows, take the inner maximum as zero. If |C| exceeds the sum of absolute entries of t, zero is impossible even without readings. Otherwise the feasible set is compact and the minimum is attained. Any witness of the opposite sign can be scaled toward the reference until it first reaches zero. Scaling cannot increase an absolute departure. Therefore the sign is determined for a nonnegative allowance e exactly when **e < E(A)**. If C = 0 there is no strict sign at the reference.

For any vector of multipliers λ, the triangle inequality gives

~~~text
|t · x| ≤ Σⱼ |tⱼ − Σᵢ λᵢ aᵢⱼ| + e Σᵢ |λᵢ|.
~~~

Find a nonzero vector making the right side equal to |C| at a proposed positive limit. A smaller e makes the bound strict for every allowed x. Separately supply a box point with t · x = C and every reading within the proposed limit. The two facts prove equality. The first prevents an earlier failure. The second makes the failure explicit. A zero limit needs only the second witness.

The allowed error applies to a difference. For instance, if both charges are independently uncertain by at most d, their difference has a conservative allowance of 2d. The model says nothing about the probability of any error. For a supplied panel, divide each row by its positive error factor before applying the calculation. A factor of two gives that wire twice the absolute allowance at the same common e.

## Compact proof for a routed set

The archive represents a pair of witnesses by a list of pivot columns B and a bit string. Let A_B be the square matrix of those columns. A subscript B means restriction to those coordinates.

1. Solve A_Bᵀ λ = t_B. Subtract the sum of absolute residuals from |C|. Divide this margin by the sum of absolute multipliers. The result is a candidate radius.
2. The bit string fixes every coordinate outside B to +1 or −1. Verify that each choice maximizes its signed residual term. Solve the selected equations on B so that each observation equals the radius times the sign of its multiplier. Reflect the point if C is negative.
3. Check the entire box, target equality and largest absolute reading in the original integer units. All checks use integers or fractions. The unit conversion happens after verification.

The [candidate generator](solve.py) uses private pivots and can begin in floating point. It retries an invalid proposal with rational pivots. A failure to find this representation cannot exclude a set. In the supplied tables every set requiring it has a checked representation. The [general panel optimizer](adversary.py) instead uses both signs of each inequality, including slack variables for inactive constraints. It needs no private columns.

## Why no unexamined set can do better

At the smaller budget the [earlier independent audit](../audit.py) already excludes every missing set at zero error. A set that permits zero at zero error also permits it at every larger allowance. We recover the exact limit for every remaining set.

The larger budget starts over with **all** subsets of that size. For a proposed cutoff h, ask whether a set can protect the sign at h. This requires some λ satisfying

~~~text
Σⱼ |tⱼ − Σᵢ λᵢ aᵢⱼ| + h Σᵢ |λᵢ| < |C|.
~~~

Necessity follows by duality for the linear program maximizing t · x over the box with −h ≤ A x ≤ h. Its feasible set contains zero and is bounded. The two nonnegative multipliers for each row have a signed difference λᵢ. Their least possible sum is |λᵢ|. Minimizing the coordinate bound terms gives the residual absolute values. Symmetry supplies the other sign.

Append a distinct private column per wire, with target zero and coefficient h. In the residual sum its cost is exactly h |λᵢ|. This lets the [original upper bound on possible improvement](../proof.md#how-the-search-rules-out-whole-families) exclude whole families. Reclassifying shared columns for each survivor gives a second bound. Only the pricing calculation sees these artificial columns.

The [replay](replay.py) checks the counting argument, equality of the surviving set inventory, every exact limit, and the location of h. In units of 10⁻⁹ fF, h is the greatest integer **strictly below** the recovered maximum. Every omitted set has limit at most h. Even a tied winner would have to survive. No nesting assumption connects the two budgets.

In the [CSV](thresholds.csv), `all_working_minimum` contains every smallest successful set. `survived_bounds` contains every larger set that cleared both screens, including some whose true limit does not beat the cutoff. Values outside the second catalog have only an upper bound. This distinction matters after removing a wire.

## Proving an optimum on a new panel

The custom solver starts with any selection within budget. Its oracle returns a point x that makes the target zero and the smallest common allowance that admits that point for the selection. Keep the best limit E found so far. For each stored point compute the wires whose absolute response exceeds E. Any strictly better selection must contain at least one such wire from **every** stored point. Otherwise that point would defeat the new selection at E.

The [search](choose.py) finds a selection meeting those requirements or proves none remains. Whenever E increases, it recomputes the requirements. Each new point rules out at least the selection that produced it. With finitely many possible selections this process needs at most one successful oracle call per set at the requested budget. The worst case is exponential. An interrupted or failed run carries no optimality claim.

The [separate checker](panel.py) starts with the saved multipliers and zero-score points. For each point, form its quiet set of wires whose normalized errors are at most E. Every selection of at most the requested size must lie inside at least one quiet set. To check that, split on whether the selection contains the next wire. If it does, discard points that fail that wire and decrement the remaining budget. If it does not, keep all points. A surviving point quiet on every remaining wire covers the whole branch. With no points a branch fails. The verifier checks both branches and never calls the optimizer.

This verifies the **best limit over the allowed selections**. It need not identify every tie or the individual limit of every losing choice. Inputs, query and budget remain bound to the saved proof. A later query can be evaluated after the saved decision has been checked.
