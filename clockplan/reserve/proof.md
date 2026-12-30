# How the calibration guarantee is checked

[Run the tool](README.md) · [Implementation](reserve.py) · [Tests against exhaustive enumeration](test_search.py)

## What is being optimized?

Each case has a positive integer weight and a finite list of closed intervals in programmed period. The underlying menu is finite. It may have gaps. One observation means collecting all runs in a case and clock group at one permitted request. The upstream planner produces the intervals and decides which cases are blocked. The optimization keeps the full original denominator.

Select a set of distinct requests that includes the retained settings, subject to a total setting budget. Collect the matching observations before the rejection is known. The rejection discards all observations with requests inside one closed interval of width B, everywhere in the experiment. B is nonnegative and expressed in integer femtoseconds. Its left endpoint may move continuously. A case remains complete if every required interval still has at least one collected request. The assignment within a group may change among surviving hits.

Write N for weight before rejection, M for the smallest complete weight left over all rejections, and F for the weight of the intersection of the complete sets across those rejections. Then F ≤ M ≤ N. For example, two unit cases at distinct fixed periods retain a total of one under one lost preset, yet either case can be lost. In that example M = 1 and F = 0.

The ranking of a schedule uses three integers in order. A later column breaks ties in all preceding columns.

| Policy | First | Second | Third |
|---|---|---|---|
| ordinary | N | M | F |
| survivors | M | F | N |
| fixed | F | M | N |

Fewer settings break remaining ties. The forward search supplies a deterministic witness. The reverse search checks the three scores and minimum length. The ordinary policy uses different tie rules from the original planner, which also considers delivery tolerance. The original settings are separately replayed exactly as imported.

## One loss search takes only a finite number of positions

Any rejection that removes settings removes a consecutive block in sorted order. Shift its left endpoint to the first removed request. This still removes the entire block and may remove more. Removing more can only decrease the set of complete cases. Thus one left anchor per request suffices for both M and F. The symmetric argument anchors the right edge at the last removed request. An empty schedule yields three zero scores. The witness ledger shows the left anchors, including redundant ones.

The forward scorer packs interval hits into columns of an integer. Each case has one bit in each column, with repeated copies of its last obligation if necessary. Within each loss scenario it joins the prefix and suffix of surviving observations by bitwise union. To get complete cases it intersects obligation columns. For F it may intersect scenarios before intersecting columns because the two intersections commute. This tests the existence of a surviving hit in each scenario. It does not require the very same hit to survive all scenarios.

## Why the two finite schedule searches are exact

**Forward.** Partition the programming axis at every lower bound and immediately after every upper bound, splitting retained settings into singletons. Each resulting cell has constant interval membership. Discard requests hitting no obligation unless retained. Given an increasing schedule, process it from left to right. Within its cell slide each free request as far left as possible while maintaining strict order and preserving every previous distance that exceeded B. Those requirements impose only lower bounds. The original position remains feasible because previous requests moved weakly left. A retained request stays at its singleton.

The smallest feasible point is the first legal menu point in the cell after the previous request, or the first legal one strictly more than B past an earlier request. The search tries those boundaries, including nonadjacent earlier requests. It retains distinct requests even when they cover exactly the same groups.

The slide preserves all hit memberships. Any pair that could not previously fail together still cannot fail together. Hence any block lost after the slide fits in a single old loss, by looking at its two extremes. No complete set can shrink in the worst case, and no previously protected case loses its protection. There is therefore an optimal representative among these candidates, at no higher setting cost. The enumeration includes all shorter schedules and every retained request.

**Reverse.** Starting at the right, move each free request weakly right while preserving its old hits, strict order, and every distance greater than B from later requests. It may gain hits. The largest admissible request is an upper endpoint, the predecessor of the next request, or the last legal point strictly more than B below a later request. The old request still works, since later requests have only moved right. A required request stays fixed. Untied requests covering no group are dispensable.

The reverse search uses the original unmerged case rows and right-anchored losses. It considers those upper bounds without accessing the forward partition. The same containment argument prevents a lower score. For both procedures it is sufficient to preserve pairwise separation in one direction. A pair that formerly failed together may become separable. The direct replay of the chosen schedule must match the reverse optimum in every ranking component or the analysis fails.

## Fewest observations for a chosen schedule

Consider one case. For each clock group let a and b be the smallest and largest matching requests. A rejection starting at s wipes out that entire group exactly when

~~~text
b − B ≤ s ≤ a
~~~

The interval is empty if the group's span exceeds B. The case fails on the union of these intervals over its groups. Removing unnecessary hits can only enlarge this failure set.

A group can use one observation at x exactly when the full interval from x − B to x lies inside the original case failure set. If no such x exists, two observations at the extremes reproduce the original group failure set. One is then insufficient, and zero would lose the no-rejection case. The choices can be made separately because the case fails on a union. Summing these group minima gives the smallest number of case and clock hits that preserves **each complete case at every band position**, including positions between integer femtoseconds. The checker keeps the intervals closed, so two failure intervals meeting exactly belong to the same component. It does not join intervals separated by a one-femtosecond opening.

The compact roster is conditional on the schedule and the width. Recompute it if either changes. If multiple observations can be acquired simultaneously, hits need not correspond one to one to acquisitions. No claim is made about minimum wall time or power.

## Boundaries of the evidence

The loss is one contiguous band of **programmed** periods. Multiple simultaneous failures, errors changing the timing bounds, voltage excursions and stimulus-dependent corruption can violate the model. This analysis shares the upstream CSV, timing models and assumptions. Its two searches provide independent combinatorial checks given that input. They cannot establish its physical truth, the origin of a file, or when predictions were frozen.

Robust selection under deletion has extensive prior research. See [Bogunovic, Zhao and Cevher](https://arxiv.org/abs/1802.07073) for the general non-submodular case. Here the loss is ordered by request period and each case needs all its interval groups. The worked examples and checks make no priority claim.
