# Which comparison should we run next?

You need one circuit within a specified percentage of the lowest cost. Some comparisons are expensive. Two results have already arrived. One test was lost. **Which remaining comparison is worth buying, and when can you stop?**

Use this tool to plan or audit comparisons within a single matched experiment. It needs only the available tests, their effort and credible bounds on what each report means. It can use an incomplete schedule, repeated opportunities, previous results, missing measurements and unflagged mistakes. It never assumes the simulator was right. The answer includes a machine-checkable strategy or a concrete reason to abstain.

## Try an interrupted run

Run from this directory with Node 22+ and Python 3.12+. Both programs use only their standard libraries. The commands write new files in the current directory. Use a fresh output name on each run.

~~~sh
node plan.cjs --losses 1 --proof remaining.json partial.csv
python3 -IB check.py --losses 1 partial.csv remaining.json
~~~

Row 1 names Direct over Signed. Row 7 was lost. Compare **Direct with Recoded** in row 3 next. That costs two units. Up to ten additional units, including those two, suffice against any allowed answers. No adaptive procedure can guarantee success for nine. The least expensive panel fixed in advance costs twelve. The four units spent on rows 1 and 7 are sunk.

Make a working copy of the CSV. Record `left` or `right` in the last cell of the requested row, or `lost` if no inequality can be established. Rerun with the same budgets and fresh proof name. The solver can start from an arbitrary valid history. Count losses against the original allowance, including earlier losses. Exceeding it voids the guarantee. Do not delete a lost test or silently loosen a bound.

~~~sh
node plan.cjs --new Direct Signed Binary Skew > fresh.csv
node plan.cjs --proof strategy.json fresh.csv
python3 -IB check.py fresh.csv strategy.json
node plan.cjs --errors 1 --losses 1 --proof repeated.json repeat.csv
python3 -IB check.py --errors 1 --losses 1 repeat.csv repeated.json
~~~

**Before using a real input**, establish functional interchangeability and one positive cost per option under one condition. Lower is better. Required period at a fixed workload or energy per correct result are examples. Keep the device, temperature, rails, stimulus, placement policy, treatment of failed outputs and score definition fixed. A shared unknown multiplicative scale cancels. Drift between acquisitions, biased instruments or pooling different chips can break the interpretation. The software cannot verify those assumptions. Use independent calibration and the experiment's separate safety and approval process. No device is accessed here.

## Input contract

Supply plain CSV or tab-separated rows with this header. No quoting or thousands separators. The menu must include every option to be protected. Keep unused rows.

~~~csv
left,right,margin_ppm,cost,result
Direct,Signed,6000,3,left
Direct,Recoded,6000,2,
~~~

* Use 2–12 distinct names and up to 64 rows. Each name starts with an ASCII letter or digit. Use at most 40 characters from letters, digits, spaces and `_ . ( ) + / -`. Names that differ only by case are rejected.
* `cost` is the effort to obtain this comparison, an integer from 1 to 1,000,000. It is separate from the physical quantity being minimized. Repeated tests require distinct rows. A lost attempt also costs effort.
* The row margin and `--limit` are integer parts per million (ppm) from 0 through 10,000,000. Divide ppm by 10,000 to get percent. For example 10,000 ppm is 1% and the default limit of 20,100 ppm is 2.01%. Set these before observing results.
* A report naming $i$ over $j$ at margin $r$ means $C_i\le(1+r/10^6)C_j$. When both answers are valid, either can arrive. This remains true for exact ties. With simultaneous hard intervals, for example, $U_i\le(1+r/10^6)L_j$ supports naming $i$. If neither direction is supported, record a loss. A noise standard deviation alone supplies no hard bound.
* `--errors` allows 0–2 arbitrary erroneous reports. `--losses` allows 0–64 unavailable rows. Both default to zero, apply to the whole experiment and can be adversarially dependent. No probability is assigned to a guarantee. The input is a conditional model of answers. If its constraints are unjustified, abstain.
* `plan.cjs` returns status 0 for a choice or plan, 2 for an obstruction or unresolved search and 1 for malformed input or output failure. `check.py` verifies a claim against the separately supplied menu **including its exact results** and budgets. It returns 0 for a proved claim, including a proved obstruction, 2 for verified current bounds with search incomplete and 1 for rejection. Treat a rejected proof or failed process as no decision. The checker does not authenticate the observations or their dates.

