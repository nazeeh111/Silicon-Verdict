# When a group of tests recovers the ranking

A single bit test never recovered both static winners in the [818-case study](README.md). A group of two tests does. Three are necessary to recover those winners with a strict 50 ps gap. Four recover the entire order with that gap. **No nonempty suite simultaneously recovers the two static leaders and places each copy above its static control ceiling**, even at zero extra margin. These statements describe the archived path estimates.

[Question fixed before the search](https://github.com/nazeeh111/Silicon-Verdict/blob/cd101107f7e31ce7b69e287a255cc2195007f3b4/bench/fourpair/suite-plan.md) · [Deletion records](estimates/suites.json) · [Independent constraints](estimates/proof.json) · [Control limits](estimates/clearance.json)

## A common suite for all six contexts

Each probe specifies `A`, an initial byte `Q` and one output bit. Its identifier encodes `A + 256Q` followed by the bit. Use the same set everywhere. For each method take the largest conditional required period over the suite and its two copies in that assignment. Compare with the static order using the largest required period over **all eight endpoints** on each copy. The slowest targeted path can differ across methods and probes. A successful suite answers only the selected-bit question. A threshold for every output byte would be a different experiment.

| Target, ignoring controls | Minimum probes | One minimum suite | Smallest lead for that suite |
|---|---:|---|---:|
| Both winners, positive gap | 2 | 61-3, 534-3 | 8.530 ps |
| Both winners, gap over 50 ps | 3 | 61-3, 122-4, 534-3 | 68.113 ps |
| Entire order, positive gap | 3 | 61-3, 122-4, 534-3 | 33.955 ps |
| Entire order, gap over 50 ps | 4 | 61-3, 122-4, 534-3, 3035-3 | 50.157 ps |

The greatest attainable minimum lead for the two winners is 70.561 ps with 61-3, 122-4 and 2974-3. The full-order witness in the last row attains its maximum. The threshold corresponds to separate opposing 25 ps perturbations. Its remaining 0.157 ps is arithmetic headroom in a model and gives no usable instrument specification.

## Proving that no smaller suite works

For a required faster method $a$, slower method $b$ and integer minimum lead $d$ in femtoseconds, every selected probe $p$ must have some selected witness $q$ with $b(q)\ge a(p)+d$. These implications are necessary and sufficient for the maximum of $b$ to exceed or equal the maximum of $a$ plus $d$. A single witness can serve multiple constraints. The smallest allowed positive lead is 1 fs. The strict 50 ps test uses 50,001 fs.

The [first search](suites.py) drops impossible members until it reaches the greatest solution or the empty set. It records which probes leave at each round and how many fail each first violated constraint. The [second](certificate.py) independently reconstructs all 48 lane entries per probe from the original queries. It generates Boolean implications, propagates impossible choices and searches by increasing cardinality. There are 126 distinct profiles among 818 identifiers. Identical profiles can share a Boolean variable. Duplicating one never changes a maximum. A separate Boolean cardinality check asks whether any smaller solution exists. These are finite design checks on known data. This group search was specified after the single-probe results became available.

## What blocks the observation?

Require the maximum over selected probes in **each of the eight individual copies** to exceed that assignment's held control ceiling by more than 50 ps in each corner. This gives 48 constraints. The full menu reaches just 47.499 ps for address 12 in the exchanged fast layout. With this control screen the greatest leader gap in the typical corner alone is 21.913 ps. In the slow corner alone it is 34.568 ps. Both fail the 50 ps comparison.

After the fixed search, we evaluated every tradeoff between control clearance and the gap to the static leaders. The two columns below are the worst comparisons over all six contexts and all 48 copy and corner combinations, respectively. Higher is better in both columns. These are all non-dominated points.

| Minimum gap to the static leaders | Minimum clearance above controls |
|---:|---:|
| −36.931 ps | 47.499 ps |
| −21.741 ps | 37.190 ps |
| −7.191 ps | 18.393 ps |
| 70.561 ps | −23.972 ps |

For any specified leader gap the greatest admissible set also maximizes every copy's clearance, since adding probes cannot decrease its largest period. Raise the required gap to one femtosecond above the attained gap of that set and repeat. This covers every breakpoint. The best simultaneous margin is −7.191 ps for retaining both leaders and −23.972 ps for the whole order. Both are negative. Failing this test cannot show that a chip would fail.

## A design target, conditional on unchanged data paths

Restricting the menu to the probes compatible with the robust winners reveals four problems, all in the exchanged assignment. These are the reductions needed in a hypothetical control ceiling if every arithmetic estimate stays fixed. The same four constraints limit the full-order test.

| Corner | Address | Best clearance | Reduction for strict 50 ps |
|---|---:|---:|---:|
| Fast | 12 | 47.499 ps | 2.502 ps |
| Fast | 9 | −16.115 ps | 66.116 ps |
| Typical | 9 | −7.916 ps | 57.917 ps |
| Slow | 9 | −23.972 ps | 73.973 ps |

A uniform 73.973 ps reduction would meet that **model** threshold. Rerouting the monitor could also alter the data paths. Real carrier delays, the control stimulus and pulse uncertainty still require separate qualification. The [next experiment](../../asic/controlpreload/plan.md) tests a change in the monitor's starting state without replacing the layout.

## Replay

```sh
python3 -B -m bench.fourpair.suites
python3 -B -m bench.fourpair.certificate
python3 -B -m bench.fourpair.clearance
python3 -B -m unittest -v bench.fourpair.test_suites bench.fourpair.test_clearance
python3 -B -m bench.fourpair.certificate --solve
```

The final command runs Z3 and cvc5 on the same 120 questions. The preceding checks use Python 3.12 or later. The randomized regression tests enumerate every nonempty subset on each of 200 deletion and 160 tradeoff examples, including negative, equality and reference-limited cases. The [proof inventory](estimates/proof.json) retains the SMT input hashes and expected answers. Reported numerical margins use unrounded integer femtosecond costs from the original analysis.
