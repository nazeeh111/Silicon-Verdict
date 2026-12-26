# What if the error follows the circuit?

The [independent-error analysis](agreement.md) allows both sign and size to change between cell corners and pin assignments. A systematic error might follow the same circuit instead. We tested a second extreme where each source has just one unknown period offset, common to all settings. This exploratory analysis follows the original timing results and the independent-error analysis. It is a sensitivity check. Neither error model was fitted to devices.

## Main result

On six settings of each task, sharing the error raises the minimum radius for a common order on 24 of 32 tasks in the first inference run and 20 in the repeat. At a 25 ps allowance per source the number without a common order increases from six to ten and from six to seven. The maximum required radius is 51.5375 ps under both assumptions and on both runs. **The radius needed for a common winner cannot change.** The construction that lowers that candidate by the radius and raises all others by the radius already uses one constant offset per source.

| Error per source (ps) | First, independent | First, shared | Repeat, independent | Repeat, shared |
|---:|---:|---:|---:|---:|
| 0 | 31 | 31 | 31 | 31 |
| 10 | 22 | 23 | 21 | 22 |
| 20 | 9 | 14 | 10 | 14 |
| 25 | 6 | 10 | 6 | 7 |
| 25.01 | 6 | 9 | 6 | 6 |
| 30 | 3 | 8 | 3 | 6 |
| 40 | 1 | 1 | 1 | 1 |
| 50 | 1 | 1 | 1 | 1 |

Counts use all distinct sources in each task. Three library corners on each of two pin assignments give the six settings. We omit a context group when any required placement failed. The full [offset ledger](records/offsets.csv) also contains the individual pin, library, mapped and tree comparisons. These rows overlap.

**The extra cases on the first run** are `p0m3`, `p2m6`, `p3m1` and `p3m6`, at 25.005, 31.2015, 28.828 and 35.6435 ps respectively. Only `p0m3` is additional on the repeat. Raising the radius by 0.01 ps admits this case in both builds. The 5 fs margin is an arithmetic property of the reported periods, below any demonstrated measurement resolution here.

## Calculation

For circuits $i,j$ let $g_{ij}=\max_c(t_{ic}-t_{jc})$. If $i$ immediately precedes $j$ in a common order, the two offsets must satisfy $b_j\ge b_i+g_{ij}$. Enforcing these inequalities between each adjacent pair suffices by transitivity of the adjusted times in every context. The offsets live in $[-r,r]$. Translate them by $r$ to obtain potentials in $[0,2r]$.

For a fixed order, the smallest feasible potential of the first job is zero. If its current last potential is $q$, appending $j$ after $i$ requires $\max(0,q+g_{ij})$. At any fixed cap $2r$ we can discard a history whose last potential exceeds the cap. When two surviving orders have used the same subset and end on the same job, only the smaller last potential matters. Any continuation feasible from the larger potential remains feasible from the smaller one.

[The implementation](offsets.py) searches integer caps by subset dynamic programming. Every gap is in integer femtoseconds. The recursion therefore needs no rounding, even when the optimal radius is a half-femtosecond. A cap of $(n-1)\max_{ij}g_{ij}$ suffices for any ordering of $n$ circuits. The code returns an order and actual shared offsets. It checks both feasibility there and infeasibility one unit below any positive minimum.

[An independent checker](test_offsets.py) reads per-pin setup paths and tries every source permutation until it proves optimality, bounding each proposed offset against **all** prior sources. Tiny examples are checked by enumerating the offsets directly. Altering one witness, duplicating an entry or going outside the specified bound must fail.

```sh
python3 -B -m benchmark.sparse.fanout.offsets
python3 -B -m benchmark.sparse.fanout.offsets --show first p3m6 six
python3 -B -m unittest benchmark.sparse.fanout.test_offsets
```

Divide both radius columns and the signed offset list by 2,000 for picoseconds. An empty numerical field indicates missing evidence. Equality is allowed, so a fit at exactly the threshold passes.