## What would make an impossible decision possible?

~~~sh
node plan.cjs --limit 20099 --repair --proof why.json menu.csv
# The expected exit status above is 2. The original target stays blocked.
python3 -IB check.py --limit 20099 menu.csv why.json
~~~

With all six 1% comparisons, a 2.0099% target can fail even after all tests. Give unused tests a common margin cap of **9,999 ppm** and the decision becomes possible. A cap of 10,000 fails. No single additional comparison can fix this example, even at perfect precision. The first attainable integer target under the original menu is 20,100 ppm. This last option changes the objective.

Try `interrupted.csv` at the default limit. Two unconnected pairs have been compared. Even unlimited tolerance cannot guarantee a choice. One North–West comparison with a margin up to 10,000 ppm suffices. The example charges one unit. `cycle.csv` at 20,099 ppm demonstrates a different problem. Earlier reports cannot be retroactively sharpened. An additional First–Second measurement at 9,999 ppm suffices.

The repair search changes one assumption at a time. It caps **unused** margins at the smaller of the old value and the proposed cap, tries one new unit-cost row on existing options with margin at most the target, or searches for the smallest relaxed target. Increasing a margin only enlarges the set of costs compatible with a report. Increasing the decision tolerance only enlarges the set of acceptable choices. The verifier checks adjacent integer boundaries, or a domain endpoint, and reconstructs each change from the original. One successful extra row proves one new row is enough and zero is insufficient. This is an example pair, with no claim about the best price or pair across a wider market. When no pair works the proof covers every pair at zero margin. A search limit produces an unresolved entry. A proposed change is never a measurement.

## What the proof means

Let $q_k=1+r_k/10^6$ for test $k$. For each report draw an arc from the named option to the other one and label it $q_k$. Ignore unavailable rows. For a set $E$ of reports treated as erroneous, remove their arcs. Let $D_E(i,j)$ be the smallest product of labels along any directed path from $i$ to $j$. A missing path has value infinity. The empty path has value one. The worst relative excess for choosing $i$ is exactly

$$
R_i=\max_{|E|\le b}\max_j D_E(i,j)-1.
$$

Multiplying inequalities gives the upper bound. For tightness, fix $j$ and set $C_v=D_E(v,j)$ on vertices that can reach $j$. The triangle inequality for products then gives every required comparison and $C_j=1$. Assign each unreachable vertex the same sufficiently large cost. There is no arc from an unreachable vertex to a reachable one. Letting that cost grow proves unboundedness. The worst case can differ for each proposed choice. Removing extra constraints cannot lower a worst case, so enumerating exactly the smaller of $b$ and the number of reports is sufficient.

All legal answer strings have at least one realization because all costs could be equal. A blocking completion is one full sequence of answers for which no option is safe. Any adaptive strategy can be answered by its restriction to the tests asked. More information only shrinks the compatible set. Thus even a strategy that stops early can be defeated. The JSON includes attainable cost vectors normalized by a common denominator and the omitted report indices. They illustrate possible explanations, never inferred device values.

At history $s$, stop with value zero if some option is safe. Otherwise the least worst additional effort is

$$
V(s)=\min_{k\ {\rm unused}}\left[c_k+\max_{a\ {\rm allowed}}V(s\cup\{k\mapsto a\})\right],
$$

with infinity for an empty minimum. Each `tree` node gives a test or choice, with every permitted reply checked. A second object, `refusal`, refutes every affordable first action at one less than the claimed optimum. A counting shortcut works because every option but the returned one needs an incoming arc. Each comparison can supply at most one. If still unsafe, at least one new usable answer is required. An adversary can expend the remaining loss allowance first. Charge the cheapest possible required rows.

A fixed panel pays for all its tests irrespective of answers. A panel containing all tests used anywhere in a successful strategy suffices by restriction. Other panels are checked by enumerating their possible answers. Any subset of a failed panel also fails. Among options without a single incoming arc, every pair requires at least $1+2b+e'$ direct tests with margin at most the target, where $e'$ counts remaining losses. Otherwise make every outsider equally expensive and put the two options just beyond the target ratio but inside every looser margin. Lose up to $e'$ tight tests, split the remaining tight votes into two groups of at most $b$, and swap the true costs. Both orders can give the same reports. No other option is acceptable. Summing the cheapest required rows over disjoint pairs gives a fixed-cost lower bound.

