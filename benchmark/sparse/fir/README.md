# When a timing correction picks a slower filter

The [frozen prediction](forecast.md) was **wrong**. The correction that helped on [four-term accumulators](../accumulate/) raised mean worst-case loss on 64 new four-tap filters. Choosing the shortest mapped period cost 18.506 ps on average. Choosing with the correction cost 25.854 ps. Of 11 changes, two helped and nine hurt. On the other 53 tasks both rules chose the same source.

[Paper](../../../output/pdf/timing-transfer.pdf) · [Rebuild its LaTeX](../../../paper/selection/) · [Explore all 64 filters](https://nazeeh111.github.io/Silicon-Verdict/filters/) · [Registration](plan.md) · [Forecast before routing](https://github.com/nazeeh111/Silicon-Verdict/tree/dd5dc5d0aa30ea2dba0dafffe2994a4ec00a0f23/benchmark/sparse/fir) · [All decisions](records/tasks.csv) · [Each candidate and setting](records/timing.csv) · [Machine-readable outcome](records/summary.json) · [Pair census](records/pairs.csv.z)

These are **static timing estimates** for routed IHP SG13 CMOS5L blocks. A choice is a single implementation made before placement. At each of two opposite pin assignments and three cell corners, subtract the shortest required period in that setting. Its largest shortfall across all six settings is its loss. Positive differences below favor the correction. No programmed board or chip was measured.

## One failure from the archive

Task `f2v0` computes `x0 + 5 x1 + 5 x2 + x3` for four independent six-bit samples. The mapped choice was Digits. The fitted choice was Sparse. The fastest candidate changes between the two sides, so even the best single decision has positive loss.

| Period in ps | Typical left | Typical right | Slow left | Slow right | Fast left | Fast right | Loss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| digits | 2257.263 | 2325.289 | 3465.954 | 3574.068 | 1522.238 | 1556.940 | 12.387 |
| sparse | 2295.864 | 2424.004 | 3530.928 | 3727.024 | 1550.674 | 1634.182 | 152.956 |
| weave | 2256.552 | 2349.066 | 3462.040 | 3605.061 | 1509.851 | 1572.536 | 30.993 |
| Setting minimum | 2256.552 | 2325.289 | 3462.040 | 3574.068 | 1509.851 | 1556.940 | |

Digits misses the fast-left minimum by 12.387 ps. Sparse misses the slow-right minimum by 152.956 ps. Choosing Sparse therefore cost an additional **140.569 ps** in the registered objective. The Sparse, model-off and shuffled searches use identical source text here. The result cannot distinguish those generators.

## Every changed choice

Times are in ps. The last column counts settings where the fitted choice had a strictly shorter period than the mapped one.

| Task | Mapped | Fitted | Mapped loss | Fitted loss | Difference | Faster |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| f0v6 | csa | folded | 91.606 | 0.000 | 91.606 | 6/6 |
| f1v5 | weave | direct | 0.000 | 65.426 | -65.426 | 0/6 |
| f1v7 | weave | direct | 0.000 | 113.626 | -113.626 | 0/6 |
| f2v0 | digits | sparse | 12.387 | 152.956 | -140.569 | 0/6 |
| f2v4 | weave | sparse | 43.886 | 118.755 | -74.869 | 0/6 |
| f2v7 | coupled | digits | 168.220 | 0.000 | 168.220 | 6/6 |
| f3v0 | direct | balanced | 66.460 | 74.245 | -7.785 | 3/6 |
| f4v4 | weave | sparse | 0.000 | 91.311 | -91.311 | 0/6 |
| f4v6 | digits | sparse | 0.000 | 104.200 | -104.200 | 0/6 |
| f7v3 | csa | sparse | 56.146 | 76.262 | -20.116 | 2/6 |
| f7v6 | weave | csa | 0.000 | 112.170 | -112.170 | 0/6 |

Seven of the nine costlier switches lost in all six settings. Both beneficial switches won in all six. This breakdown was computed after routing. The fitted rule had a smaller single worst loss despite a larger average.

## How the controls did

All times are in ps. Excess subtracts the smallest loss any single source can attain on the task. A minimax hit attains that value. A common winner attains the minimum in all six settings. Exactly 47 tasks allow such a winner. The last row uses hindsight and is limited to the six conventional designs.

| Selection rule | Mean | Worst | Mean excess | Minimax hits | Common wins | Over 50 ps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mapped, full menu | 18.5059 | 168.220 | 12.4455 | 48 | 40 | 9 |
| Frozen correction | 25.8535 | 152.956 | 19.7930 | 42 | 37 | 14 |
| Updated fit | 24.2286 | 168.220 | 18.1681 | 47 | 39 | 13 |
| Conservative | 24.2286 | 168.220 | 18.1681 | 47 | 39 | 13 |
| Direct | 239.5295 | 717.351 | 233.4690 | 14 | 9 | 48 |
| Mapped area | 499.4463 | 1000.937 | 493.3859 | 6 | 5 | 58 |
| Settling ticks | 98.8884 | 354.340 | 92.8279 | 24 | 18 | 37 |
| Mapped, six controls plus Sparse | 26.6683 | 192.629 | 20.6078 | 43 | 35 | 16 |
| Mapped, six controls | 29.3475 | 192.629 | 23.2870 | 42 | 34 | 17 |
| Best of six controls after routing | 22.7615 | 192.629 | 16.7010 | 49 | 37 | 14 |

The [original correction](../accumulate/learn.py) used 198 sources for 32 three-term tasks. The [updated fit](policy.py) added 190 sources for 24 accumulators. The conservative rule picked exactly the updated choices before any routing. Counting it as independent confirmation would be misleading. Those nine changes helped three times and hurt six times.

## Dependence on the coefficient family

The task population exhausts the [specified family](plan.md#input-family). Each row combines eight related variants. Means are in ps. The last column recomputes the full contrast on the other 56 tasks. The correction cost more under every omission.

| Magnitudes | Changes | Mapped | Fitted | Difference | Difference without family |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1, 4 | 1 | 11.7369 | 0.2861 | 11.4507 | -10.0331 |
| 2, 3 | 2 | 3.5571 | 25.9386 | -22.3815 | -5.1999 |
| 1, 5 | 3 | 56.4703 | 62.3725 | -5.9023 | -7.5541 |
| 1, 6 | 1 | 50.6515 | 51.6246 | -0.9731 | -8.2582 |
| 2, 5 | 2 | 11.9914 | 36.4303 | -24.4389 | -4.9060 |
| 3, 4 | 0 | 6.6219 | 6.6219 | 0.0000 | -8.3972 |
| 1, 7 | 0 | 0.0000 | 0.0000 | 0.0000 | -8.3972 |
| 3, 5 | 2 | 7.0183 | 23.5540 | -16.5358 | -6.0350 |

Under independent offsets bounded by 10 ps per period the possible mean difference runs from −12.141 to −1.986 ps. Both rules, the context winners and all competitors use the **same perturbed timing table**. The earliest possible aggregate tie is 253563/19000 ps (13.345421 ps) per estimate. With one common shift per source across all settings the corresponding threshold is 13.9005 ps. Pooling identical maps leaves these two thresholds unchanged. These are deterministic [sensitivity bounds](records/intervals.csv). They assign no probabilities to error sizes or hardware outcomes. See the [witnesses](records/offsets.json.z) and [second derivation](certificate.py).

### Changing the family mix

This [additional calculation](composition.py) came after the outcomes. Give every variant within a family equal weight but let the family frequencies change. Starting at one eighth per filter family, the smallest probability mass that must move to erase the aggregate disadvantage is **20.9576%**. Move the entire 12.5% from magnitudes 2 and 5 and another 8.4576% from magnitudes 2 and 3 to magnitudes 1 and 4. For accumulators all three group means favor the fitted choice, so no shift of group weights alone can erase that result.

Allowing ±10 ps of independent timing error per estimate reduces the required shift to 6.3378% for filters and 10.7188% for accumulators. Each case uses the same timing realization for both choices. The [exact distributions](records/composition.json) include a certificate of minimality. For the group scores oriented toward reversal, let `g` be the gain from replacing a group by the highest scoring one. Moving mass `d` can gain at most `d z + mean(max(g − z, 0))` for any positive price `z`. At the reported distance the attained gain meets that bound. This sensitivity calculation supplies no estimate of the frequency of any task in practice.

## Pair rankings and qualification

The comparison is ideal mapped period against the slower of the two routed typical periods. A wide reversal requires a strict difference exceeding 50 ps at both stages.

| Sample | Pairs | Reversals | Preserved | Ties | Wide reversals |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hash-selected reference | 192 | 12 | 177 | 3 | 0 |
| Deliberate disagreement | 186 | 31 | 155 | 0 | 0 |
| Remaining | 2,502 | 124 | 2,309 | 69 | 4 |
| Census | 2,880 | 167 | 2,641 | 72 | 4 |

The disagreement sample found more reversals per pair but missed all four wide reversals. Its rate cannot estimate prevalence. All 768 proposal labels resolve to 640 within-task sources. Thirteen [repeated maps](records/aliases.csv) had identical DEF files on both sides and identical period vectors. Counting one per map gives 627.

The four wide reversals are listed below. The difference is first source minus second source, in ps, with negative values favoring the first. All four fall outside both the reference and disagreement samples.

| Task | First | Second | Mapped difference | Routed difference |
| --- | --- | --- | ---: | ---: |
| f1v5 | contract | csa | 65.064 | -54.830 |
| f6v4 | balanced | sparse | 60.920 | -52.273 |
| f6v4 | direct | sparse | 60.920 | -52.273 |
| f7v6 | contract | majority | -55.010 | 54.231 |

Two wide reversals compare against the same Sparse map on `f6v4`. That map had a fanout warning before routing. Here is a [retrospective sensitivity check](records/pair-review.json). For each subset keep every surviving pair and its original label. No replacement sampling is performed.

| Pair population | Sources | Pairs | Reversals | Ties | Wide |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 640 | 2,880 | 167 | 72 | 4 |
| No early warnings | 608 | 2,640 | 146 | 72 | 2 |
| One source per mapped file | 627 | 2,763 | 163 | 51 | 4 |
| Both restrictions | 595 | 2,527 | 142 | 51 | 2 |

* **Before placement**, 32 ideal maps for magnitudes 1 and 7 had [61 fanout violations](records/limits.json). The limit was eight. Three values were nine, 52 were ten, six were eleven. The original [mapping screen](../choices.py) requires complete checks and correct logic. Final electrical qualification occurs after routing. None of the nine pre-placement rules selected a flagged source. Removing these sources retrospectively leaves the original two choices and zero losses on all eight affected tasks.
* **After routing**, all 1,280 blocks met the registered checks across 3,840 timing views. The smallest hold slack was 141.263 ps. No task was excluded. The source and registered logic were checked over all 16,777,216 words per source, and the registered comparison was repeated on each routed block. This depends on the netlist translation and Boolean cell models. These checks do not constitute foundry signoff.
* **Interrupted runs** are preserved in the [repair record](routed-ports.md). The first complete sources in the two partial runs and their later repeats matched in every compared field. They receive no extra weight.

## Reproduce the results

Python 3.12 or later, from the repository root. The first seven commands work offline. The second calculation starts from archived slacks, checks aliases and exclusions, recomputes every cost and pair, and verifies upper bounds by cancellation and lower bounds by explicit assignments. It covers both studies.

~~~sh
python3 -Bu -m benchmark.sparse.fir.forecast
python3 -Bu -m benchmark.sparse.fir.score
python3 -Bu -m benchmark.sparse.fir.audit
python3 -Bu -m benchmark.sparse.fir.fanout
python3 -Bu -m benchmark.sparse.fir.diagnostics
python3 -Bu -m benchmark.sparse.fir.composition
python3 -Bu -m unittest discover -s benchmark/sparse/fir -t . -v
python3 -Bu -m scripts.temporary_replay filter-maps
python3 -Bu -m scripts.temporary_replay filter-fanout
python3 -Bu -m scripts.temporary_replay filter-routes
~~~

The final three commands read the original reports through temporary Git stores. The [clean reconstruction](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51986200447) also published [all eight compact batches](https://github.com/nazeeh111/Silicon-Verdict/tree/a8d3396bd8c1a69007b939fe7bb1a50cfb8fab24/audit/sparse/records). Each `.z` file here is a zlib stream. For fresh implementation runs use the [frozen workflow](forecast.md#reproduction).

[Raw placement manifests](placed.json) · [A](https://github.com/nazeeh111/Silicon-Verdict/tree/e4f75610943caf8bff8fb07199ab06149ad12a88/audit/sparse/records) · [B](https://github.com/nazeeh111/Silicon-Verdict/tree/cb29144484cf2a192d77508cd4144c2e02d81b7f/audit/sparse/records) · [C](https://github.com/nazeeh111/Silicon-Verdict/tree/121c737e8868716624b964ced43c4e9a98addd49/audit/sparse/records) · [D](https://github.com/nazeeh111/Silicon-Verdict/tree/7075408dfcd726ec3dbcb2d3354cb82404c7fc51/audit/sparse/records) · [E](https://github.com/nazeeh111/Silicon-Verdict/tree/483d9ba5351338e5467994843c94fca66c1b43ce/audit/sparse/records) · [F](https://github.com/nazeeh111/Silicon-Verdict/tree/595224262a4aa91844f5a1883d848b3a0078df35/audit/sparse/records) · [G](https://github.com/nazeeh111/Silicon-Verdict/tree/6a046110630a27bdbce70946857fd51c1517a7b5/audit/sparse/records) · [H](https://github.com/nazeeh111/Silicon-Verdict/tree/73a0710397e3d5760a2494593d3e98dfe43987f0/audit/sparse/records)
