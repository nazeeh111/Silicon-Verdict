# Does breaking a tie explain the missing carry?

**No.** At 25 ps for each of the two modeled allowances, the six combinations of nonzero protection width and corner have **1,992** optimal shared settings in total under uniform logical inputs. None covers an input that propagates a carry to bit 1. We counted every maximizing integer setting for each combination. The [earliest-setting convention](plan.md) cannot explain this result.

This is an exploratory extension of the [frozen schedule comparison](README.md). The original solutions remain unchanged. There is no chip measurement or hardware recommendation.

## All optimal settings

Within an input class, the old word Q stays uniform. The first four numeric result columns use independent uniform A, Q and starting carry. The final column instead gives every pair of starting carry and carry length probability 1/66. Long counts the optimal settings with at least one covered input of nonzero carry length. A setting can cover several classes.

| Width | Corner | Optima | Long | First (ps) | Center (ps) | Extra (ps) | Balanced long / optima |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ff | 149 | 149 | 31046 | 31120 | 74.795 | 15 / 15 |
| 0 | tt | 249 | 249 | 45180 | 45304 | 124.041 | 69 / 69 |
| 0 | ss | 13 | 13 | 73157 | 73163 | 6.814 | 151 / 151 |
| 8 | ff | 266 | 0 | 30215 | 30284 | 69.983 | 0 / 266 |
| 8 | tt | 489 | 0 | 43932 | 44062 | 130.372 | 54 / 543 |
| 8 | ss | 902 | 0 | 69415 | 69652 | 236.692 | 220 / 1122 |
| 32 | ff | 15 | 0 | 30987 | 30994 | 7.445 | 144 / 159 |
| 32 | tt | 80 | 0 | 45995 | 46035 | 39.789 | 287 / 367 |
| 32 | ss | 240 | 0 | 70026 | 73576 | 94.193 | 26 / 26 |

Center is the integer request with the largest remaining allowance among all optimal settings, choosing the earliest on ties. Extra is the greatest increase in allowed delivery error in femtoseconds, displayed in picoseconds, that preserves every covered input at that setting with the static error held fixed. The 250 ps timing uncertainty already in the reports stays fixed. The assumptions still exclude differential lane error.

At width eight and typical, the optimal sets are 43,932 through 44,192 ps and 45,703 through 45,930 ps. They cover starting carries zero and one respectively, always at length zero. Each covers one quarter of logical inputs. The original first choice leaves only 0.372 ps of extra allowance. Selecting 44,062 ps instead leaves 130.372 ps and covers exactly the same inputs.

Under balanced classes, the first two intervals and the additional 44,978 through 45,031 ps interval each cover 1/66. That third interval reaches length seven. The population change makes a positive length possible for five of six nonzero-width cases. The fast width-eight case still has no such optimum. In the slow full-width case all 26 balanced optima cover lengths 31 and 32. The two weightings answer different questions about which inputs a test campaign values.

## Why the search is exhaustive

Each successful assignment occupies one inclusive integer interval after intersecting the two orders' robust windows. An interval starts at the ceiling of its lower bound in picoseconds. Subtract 1 fs from its strict upper limit before taking the floor. At fixed positive weights, the active set and total mass are constant between a start or the tick after an end and the next such event. Split adjacent intervals if their active sets differ. Empty support counts as zero usable settings.

Within a globally optimal interval, let L be the largest lower limit in fs and U the smallest adjusted upper limit. No additional positive-weight assignment can start anywhere inside that intersection. It would create a strictly better setting. The extra allowance at tick t is the smaller of 1000t − L and U − 1000t. It peaks on one of the two integer ticks bracketing the midpoint. Check the best midpoint over every optimal interval.

A second calculation forms logical sums directly, checks every covered integer tick and compares exact counts, input classes, least nominated bit and added allowance. The [raw results](ties.json) include both encoding policies. The tests include smaller exhaustive oracles, disconnected optima, boundary equalities, changed support, altered reports and empty windows.

```sh
python3 -B -m bench.carrytile.orders.ties
python3 -B -m unittest -v bench.carrytile.orders.test_ties
```
