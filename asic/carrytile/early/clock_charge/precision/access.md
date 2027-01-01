# When a spare wire is not enough

**Knowing one wire is unavailable changes the design problem.** Prepare an access pool before the outage. Once its identity is known, pick at most k working wires from that pool. Keep the original target and the same error allowance. Each surviving plan must guarantee a strict sign against every allowed terminal assignment. This models an unavailable reading. Removing a wire from the circuit would change the response matrix.

[See the six comparisons](availability.json) · [Check the exact limits](method.md) · [Generate stress panels](extremal.py)

## Precision and access answer different questions

The [eight-wire optimum](README.md) on Direct 112 tolerates a common error just above 0.000580480350 fF. One extra wire raises the best limit to just above 0.031171024856 fF. At a 0.01 fF allowance, losing **any** one of those nine observations defeats the plan. Even at zero error only one of the nine losses is safe. Only loss of the newly added wire leaves the original eight.

The table below uses exact reference readings. The second column counts the readings needed after a loss. The third counts the safe outages of the best larger set. The remaining columns optimize the preselected access pool while keeping the number of surviving readings fixed.

| Comparison | k | Safe single losses of the best larger set | Required in every working set of size k | Smallest pool that survives every loss |
|---|---:|---:|---:|---:|
| Direct 112 | 8 | 1 of 9 | 8 | Impossible |
| Direct 108 | 4 | 3 of 5 | 2 | Impossible |
| Neural 112 | 2 | 2 of 3 | 1 | Impossible |
| Neural 108, revised vs bare | 3 | 3 of 4 | 0 | 5 |
| Neural 108, first vs bare | 3 | 3 of 4 | 0 | 5 |
| Neural 108, revised vs first | 4 | 4 of 5 | 1 | Impossible |

No pool of k + 1 wires works for all one-wire outages in any comparison, even at zero error. The two feasible rows use the same five wires. They remain viable for uniform error strictly below approximately 0.017256698464 fF and 0.004860770490 fF respectively. The archive records lower rounding bounds. The second and third Neural 108 comparisons are diagnostics involving an initial fill proposal with a density marker. These columns describe mathematical availability, without a probe or a physical experiment.

## How large could an access pool have to be?

Fix an allowance and a finite universe of candidate wires. A set works if it guarantees the sign at that allowance. Extra valid readings cannot destroy a guarantee. For a positive reading budget k, let F contain all working sets of **at most** k wires. If the empty set works, no observations are needed. Otherwise every working set is nonempty. For a pool of at least k + 1 wires we may restrict the criterion below to sets of exactly k by padding after a loss. For smaller pools keep all sizes up to k. In the six studies no smaller set works even at the quiet reference.

**Criterion.** A pool can serve every single outage precisely when the working sets within it are nonempty as a family and have empty intersection. An element in their intersection defeats the entire family when lost. Conversely, if the intersection is empty, each lost wire is absent from some working set.

**Access bound.** If a pool exists, one of size at most

~~~text
N(k) = floor((k + 2)² / 4)
~~~

