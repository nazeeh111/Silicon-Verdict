# Can the same floating islands be canceled?

Yes, in these printed networks. This [follow-up plan](plan.md) came **after** the [original failed majority forecast](../). No prediction is retroactively changed. No submission or energy estimate follows. The [new transfer test](../shift/plan.md) is separate.

## Strict winners

Each column counts choices proved on the 65,280 changing words. All 256 unchanged words per assignment abstained. No method certified a wrong sign or a wrong winner. One pass of the paired update settled the primary winner in every case. Some losing alternatives remained unordered. Four passes was the first tested setting to order all pairs in both assignments. Three passes was not tested.

| Screen | Primary | Exchanged |
|---|---:|---:|
| Separate lower and upper bounds | 64,182 | 27,897 |
| Remove identical residuals | 65,263 | 62,637 |
| Separate corrections, initial | 65,264 | 62,749 |
| Separate, one update | 65,275 | 64,195 |
| Separate, two | 65,279 | 64,984 |
| Separate, four | 65,280 | 65,251 |
| Paired, initial | 65,279 | 65,257 |
| Paired, one | 65,280 | 65,276 |
| Paired, two | 65,280 | 65,279 |
| Paired, four | 65,280 | 65,280 |
| Solve changed components exactly | 65,280 | 65,280 |

In [exchanged word 56,865](exchange4-result.json) the paired interval after two rounds still includes zero. After four it lies between −0.000004613 and −0.000003659 fF. That proves the prior layout wins within this model. The relative perturbation needed to erase the gap is only about **0.514 parts per billion** under the stress model below.

## Derivation and controls

Use the notation of the [plan](plan.md). For a connected group, the optimum in the sum of independent stars is $Hx$. The remaining penalty is between zero and $x^\top H^\top K Hx$. In each unchanged group the two penalties are identical, so cancel both before placing bounds on the rest. This step does not assume that equal node names imply equal networks. It tests every weight, anchor and active terminal coefficient of the group. All uncanceled direct terms stay in the difference.

On a changed group use $W=A^{-1}F$ with $A=D+K$. There is no need to invert $A$ to bound $W$. At the largest entry of a solution $Ay=f$, the corresponding component of $Ky$ is nonnegative. Therefore $\max y\le\max_i f_i/D_i$. The minimum follows by negation. Repeat for $H-W=A^{-1}DH$. Intersect the two bounds on each column of $W$. Replace each row simultaneously using the nonnegative neighbor weights and intersect with its old range. This preserves the true solution at every update.

For $z_j=W_j x$ and $f_j=F_j x$, use $f_j=A_j z_j$ and symmetry. Expanding gives

$$
 (f_1-f_2)^\top (z_1+z_2)=
 f_1^\top z_1-f_2^\top z_2+z_1^\top(D_1-D_2)z_2 .
$$

The mutual matrix is shared. Subtracting the final term isolates the difference in corrections. This avoids enclosing two large uncertain corrections separately when their forcing and anchors differ little. The implementation intersects the two sets of coefficient bounds after folding the cross terms, then intersects the evaluated scalar intervals with earlier ones. For a negative signed monomial the endpoint order reverses. Only an interval strictly on one side of zero determines an order.

[The bound builder](bounds.py) never reads a label or a reduced solution. The [test harness](run.py) builds all cheap polynomials first. It computes a separate exact difference from dense inverses of changed blocks and checks every coefficient against full rational elimination. It also checks interval membership on every input, before awarding a sign. The full reductions in this experiment verify the method and are excluded from any proposed screening budget.

| Pair | Changed coupled groups | Complete terms on the two sides | Terms in exact difference |
|---|---:|---:|---:|
| 210 and 285 | 12 / 124 | 9,144 and 9,139 | 1,073 |
| 210 and 325 | 17 / 124 | 9,144 and 9,142 | 967 |
| 285 and 325 | 10 / 124 | 9,139 and 9,142 | 1,066 |
| Prior and revised | 16 / 136 | 9,201 and 9,200 | 923 |

The exact difference is a strong alternative for repeated queries. It has one coefficient per retained term and needs no iterative intervals. Large unchanged terms cancel there as well. These counts do not establish wall-clock savings. The sparse matched pairs, small connected groups and quasi-static boundary conditions limit transfer.

## Fragility

Let $s<t$ be the two smallest full scores at an input. Perturb every capacitor independently, including all common ones, within a relative box of radius $r<1$. For any fixed free voltages, nonnegative summands bound the perturbed score between factors $1-r$ and $1+r$ of the original. Minimization preserves this inequality. Increasing every weight of the winner and decreasing every weight of the runner-up attains both extremes simultaneously. Thus strict robustness holds exactly for

$$ r<\frac{t-s}{t+s}. $$

The same argument applies to the sums for a fixed choice over a workload, since those two coherent scalings attain the bounds on every word. Common scaling of all candidates would never change an order. No box here is a calibrated manufacturing distribution.

| Quantity in parts per million | Primary | Exchanged |
|---|---:|---:|
| Smallest radius | 0.004723 | 0.000514 |
| Nearest-rank 5th percentile | 26.896 | 1.205 |
| Nearest-rank median | 79.420 | 10.960 |
| Uniform workload, fixed fill | 86.498 | 9.493 |

All counts at the eight preselected radii were resolved with outward bounds. At 10 ppm, 64,644 and 35,666 changing words retain strict winners. At 100 ppm, 21,585 and zero do. A certified nominal answer alone is weak evidence of a reliable design decision. [All thresholds and unrounded enclosures](radii.json) are expressed with a radius unit of $10^{-15}$ and threshold keys in ppb.

## Reproduce

The first two commands work without a PDK. For the final loop install the [pinned typical Liberty files](../training.md#recover-the-selection) and a C++17 compiler.

~~~sh
python3 -Bu -m manufacturing.toggles.paired.limits
python3 -B -m unittest manufacturing.toggles.paired.test_bounds manufacturing.toggles.paired.test_limits
for layout in four exchange4; do
  python3 -Bu -m manufacturing.toggles.paired.run "$layout" --out build/toggles/paired
done
~~~

[Primary](four-result.json) · [Exchanged](exchange4-result.json) · [Primary masks](four-signs.bin.gz) · [Exchanged masks](exchange4-signs.bin.gz). Decoded bytes are ordered by ascending input word, candidate pair in protocol combination order and the stages array. Byte 0 favors the first candidate, 1 abstains and 2 favors the second. Only the exact comparator may use the coupled solves to decide.
