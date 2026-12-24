# The full-adder result did not transfer

[Rule fixed before testing](https://github.com/nazeeh111/Silicon-Verdict/blob/c2ea847e7bcdd54059e21251094c5ea8b477fdb7/benchmark/sparse/orbits/plan.md) · [257 exact references](https://github.com/nazeeh111/Silicon-Verdict/tree/b2a5eb24791ff8008f73a3f15fe5c800559011b8/benchmark/sparse/orbits) · [Search job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51634528465) · [Raw record](https://github.com/nazeeh111/Silicon-Verdict/tree/504e50bf5fadacadbaa6a63dc9ed575ca4d4df1c/audit/sparse/records) · [First costs by class](records/first.csv) · [Scores](records/scores.json)

Repeating some truth rows more often [rescued a specific full adder](../weights.md). It **lost nine minimum-cost solutions on net** on different functions. In the registered paired comparison, changing uniform multiplicities of two to three copies for input 0 low and one copy for input 0 high gained 12 minima, lost 21, kept 116 and missed in both conditions on 108 classes. Weighting solved two classes that the uniform control missed and missed five that the control solved. Among their 250 common successes the first price fell 34 times, rose 46 times and tied 170 times.

## What was held out

Start with two nonconstant, nonliteral three-input outputs that differ even up to complement. Together they must depend on all inputs. After normalizing output signs and ordering, 7,596 pairs remain. A common permutation and independent negation of input signals induce 48 transformations. We remove the entire full-adder class (four normalized pairs). All 257 remaining classes receive equal weight. Each test instance is one hash-selected presentation per class. [A second implementation](test_frame.py) uses only adjacent swaps and single-bit flips to check coverage and disjointness.

These classes were held out from our decision to test the weighting rule. Overlap with training by the upstream project is unknown. This is a census of the defined classes with one presentation per class. No independent task distribution or sampling uncertainty over presentations is asserted.

## All 2,827 searches

The first returned program counts. A miss counts against both solved and optimal. The [program record](records/trial.json) retains every returned candidate. The state count is the number of search states evaluated by the scoring routine. It excludes tensor shapes and scoring cost. The final two rows are combinations of the existing searches.

| Search | Rows | Beam | Solved | Minimum | States |
| --- | --- | ---: | ---: | ---: | ---: |
| Sparse | Uniform | 12 | 255 | 137 | 12,112 |
| Sparse | Weighted | 12 | 252 | 128 | 12,271 |
| Dense | Uniform | 12 | 252 | 128 | 12,555 |
| Dense | Weighted | 12 | 247 | 127 | 12,775 |
| Shift | Uniform | 12 | 256 | 139 | 12,000 |
| Shift | Weighted | 12 | 250 | 132 | 12,216 |
| Compatibility | Uniform | 12 | 171 | 96 | 15,240 |
| Compatibility | Weighted | 12 | 171 | 96 | 15,240 |
| Sparse | Original | 12 | 255 | 137 | 12,112 |
| Sparse | Original | 24 | 257 | 159 | 20,394 |
| Sparse | Opposite weighting | 12 | 249 | 126 | 12,424 |
| Sparse | Original + uniform | 12 + 12 | 255 | 137 | 24,224 |
| Sparse | Original + weighted | 12 + 12 | 257 | 149 | 24,383 |

Keeping the cheaper of original and weighted changed 36 choices including two recoveries from a miss. The larger single beam reached ten more minima with 3,989 fewer evaluated states. The two-search rule still reached six minima missed by that larger beam and lost sixteen. The shifted expert routing also reached two more minima than the trained routing in the matched uniform search. These results do not support a general recommendation to weight the rows or a superiority claim for learned routing. Inference used the same clock-independent Boolean grammar throughout. No timing cost or measured energy appears in any of these scores.

## Why the reference costs are exact

Signed two-input AND costs 10, two-input XOR costs 17 and inversion and fanout are free. Each gate adds a truth column. Constants and duplicated columns can be removed. We compare with programs of unrestricted depth.

* The C++ search stores the least cost of each set of available columns up to the 48 input transformations and free polarity. It considers every pair and operation. If the next answer could improve a known price, it must still add one gate for any missing output. A future pair with neither member already present needs at least two new gates. These lower bounds permit pruning. Every program fitting a state has the same legal continuations up to renaming. [The recorded table](minima.txt) uses a ceiling of 84. A second pass at 70 gave identical prices.
* The [witness builder](witness.py) finds one simultaneous input transformation to the assigned presentation, recovers a topological gate order and checks the actual costs and both outputs for all eight rows. This gives an upper bound for each case. Prices range from 20 to 70.
* The [independent lower-bound checker](fixed.py) keeps fixed input names, both polarities and every reachable price below 60, without taking a quotient by the input transformations. A cheaper program would cost at most 69. Its last useful gate must produce one target while the other is already present. Removing it leaves cost at most 59. The checker visits all 316,634 reachable prefix sets counted separately by price, tries both operations on all pairs and rejects a cheaper completion. No target failed. Inflating the adder reference to 65 gives a counterexample at 64.
* In the CSV, each output byte lists its truth table from the least significant bit up. A blank denotes a miss. The [executable witnesses](witnesses.json) include the excluded full adder last as a positive control. Its result does not enter any test score.

## Reproduction

From a clean checkout run the standard-library checks with Python 3.12 or later. Add `--raw --fetch` to the score command to verify the public evidence commit. To regenerate the C++ candidates use a compiler supporting 128-bit integers. The second proof uses only Python. For new inference use the manual `process-sparse-orbits` stage described in [the execution notes](../execution.md).

```sh
python3 -B -m benchmark.sparse.orbits.frame
python3 -B -m benchmark.sparse.orbits.judge --lower
python3 -B -m unittest benchmark.sparse.orbits.test_frame benchmark.sparse.orbits.test_scores
d=benchmark/sparse/orbits
mkdir -p build/three
c++ -std=c++17 -O3 "$d/enumerate.cpp" -o build/three/enumerate
build/three/enumerate 84 > build/three/answers.txt
cmp build/three/answers.txt "$d/minima.txt"
```
