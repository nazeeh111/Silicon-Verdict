# A correct choice can require fewer jobs than scoring it

The routing tool predicted performance for four equivalent FPGA implementations of each new filter. A scheduler knew the rule, access order and returned periods. For scoring, the experiment ran **every** job. Cost here counts which jobs each strategy requested during replay. The implementations, held split and priorities were [frozen before the held routing runs](https://github.com/nazeeh111/Silicon-Verdict/commit/5aa67661ea35e3a24416f3e0e023ff112d8ed422). The [protocol](protocol.md) predates the development routes. This is an experiment in a placement model, with no board or silicon measurement.

The simplest adaptive control required the fewest jobs in both sets. Each design's cost is its worst period over three declared seeds. A single observed period gives a lower bound. Fully evaluating all three gives an upper bound too. **Race** looks next at the smallest current lower bound. It keeps no learned ranking. It stops once its fully evaluated candidate costs at most the allowed multiple of every lower bound. Any skipped job can take any positive value without changing that guarantee.

| Priority | Reference exact | Reference at 2.01% | Challenge exact | Challenge at 2.01% |
|:--|--:|--:|--:|--:|
| Direct first | 62 | 59 | 28 | 28 |
| Fold first | 76 | 71 | 36 | 36 |
| Least LUTs | 62 | 59 | 30 | 30 |
| Least mapped depth | 60 | 57 | 28 | 28 |
| Residual | 58 | 57 | 26 | 26 |
| Residual and seed order | 58 | 57 | 26 | 26 |
| Race | 52 | 51 | 24 | 24 |
| Full panel | 96 | 96 | 48 | 48 |
| Hindsight certificate floor | 48 | 48 | 24 | 24 |

## What changed

On eight reference tasks, Race needed three jobs above the hindsight floor at 2.01% tolerance. In this small set it chose an exact winner even at that tolerance. At zero tolerance it used one more job. The learned order needed 57 jobs at 2.01%, tying the depth baseline. It used fewer than depth on one task, tied on six and used more on one. Dropping just one task changes the paired mean difference to values between −1/7 and +1/7 job per task. This does not establish an advantage from learning. The frozen first choice of the fitted model still incurred 3.1905784% mean excess before testing, equal to Direct at displayed precision.

The challenge tasks were enriched for disagreement between pre-route proxies. They are a separate target. On these four tasks the residual policy used two fewer jobs than depth at the relaxed target, but this difference vanishes when one task is left out. The complete [per-policy report](results.json) gives all deletion means and exact counts. Mean and maximum excess fields use parts per billion rounded after evaluation. Three reference strategies (Direct, Fold, depth) had a largest realized excess of approximately 1.4072% at 2.01%. Choosing fewer jobs can affect the result. No policy exceeded its target.

| Proxy versus routed period | Reference reversed / strict | Challenge reversed / strict |
|:--|--:|--:|
| LUT count | 21 / 47 | 11 / 24 |
| Carry count | 20 / 48 | 13 / 24 |
| Logic depth | 6 / 42 | 4 / 22 |

The denominator excludes any tie in the two compared measures. These comparisons within tasks are dependent. Router seeds are fixed conditions. The results give no independent-task confidence interval or transfer guarantee to another FPGA or an ASIC.

## What is proved

With three arbitrary positive costs per design, every valid certificate must observe all three costs for its choice. A missing one could be arbitrarily large. Each of the three rivals needs at least one observation, since an unobserved rival could be arbitrarily cheap. The six-job hindsight bound is attained by the actual winner's three measurements and a worst measurement for each competitor. Before the values are known, a fixed schedule must cover all twelve jobs. If even one cell is omitted, set its row's other cells small and all other rows at a common moderate value. Making the omitted cell very small or very large forces different choices, even with finite relative tolerance.

The [independent reader](verify.py) has no scheduler imports. It extracts periods from all 144 original held report values, checks the register-to-register path sums, verifies each requested cell against the preceding answers and checks that unmeasured values cannot overturn the target. For each of 192 histories it also reduces the final choice to six reported values and removes each in turn. All 1,152 deletions invalidate that certificate. A trusted report and accurate device model are separate assumptions.

## Repeat

From a checkout with Python 3.12+ run

~~~sh
python3 -B bench/filter/freeze.py --reference
python3 -B bench/filter/evaluate.py
python3 -IB bench/filter/verify.py
~~~

The first command uses a C compiler. Omit `--reference` to run with Python only. The next two commands require no toolchain, board, service or network. [held.json.z](held.json.z) contains the reports with only local Yosys source prefixes removed. [paths.json.z](paths.json.z) contains the query order and exact answers. Both are zlib streams of JSON. The original experiment executed 72 development and 144 held jobs. Recorded milliseconds include process overhead and concurrent activity. Do not infer wall-time savings by subtracting them.

To regenerate the jobs separately, follow the [tool instructions](README.md), then run `python3 -B bench/filter/routes.py assessment --jobs 2` from the same checkout once the published orders have been checked. The script reads the committed selection and never replaces the published report archive. Use a new work directory for a new independent run and compare the returned periods and policies. Selecting Race for a [later test](live-plan.md) is a decision made after seeing this table.