suffices. This is the transversal-number-two case of the Erdős–Gallai bound. The result is credited to [Erdős and Gallai](https://real-j.mtak.hu/512/). See [Kim and Lew, Section 1](https://link.springer.com/article/10.1007/s00493-023-00044-5) for the set-system statement and attribution. Here a transversal is a collection meeting every working set. A single transversal wire would prevent recovery.

Set aside the trivial case where the empty set works. Choose an inclusion-minimal subfamily of r working sets with empty intersection. Removing its i-th set leaves a common marker that was absent from that set. The r markers are distinct because each is present in every other set. Each set therefore uses r − 1 markers and has at most k − r + 1 remaining elements. The union has at most r + r(k − r + 1) = r(k + 2 − r) elements. Maximizing this integer quadratic gives N(k).

## Can a sum of wire responses actually require that many?

**Yes, even with strictly positive integer coefficients.** The construction concerns the abstract affine box. Its target is exactly the sum of its observation rows. A routed implementation is outside the claim.

For k = 1 use two identical rows [1], center 1 and target [2]. Both singleton limits are 1/2. For k ≥ 2 let r = floor((k + 2)/2), p = k + 1 − r and N = r(p + 1). Then r ≥ 2 and p ≥ 1. The unknown coordinates are x₁,…,xᵣ, a shared b and p − 1 private coordinates zᵢₕ for each block i. Begin with signed rows in this sparse coordinate system. The readings below denote signed departures.

- Marker i reads (r − 1)xᵢ.
- Block i has p wires. Its first p − 1 read the zᵢₕ individually. Its last reads xᵢ + b − Σₕ zᵢₕ.
- The sum of all N rows is r(Σᵢ xᵢ + b). Use center 1, so a zero-score point makes that sum equal 1.

For each i, take all markers except i and all of block i. This is a k-set. Weight its markers by r/(r − 1) and its block wires by r. The weighted sum recovers the target exactly with total absolute weight N. Thus the sign is strict below 1/N. To attain zero at equality let b = 0, xᵢ = p/N, all other xⱼ = 1/[N(r − 1)], and each private coordinate in block i equal 1/N. All other private coordinates vanish. These steps lie in the box, give every selected wire departure 1/N and make the target 1.

**No other set of at most k works even at zero error.** Let M be the indices of absent markers and H those of fully observed blocks. Whenever a block is incomplete but its last wire is read, put xᵢ + b into one unread private coordinate and zero the rest. This makes the last reading zero. Otherwise leave all private coordinates zero.

1. If some i is in M but outside H, set xᵢ = 1/r and all other x and b to zero. The private-coordinate rule cancels any observed last wire. Every selected reading vanishes and the target equals 1.
2. Otherwise M is contained in H. With m absent markers, an additional full block outside M would require at least r − m + p(m + 1) > k wires. Hence M = H. If m = 1 the selection is exactly one of the working sets above. If m differs from one, put b = 1/[r(1 − m)], xᵢ = −b on M and zero elsewhere. The same private-coordinate rule makes the selected readings zero. Again the target equals 1.

Each assignment lies in the unit box. All r working sets are essential, since omitting set i leaves marker i common to every remaining set. Their union uses all N wires. Therefore every tolerance from zero up to but excluding 1/N requires exactly N accessible wires.

**Remove sparsity and mixed signs.** Write A for the sparse matrix, d = rp + 1 for its column count and w for a d-vector of ones with its shared coordinate changed to p. Replace the matrix by A T, where

~~~text
T = (p + 1)(I + w 1ᵀ).
~~~

Every row a becomes (p + 1)(a + (a · w) 1ᵀ). The shift is r − 1 on each marker, one on each direct private coordinate and two on each last wire. Every transformed entry is a positive integer. Exact recovery weights survive right multiplication. Each old witness x becomes the new witness

~~~text
u = [x − w (Σ x)/(1 + Σ w)]/(p + 1).
~~~

Direct substitution gives T u = x. Because Σ w ≥ d and max w = p, every component of u has magnitude at most (1 + pd/(1 + Σ w))/(p + 1) ≤ 1. The transformed box may permit new assignments. The recovery identities still guarantee the lower limits and the mapped points still attain the upper limits. This proves tightness under the sum-target constraint without assuming any private column exists in the final matrix.

Each row may have quiet intercept 1/N. A fixed-terminal coupling difference can supply that intercept after subtracting the sum of the free coefficients. Signed changes can be expressed as differences of nonnegative capacitances in an ideal lumped model. No foundry process or layout is asserted to realize these matrices.

## How a plan is checked on a new matrix

The [optimizer](access.py) chooses at most P accessible wires from the available rows. After a known single loss in this pool, it may choose up to k surviving reads. It maximizes the worst error limit over the possible losses. The outage changes availability alone. The allowed steps and the target stay fixed. If a missing wire is outside the pool, any of the plan's responses still works.

For each proposed read set the [integer solver](adversary.py) searches for the first zero of the target. It expresses all input coefficients in common integer units and pivots on the box and reading constraints. A pivot eliminates a coefficient by cross multiplication and removes a row's greatest common divisor. The solver returns a terminal point and multipliers. [Both certificates](method.md#a-threshold-with-two-witnesses) are checked by exact rational arithmetic.

A saved zero-score point rules out any set whose readings all stay within the best limit already found. An improving response must include a wire that exceeds that limit at each stored point. The optimizer searches for an access pool with such a response after every loss. A newly tested response either raises the best plan limit or provides another restriction. When P reaches the quadratic bound, it can start with all wires and shrink the family of responses with empty intersection. The search can take exponential time. It is intended for small models.

The [independent checker](access_check.py) verifies the chosen pool and the lower bound after each outage. For the upper bound it checks that **every** pool of the stated capacity has some loss after which every response is defeated by a stored point. This suffices for smaller pools because adding accessible wires can never hurt. If the lost wire is new, choose any previously valid response. A pool with no possible strict guarantee has an empty lower certificate. The upper proof must still cover it. Checking uses no optimizer.

For the five-wire example, combine collinear columns of the six-row matrix consisting of the target plus the five available readings. If columns are integer multiples of a common vector, their sum over independent unit steps spans the interval from minus to plus the sum of the absolute multiples in that direction. Replace the columns by one such scaled vector with one free step. Summing these intervals over directions preserves the joint range. This projection leaves the full-tree target unchanged.

The [standby tests](test_availability.py) compare the pool search with direct enumeration of working subfamilies. The [general tests](test_access.py) compare the two-stage optimum with an exhaustive small-panel oracle, check signed and dependent rows, and reject forged budgets or recovery plans. They also examine every selection of up to k wires in both versions of the extremal construction for k from one to six.