The planner uses integer products and shortest paths. The independent Python reader uses rational all-pairs closure. Integer ppm bounds are rounded **up**, after exact decisions. CSV row numbers in the instructions start at one. JSON test indices and option indices start at zero. History uses `.`, `L`, `R` and `X` for unused, left, right and lost. The full search considers up to twelve unused tests with a work ceiling. For larger menus the solver tries a pair obstruction or a bracket of undefeated options, verifies every leaf and requires matching lower bounds for both costs. If neither succeeds, the current bounds remain available but the optimum may be unknown. In the 11-option complete example with 1% margins and a 40,605 ppm limit the verified costs are 10 adaptive and 55 fixed. The bracket has 2,047 nodes.

## Checks and results

~~~sh
python3 -B test_next.py -v
python3 -B unfamiliar.py
python3 -B replay.py
~~~

The [plan](plan.md) was committed [before running the study](https://github.com/nazeeh111/Silicon-Verdict/commit/66d0ea2544d1e9b4c05b234e9945f34477bd8269). All archive outcomes already existed. The generated cases are now regression data. Neither source is a prospective physical validation.

* [96 independently generated menus](unseen.json) included missing pairs, repeats, mixed precision, unequal effort and earlier results. A separate recursive solver enumerated simple paths, actions and fixed plans on small cases. Sixteen allowed immediate choice, 21 required testing, 59 were impossible. No discrepancy or work limit occurred. On the feasible cases, sums of the minima were 159 adaptive and 232 fixed. Seven had a strict saving. These are artificial menus without population weights.
* [5,594 retrospective cost vectors](replay.json) generated [67,128 decisions](decisions.csv.z) from four policies and three reply modes. The six-test, equal-price case required three adaptive comparisons. A balanced bracket **tied** that guarantee at the same effort. A running champion also took three. It could lack a certificate on 576 of 4,908 conditional timing vectors, 48 of 340 reference menus and 162 of 340 disagreement menus. No policy exceeded 2.01% on any admissible path in this archive. The six static timing vectors all yielded zero excess. A constructed vector $(1,1.01,1.01^2,1.01^3)$ with the challenger named at each step shows how a running champion can actually lose 3.0301%.
* The timing inputs are [routed estimates](../fourpair/estimates/probes.csv), two placements and three corners for each of 818 conditional probes and one static profile. The separate [external measurements](../../external/shortlist/) are derived from Tim Strobel, DaRUS V1, [doi:10.18419/DARUS-5866](https://doi.org/10.18419/DARUS-5866), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). At fixed supply the comparison quantity is $|I|/f^2$ for each of 2,720 historic oscillator readings. All binary replies were simulated. No precision, failure or transfer assumption has been validated on new hardware.
* `decisions.csv.z` is a zlib stream of ASCII CSV. `exact` uses the lower cost, breaking ties by earlier index. `adverse` names the more expensive side where permitted. `worst` selects a largest realized excess over all legal replies to the same vector. For that mode `uncertified` means at least one legal branch lacked a certificate, possibly a different branch. Decisions are exact. Stored excess is rounded to parts per billion. The reader regenerates the rows and compares every byte and the summary.

## Related methods

[Ajtai, Feldman, Hassidim and Nelson](https://arxiv.org/abs/1501.02911) and [Acharya et al.](https://jmlr.org/papers/v19/17-165.html) study selection with imprecise comparisons. A common multiplicative margin becomes an additive tolerance on a log scale. [Minimum and Maximum against k Lies](https://people.inf.ethz.ch/hoffmann/pub/pre/hmoz-mmakl-10.pdf) studies bounded unflagged errors. [Cicalese, Laber and Saettler](https://proceedings.mlr.press/v32/cicalese14.html) study test costs in decision trees. The contribution offered here is a reproducible planner and proof reader for the particular combined decision above. No priority claim or performance advantage over an optimal bracket follows from these checks.
