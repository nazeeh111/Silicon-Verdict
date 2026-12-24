# One target with several exact descriptions

[Protocol](diagnosis.md) · [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51631643135) · [All 608 searches](https://github.com/nazeeh111/Silicon-Verdict/tree/1d825c4158e1e557ecf18c05d2ec32fb492b840e/audit/sparse/records) · [Independent replay](row_audit.py)

The learned sparse search changed from **none to all eight** full-adder phases solved when we changed how many copies of each row it saw. There were still just three live signals. Any valid program for one presentation is valid for every other presentation. More copies of *every* row did not help.

If k of the three signals arise from independent bit products, a three-bit row has multiplicity 3 for each zero among those k signals and 1 for each one, multiplied together. A single zero has three preimages, 00, 01 and 10. A single one has one, 11. For k = 1 the multiplicities are 3, 1, 3, 1, 3, 1, 3, 1. For the matched uniform control they are all 2. Both presentations have 16 rows. The primary rule for the [next test](orbits/plan.md) uses this k = 1 imbalance.

## Number solved and number reaching the minimum

Each cell gives solved / [minimum cost](minimum.md), out of eight phases. The original table and the weighted and uniform comparisons use beam 12. Sorting weighted rows by their three-bit value gave identical counts to their natural order. All 1,446 returned programs passed on the specified rows and the original eight assignments.

| Input | Sparse | Base | Shift | Compatibility |
| --- | ---: | ---: | ---: | ---: |
| Original 8 rows | 0 / 0 | 0 / 0 | 0 / 0 | 8 / 0 |
| Uniform 16, 32 or 64 rows, each | 0 / 0 | 0 / 0 | 0 / 0 | 8 / 0 |
| Weighted 16 | 8 / 8 | 8 / 8 | 8 / 8 | 8 / 0 |
| Weighted 32 | 8 / 8 | 8 / 2 | 8 / 4 | 8 / 0 |
| Weighted 64 | 8 / 8 | 8 / 8 | 8 / 8 | 8 / 0 |
| Original, beams 1, 4, 8, 16 or 24, each | 0 / 0 | 0 / 0 | 0 / 0 | 8 / 0 |
| Original, beam 32 | 6 / 0 | 0 / 0 | 6 / 0 | 8 / 0 |

The sparse search scored 488 states on the original inputs, 380 at k = 1 and 1,152 at beam 32. State counts omit tensor shape and evaluation overhead. The beam and row treatments affect different parts of the algorithm. The weighted result applies to one relation under phase changes, selected after a known search failure. It leaves the original eight misses intact.

Run `python3 -B -m benchmark.sparse.row_audit` for offline validation or add `--raw --fetch` for the public archive. For new inference choose the existing manual `process-sparse-diagnose` stage.
