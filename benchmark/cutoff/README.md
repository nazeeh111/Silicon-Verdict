# Learning which layout to check next

[Inspect a proof](https://nazeeh111.github.io/Silicon-Verdict/queries/) · [Read the eight-page paper](../../output/pdf/layout-queries.pdf) · [Download standalone LaTeX](../../paper/queries/layout-queries-source.tar.gz) · [Replay the original logs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49868123155)

**The adaptive ordering used 743 calls. The registered fixed order used 749.** Both proved the exact optimum on all 88 untouched functions. A call reveals the simulated period of one program in one layout. The comparison charges the same five mappings to every schedule. We collected every one of the 1,760 layout results to check the policies and qualify the designs. The savings describe what would have been needed with early termination under the stated model.

There were 80 tied tasks, five on which adaptive needed fewer calls and three on which it needed more. Its mean difference was −0.068 calls per task. The descriptive paired resampling interval [−0.170, 0.023] crosses zero. Omitting any one task leaves the mean difference between −0.080 and −0.046. These are exact finite decisions on software estimates. No project FPGA board or fabricated chip was measured.

| Order for testing each challenger | Calls across 88 | Above eight per task |
|---|---:|---:|
| Eight-cell witness selected in hindsight | 704 | 0 |
| Best fixed order selected on the new data | 739 | 35 |
| Adaptive | 743 | 39 |
| One prediction per challenger | 748 | 44 |
| Historical fixed order | 749 | 45 |
| Uniform permutation, expectation | 755.75 | 51.75 |
| Original left, original right, renamed left, renamed right | 764 | 60 |
| Inspect everything | 1,760 | 1,056 |

The comparator was the lexicographically first minimizer for each method on the development data. There are 124,416 combinations of equally good training orders. The [complete accounting](records/results.json) shows that 1,152 tied adaptive on the new data and none beat it. Their totals span 743–755. Changing the policy after seeing the new data could have selected 739. The initial prediction succeeds against the registered tie-break. It does not establish superiority over every fixed ordering.

## How the evidence is separated

1. [Before new mapping](https://github.com/nazeeh111/Silicon-Verdict/commit/4f0dcf5b29b84c9065cce00c8cd6f005349a5765) we fixed the algorithm, historical profiles and complement of an earlier sample. No new function appears in the 32-function training set. The earlier [recovered diagnostics](../representation/recovery.md) were used for development. Each of the 640 training layouts matched an independent repetition.
2. [Before physical layout](https://github.com/nazeeh111/Silicon-Verdict/commit/f82947335b7325204ee5a440017d4c46271457ac) we fixed the 440 prepared programs, their ideal timing estimates, the choices and the exact scoring code. A [clean replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49845673039) completed before the first of the four layout workflows started. The [dispatch records](records/dispatch.json) include timestamps, artifact names and their hashes.
3. The four runs covered the [original left](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49846172359), [original right](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49846195032), [renamed left](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49846232864) and [renamed right](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49846264784) configurations. Each cell was checked for endpoint coverage, timing and electrical flags at three corners, geometry, routing, extraction and logical equivalence. The [proofs](records/proofs.json) preserve query order and cost in integer femtoseconds. No second run replaced an unfavorable result.

## Can the learned correction choose a better program?

It changed seven pre-layout selections. One improved and six worsened. Across all 88 functions mean excess period fell by only 0.0015 percentage points, while exact choices fell from 78 to 73. The common worst loss remained 4.086%. This is a different comparison from learning a query order. The latter can change the number of observations and still requires a proof of the exact answer.

## Verify offline

Run these commands from the repository root in Python 3.12 or later. They require no board, process files or model endpoint.

```sh
python3 benchmark/cutoff/freeze_cutoff.py
python3 benchmark/cutoff/decision_score.py
python3 benchmark/cutoff/certificate.py
python3 benchmark/cutoff/test_policy.py -v
python3 benchmark/cutoff/test_decisions.py -v
python3 benchmark/cutoff/test_certificate.py -v
```

With the project Git history, `python3 benchmark/cutoff/assign.py` also compares both issued revisions to the current bytes. For a plain source archive, use the independent certificate check above. To rebuild from raw tool outputs, use the following commands in the full Git bundle. In a normal Git clone, replace `--raw` with `--fetch` to obtain the original public objects.

```sh
for phase in map base-left base-right names-left names-right
do
  python3 benchmark/cutoff/receipts_cutoff.py "$phase" --raw || exit 1
done
```

## Try a deletion

Open [the interactive checker](https://nazeeh111.github.io/Silicon-Verdict/queries/), choose **Eight-cell proof** and remove any revealed period. The interval of feasible optima opens or the proposed winner loses its proof. Restore all values and download a proof. From the repository root, substitute its path for `PATH.json`.

```sh
python3 benchmark/cutoff/certificate.py --proof PATH.json
python3 benchmark/cutoff/certificate.py --proof PATH.json --against-census
```

The first command uses only the supplied observations. A changed nonlimiting period can still prove exactly the same winner. The second command replays all 88 tasks and requires the download to agree with the [published evidence](https://github.com/nazeeh111/Silicon-Verdict/tree/0ff4e5a3c03c46debc7f614a416477c692a5b715/benchmark/cutoff/records). It checks the index and proof digests, units, eligibility, status, task, winner, optimum, and the values in acquisition order for the named strategy. The checker accepts masked observations only when the remaining ordered subset still proves the answer. It reports the full trace length separately. Masking an observation after a run cannot save its cost. Several strategies may share the same observations. A match establishes consistency with one schedule, without identifying who created the download.

The proof requires the winning maximum and one observed attaining program. It assumes all missing values are independent in the mathematical sense that every completion within the bounds is allowed. Unknown periods can range from 1 fs to 20 ns. The test fills missing cells at both extremes and evaluates the minimum of the row maxima. Full qualification remains separate even for a program the policy eliminates with one observation. No proof here authorizes fabrication.
