# Can a few repeated operands change a mask choice?

In both assignments West retains the lower modeled score when an arbitrary **20% of the final launches** are extras, at one percent shared error and 25 ppm of separate error. This is a result on [four isolated fill translations](../shift/inputs.md). The [advance plan](https://github.com/nazeeh111/Silicon-Verdict/blob/2cd3263585e013da78fe43f900b3cde5506487ed/manufacturing/toggles/mixture/plan.md) used previously analyzed hardware models. No chip was powered. No frequency, joules, process yield or readiness follows.

[Interactive thresholds](https://nazeeh111.github.io/Silicon-Verdict/repeats/) · [Final integer bounds](turnover.md) · [Original 30 conditions](counts.md) · [Mixed](mixed.json) · [Swapped](swapped.json) · [Linux reproduction](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50566988201)

The [follow-up](turnover.md) finds the first possible reversals at **46,427** repeats in Mixed and **24,301** in Swapped for the 1% and 25 ppm condition. It resolves every integer between the bounds below. Both calculations use the same launches and extracted networks.

## Choose the layout once

Perform a full sweep of 65,536 launches, then add any multiset of up to $k$ repeated launches. Each trial starts from its prescribed initial state. The extra share is $k/(65{,}536+k)$. Hold the physical layout, shared perturbation and differential perturbation fixed over the whole sweep. The metric is the sum of signed quadratic capacitance scores in fF. For the registered 20% test, $k=16{,}384$.

| Assignment | Guaranteed West through | Reversal at | Extra word | Undecided counts |
|---|---:|---:|---:|---:|
| Mixed | 46,386 (41.4449%) | 46,468 (41.4879%) | 4,794 | 81 |
| Swapped | 24,262 (27.0184%) | 24,338 (27.0802%) | 6,558 | 75 |

At the guaranteed endpoints the respective lower margins are above 0.308 and 0.652 summed fF. At the opposing endpoints a single common sign pattern per case yields upper margins below −0.890 and −0.641 summed fF. The percentages round outwards. This table records the registered method's resolution. At 50 ppm of separate error and 1% shared error the Swapped order can change even at $k=0$.

With both radii zero the first reversals occur after **132,125** extra launches of word 4,794 in Mixed and **91,681** of word 23,709 in Swapped. The preceding integer retains a strict West win for every multiset of that size. The second prediction, reversal within 262,144 extra launches, holds for both assignments. The worst nominal launch for Swapped differs from the one at 25 ppm.

## Why one repeated launch suffices

Fix a permitted vector of errors. Every word's contribution to East minus West is then constant. The weighted sum is affine in the extra counts. On the simplex of nonnegative counts summing to at most $k$, a minimum occurs at no repeats or $k$ copies of one launch. These vertices are integer workloads. Checking all vertices for all perturbations certifies the entire simplex, including fractional weights. A single counterexample vertex needs only one permitted perturbation.

For fixed terminal voltages the score is a minimum of sums of squared drops with nonnegative coefficients. Increasing a capacitance cannot lower the minimum. Uniformly scaling the coefficients scales the minimum and leaves floating voltages unchanged. The adversary may therefore use $1-d$ on every East weight and $1+d$ on every West weight at the same time. The other multiplier, $1+u_e$, is shared across matching edges.

The edge coefficient of the shared change is $J_e=(1-d)g_{Ee}-(1+d)g_{We}$, where each $g$ includes the base sweep plus the repeats. Sum these terms by edge before taking absolute values. The [lower and upper bounds](plan.md) retain the second-order loss on the differing floating components. On identical components $J_e=-d(g_{Ee}+g_{We})$. Their contribution persists when $d>0$. Uniformly taking $u_e=+r$ there is feasible and makes the voltage displacement zero. Taking opposite signs on a matched edge for different launches would violate the experiment.

The screen uses $\|J\|_1\leq D_0+d(S_E+S_W)$ on an extra launch and the triangle inequality against the aggregate. An anchor witness bounds the search interval. Words outside the retained list certify West all the way through that interval. The remaining lower bound is concave in the number of repeats because it subtracts a sum of absolute-value upper bounds. The adverse endpoint uses a magnitude lower bound on each coefficient, setting the sign to zero on intervals straddling zero. Taking the better of that adverse corner and zero common perturbation gives a concave upper envelope. Both zero-count signs are checked before searching.

## Reproduce and inspect

From the project root, run these checks using Python 3.12 or later.

~~~sh
python3 -Bu manufacturing/toggles/mixture/reader.py
python3 -B -m unittest -v manufacturing.toggles.mixture.test_mixture
python3 -B -m manufacturing.toggles.mixture.table
~~~

The reader validates saved endpoints on a different integer scale, reconstructs the screened population, tests the lower margin on every retained launch, and checks the upper witness and the corner digest. It checks the signed state identifiers against their original pins. The [rebuild](build.py) additionally derives the stimulus from the gates and recomputes the branch responses. Use the [input instructions](../shift/inputs.md) for the pinned libraries, then run both commands or the manual [complete workflow](../../../.github/workflows/toggle-training.yml).

~~~sh
for mode in mixed swapped; do
  python3 -Bu -m manufacturing.toggles.mixture.build "$mode"
done
~~~

The [Mixed](mixed-edges.json.gz) and [Swapped](swapped-edges.json.gz) gzip files contain JSON. Read endpoint keys in array order. Each row gives West low, West high, East low and East high in units of $1/(5\times10^{13})$ fF. The sum rows refer to one complete sweep. Numbered rows give one extra launch. Add $k$ copies before applying differential multipliers. For the upper witness encode negative, positive and uncertain $J_e$ as bytes 1, 2 and 0 respectively. The commands are $+r,-r,0$. A null digest selects zero shared perturbation everywhere. Otherwise the omitted identical components take $+r$. Divide a receipt margin by its precision and then by the score scale to recover summed fF. Absolute margin sizes are conditional on the simultaneous-step model.
