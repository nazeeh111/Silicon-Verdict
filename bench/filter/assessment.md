# How many jobs did the decision actually need?

A selective FPGA routing queue stopped at **36 jobs across six previously untested symmetric filters**. Each choice was already guaranteed within the allowed 2.01% of the lowest maximum period over three specified router seeds. The later audit actually ran the 36 remaining jobs. It confirmed **six exact winners**. For each choice, its three-seed maximum lies strictly below one already reported value for each of its three rivals. The [strict check](strict.py) uses only the 36 first-stage reports and original mappings. The closest of these six certified margins is at least 356 ps. Ties among other designs do not affect the result.

All 72 jobs were paid for across both stages. Each of the six decisions used the smallest possible number of job results under this model. There is no wall-time, energy or fabricated-device claim. In particular six jobs per circuit menu are not a universal worst-case guarantee.

[Protocol before synthesis](https://github.com/nazeeh111/Silicon-Verdict/commit/cf705fe26b774f8340cc139ce3795178888da776) · [Choices before the audit](https://github.com/nazeeh111/Silicon-Verdict/commit/d58cdac07ce6b24746c5a8f3349ed6ae65ba5e7a) · [Selective receipts](selective.json.z) · [Deferred receipts](deferred.json.z) · [All results](smoothing-results.json) · [Independent reader](selected.py)

## Results on the new family

The four-sample smoothing filter is defined in the [second protocol](live-plan.md). Larger periods are worse. Each entry below is the greatest period reported over seeds 17, 53 and 97 in ns, rounded for presentation. All decisions use fractions from the original MHz strings. The seeds are a finite menu. Each implementation includes the same shift, capture and parity interface. This does not establish a worst case over all placements.

| Coefficients | Direct | Fold | Delta | Butterfly | Frozen choice | Previous model's first choice |
|---|---:|---:|---:|---:|---|---|
| 3, 27 | 28.297 | 28.892 | 25.873 | 29.410 | Delta | Fold |
| 5, 15 | 30.057 | 27.581 | 27.713 | 26.576 | Butterfly | Delta |
| 5, 23 | 32.030 | 28.693 | 28.044 | 31.448 | Delta | Delta |
| 7, 9 | 27.886 | 26.230 | 27.886 | 18.579 | Butterfly | Butterfly |
| 11, 25 | 28.733 | 27.171 | 31.697 | 26.007 | Butterfly | Direct |
| 23, 25 | 27.992 | 29.752 | 32.586 | 20.843 | Butterfly | Butterfly |

The deployed rule in this software experiment was the simple Race control selected after the [first experiment](study.md). Only that rule ran the selective queue. Other priorities were applied later to the complete table. The residual model and seed orders were carried over without refitting, using the published coefficients from the antisymmetric tasks. Its first design won on three of six tasks. Ascending LUT count won on five. The two algebraic rewrites took the lead here. They use elementary identities. Selection of this function, the small fixed panel and the common implementation flow preclude attributing a general effect to AI authorship or concluding that one optimization is universally faster.

| Strategy | Exact target, replayed jobs | Within 2.01%, jobs |
|---|---:|---:|
| Direct first | 58 | 56 |
| Fold first | 53 | 52 |
| Lowest LUT count | 40 | 40 |
| Lowest depth | 56 | 54 |
| Earlier residual model | 46 | 46 |
| Earlier residual and seed order | 47 | 47 |
| Race | 36 | 36 executed before freeze |
| Full panel | 72 | 72 including audit |

For all six tasks the queue began with the first seed of each implementation. It then finished only one row. All 36 selective values were pivotal for their certificates. The [independent check](selected.py) reconstructs every request from the preceding evidence, verifies the critical paths and exhaustively checks the best possible cost at each prefix. The [second check](combined.py) rejects any overlap or omission between stages and verifies the separate alternative strategies. Scope and corrections to the logic verifier are recorded in [the selective snapshot](selective.md).

## Reuse on a different problem

The schedule is general. Provide one complete menu of all cases that enter a design's maximum. Cost is the value to minimize. `effort` prices one requested evaluation. Neither needs to represent seconds. Every score must be positive and comparable. Unknown jobs can take any positive value. Include them with a blank final cell.

~~~csv
design,job,effort,period
Direct,corner1,5,10201
Direct,corner2,2,10000
Fold,corner1,1,10000
Fold,corner2,9,
Delta,corner1,1,8400
Delta,corner2,3,
~~~

Save as `tasks.csv`. From this directory run

~~~sh
python3 -IB schedule.py tasks.csv --limit 20100 --proof step.json
python3 -IB read_schedule.py tasks.csv step.json --limit 20100
~~~

The Fold job can be skipped at this tolerance, even if the missing result is unexpectedly low. The already known value equals the exact cutoff. Request Delta's second corner. A tolerance of 20,099 ppm would still leave Fold unresolved. These conclusions apply only to the specified rows. A new corner, failed implementation, censored measurement or changed operating condition requires a new analysis. Do not record a timeout as a bad measured score. If a required result is unavailable, leave it unknown and refrain from choosing unless the remaining observations suffice.

In the version 2 proof, `choice` names the best completed design only when the requested tolerance is guaranteed. `favorable_choice` names an option with a cheapest possible certificate at that tolerance. It may already be known to lose the exact contest. For costs A = 101 and B = 100, both fully known, either has a free certificate at 2.01%. The program selects B and lists A first among the free certificates. Only B minimizes the cost.

The two CLI tools use Python 3.12+ and the standard library. Use 2–512 designs and at most 10,000 jobs, with positive integer efforts up to a million, and positive integer, decimal or rational period values. Use plain ASCII names of up to 40 characters, beginning with a letter or digit. Each design-job pair occurs once. The limit is in integer parts per million between 0 and 10,000,000. Ordered input breaks ties. Blank cells stay unknown. Save each successive proof to a new path. The independent reader requires the exact table and budget. Check the original inputs and measurement provenance yourself. It validates the mathematical decision only.

## Exact effort bounds for incomplete tables

For design $i$, let $L_i$ be the largest known value (zero until sampled), $R_i$ the sum of its remaining prices and $p_i$ its cheapest remaining price (infinity if complete). Let $U$ be the least fully measured maximum, initially infinity. Write $q=1+\epsilon$ for the allowed ratio. With no relations assumed between missing entries, a decision is safe exactly when $U\le q\min_i L_i$. An incomplete winner could be arbitrarily bad and the missing values of a rival could all be tiny.

The exact minimum worst-case remaining effort is

$$
W=\sum_{i:q L_i<U} R_i.
$$

Evaluating all these rows suffices. Any new incumbent can only improve, so ignored rows stay harmless. For the lower bound choose a common large score for all threatening rows, above every observed value and above the incumbent if there is one. Reveal only tiny values on each row until the last query in that row, then reveal the large score. Use a sufficiently large score that if no row was complete initially, it exceeds $q$ times every initial lower bound. No still-threatening row can be left unfinished. The adversarial transcript determines a single positive completion for each deterministic policy. Ordering can improve realized effort while leaving this worst case unchanged.

For a best-case certificate naming $i$, buy all $R_i$ and the cheapest remaining job of every other row $j$ with $L_j=0$ or $q L_j<L_i$. If any needed job is unavailable because the row is complete, that candidate is infeasible. The minimum of these charges is sharp. Those rival rows cannot be ruled out without more evidence. Make the missing values of $i$ tiny and one new value for each relevant rival sufficiently high. This is a favorable certificate cost, which need not be achieved by following the proposed online order. At an untouched four-by-three unit table the lower and upper effort bounds are 6 and 12.

A [separate exhaustive solver](weighted.py) minimized over all possible next jobs and tested two extreme answers at every missing cell on 192 generated weighted menus. After visiting 47,262 states it matched both bounds on all 192 starting menus. Nine starting cases already allowed a choice. These computational checks supplement the argument above.

## Reproduce the simulation

From the repository root

~~~sh
python3 -B bench/filter/selected.py
python3 -B bench/filter/strict.py
python3 -B bench/filter/test_live.py -v
python3 -B bench/filter/test_schedule.py -v
python3 -B bench/filter/weighted.py
python3 -B bench/filter/combined.py --reference
~~~

The last command runs a C99 enumerator. Omit `--reference` for Python-only checking. Files ending in `.json.z` contain zlib streams of plain JSON. Every stored original timing report has a lossless numeric representation. Local source installation prefixes have been removed as described in the first study.

With the [pinned toolchain](README.md), start an independent computational reproduction in a new output directory. The first command remaps, verifies, runs the queue and writes `selection.json`. Keep that receipt before starting the second command. To try one filter quickly add `--case 03-27` to both commands.

~~~sh
python3 -B bench/filter/reproduce.py select build/smoothing
python3 -B bench/filter/reproduce.py audit build/smoothing
python3 -B bench/filter/reproduce.py panel build/first-study --jobs 2
~~~

In a fresh working directory on the same host, the rerun matched all 88 antisymmetric maps, all 216 corresponding portable reports and the fitted priorities. The two-stage rerun matched all 24 symmetric maps, the 36 requests, selections and reports, and the 36 audit reports. This is a software reproducibility check on one installation. The rerun is separate from the original observation counts.

The audit checks every earlier report and runs only the missing jobs. The third command is separate. It reconstructs the first study, fitting and saving priorities from the new development results before running the later panels. Inspect the `differences` lists. Changes in FPGA data, tool versions or optimization details are new evidence and should be reported instead of silently revising a sealed receipt.
