# First workload that can change the mask choice

[Adjust the workload](https://nazeeh111.github.io/Silicon-Verdict/repeats/) · [Six-page proof](../../../output/pdf/workload-boundaries.pdf) · [LaTeX](../../../paper/mixture/workload-boundaries-source.tar.gz) · [Exact fractions](thresholds.csv) · [Initial results](counts.md) · [Precalculation plan for the refinement](https://github.com/nazeeh111/Silicon-Verdict/blob/89cae4268155dd60dc0e2307bbd5efb97e61cea2/manufacturing/toggles/mixture/refinement.md) · [Linux rerun](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50574245032)

These are conditional comparisons on extracted models. Each layout is fixed for one workload. Start once from each of 65,536 prescribed initial states. Add **up to** $k$ isolated replays, in any proportions. Apply a common fractional change of up to 1% on each matched edge and a separate multiplier within 25 ppm on each edge of each layout. Hold all multipliers fixed across the entire workload. The [registered test](plan.md) at 16,384 extra launches favored West on both assignments. The later analysis asked how far that guarantee extends.

| Assignment | Last guaranteed West | First possible East | Share at reversal, rounded up | Repeated word | West excess at this witness ≥ |
|---|---:|---:|---:|---:|---:|
| Mixed | 46,426 | 46,427 | 41.4664% | [4,794](https://nazeeh111.github.io/Silicon-Verdict/toggles/?pair=mixed&mode=winner&word=4794) | 0.179851 fF |
| Swapped | 24,300 | 24,301 | 27.0502% | [6,558](https://nazeeh111.github.io/Silicon-Verdict/toggles/?pair=swapped&mode=winner&word=6558) | 1.021470 fF |

The last column is a lower bound on a **sum** over the complete reversing workload. The word links show the nominal isolated launch. A reversal at a limit means one permitted workload and one fixed perturbation suffice. Other workloads at the same limit can still favor West. The error boxes have no associated probability. Neither a process tolerance nor a measured energy or speed difference follows.

## Why the integer is determined

1. The [first screen](reader.py) checked all 65,536 directions in each assignment. At any fixed error vector, the lowest margin on the simplex occurs at no repeats or all repeats on one word. Of 30 cells, 11 admit an East win even without repeats, eight already had adjacent positive and negative tests and 11 had a gap. In each gap the original proof rules out every word except one through the old adverse endpoint.
2. For the remaining word, [rebuild the terminal moments](network.py). A launch contributes the outer product of its signed terminal vector. The exact sum plus $k$ times the repeated outer product preserves every aggregate squared drop at any common perturbation. The independent reader checks the signed input bits and their contractions against the old bounds.
3. On each floating component [solve for reference voltages](component.py) by fraction-free elimination. Enclose the change in East drops and the difference between West and East changes. If a derivative keeps a sign throughout a face of the box, fix that coordinate at a minimizing endpoint. A new feasible reference gives an upper bound. Substituting East's voltage change as a trial change for West gives a lower bound. Residual ranges are included even when the signs of individual derivatives remain undecided.
4. The [second reader](inspect_faces.py) uses rational star–mesh elimination. It checks the original population, retained word, inclusion bounds, face reductions and feasible witness. The largest guaranteed budget has a positive lower margin for every direction. At the next integer a feasible perturbation gives a strictly negative margin. The budget sets are nested, so these two signs settle the full interval. The 22 endpoint calculations resolved 659 previously open integers in the same data. No new launch or hardware observation entered the refinement.

## Reproduction

Use Python 3.12 or later at the repository root. Node checks the interactions and follows the witness links through the word explorer's query parser.

~~~sh
python3 -Bu manufacturing/toggles/mixture/reader.py
python3 -B -m unittest -v manufacturing.toggles.mixture.test_mixture manufacturing.toggles.mixture.test_faces
for mode in mixed swapped; do
  python3 -Bu -m manufacturing.toggles.mixture.inspect_faces "$mode"
done
python3 -B -m manufacturing.toggles.mixture.matrix
node test/repeats.cjs
~~~

To recompute the original moments and all endpoint certificates, first [rebuild the original inputs](README.md#reproduce-and-inspect), then compare the regenerated data with the saved bytes.

~~~sh
for mode in mixed swapped; do
  python3 -Bu -m manufacturing.toggles.mixture.network "$mode"
  python3 -Bu -m manufacturing.toggles.mixture.turnover "$mode"
done
~~~

The [Mixed](mixed-turnover.json) and [Swapped](swapped-turnover.json) files give signed integer lower and upper bounds divided by their respective scales. Their gzip companions store all reference faces, in component order. Each character is "." for a zero coordinate or an unfixed interval, in the probe and accepted columns respectively. The signs "+" and "−" denote upper and lower endpoints. The saved SHA-256 of the command sequence covers the ordered projected edges. Identical components take the positive common endpoint together. The CSV gives exact rational lower bounds on the witness excess in summed fF. An empty last-guarantee field means a reversal is feasible at zero. Run the matrix command with `--write` to regenerate the CSV and the standalone HTML file. The proofs, tests and publications all leave fabrication on hold.
