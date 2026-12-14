# How many placements settle a choice?

**64 right placements were necessary and sufficient after 300 left placements on 50 complete filters.** Both frozen query orders attained this count on every one of those filters. A separate execution with the router used the same calls. On the remaining filter, one connection is absent from the extracted resistor network. The decision is **unresolved**. All times are modeled. There are no chip measurements in this study.

[Try the interactive replay](https://nazeeh111.github.io/Silicon-Verdict/mirror/) · [See the failed connection](records/witness.json) · [Independent checker](checker.py) · [Placement table](records/placements.csv) · [Queries and costs](records/budgets.csv)

## What was fixed

The [plan](plan.md) includes every remaining unordered pair of distinct odd coefficients from 3 through 31, excluding all previous experiments under input exchange. For each byte function we compiled Direct, Binary, Signed, Skew, Shared and Joint. Shared uses a simple common sum. Joint is a Codex proposal using 620 possible common expressions per function. This is a deterministic generator informed by previous outcomes. Comparing its six-label choices does not identify an effect of model use.

All 306 programs passed their SAT and exhaustive checks. There are 293 distinct source bodies and 287 distinct mapped files. Each label counts, including duplicates. All costs use the maximum register period of two pin placements under the typical timing library. The 918 iCE40 routes provide FPGA model scores. The ASIC model uses an isolated registered fixture and nominal interconnect with three cell libraries. Neither is a mounted device.

| Step | Public records | Scope |
|---|---|---|
| Protocol and preparation | [Plan](https://github.com/nazeeh111/Silicon-Verdict/commit/6c37fc6c7c12972bbc9aa5cc1e508bda47bd470e) · [Raw](https://github.com/nazeeh111/Silicon-Verdict/tree/cd38c43d39b259e5ea7285071472ebf5114ebad0/audit) | Functions, arithmetic, proof controls, FPGA seeds and ASIC mapping |
| First choice | [Original](https://github.com/nazeeh111/Silicon-Verdict/commit/3cb4b204c63e19f8876524bf540e6e59689b6045) · [Import repair](first-attempt/) · [Input-left](https://github.com/nazeeh111/Silicon-Verdict/tree/8d513fd48979b49d14738ef1d0c2c518e33a4310/audit) | A host import failed before placement. The corrected forecast has identical decisions |
| Second choice | [Publication](https://github.com/nazeeh111/Silicon-Verdict/commit/9477b08c11b93f51870402287a1e41b15799a10f) · [Input-right](https://github.com/nazeeh111/Silicon-Verdict/tree/6daaa8c5f8cdb648f8b5171ae82d4c711d330ffc/audit) | Orders, ridge fit, score and certificate code published before the opposite placements |
| Router on demand | [Policy](adaptive.md) · [Interrupted](https://github.com/nazeeh111/Silicon-Verdict/tree/30d0423db17d3238654f99a3aa998178ab95c23d/audit) · [Repeat](https://github.com/nazeeh111/Silicon-Verdict/tree/35de4adee182943c1c159b98bc68c943df3b08ff/audit) | 64 completed calls plus one rejected call. The recovered and repeated ledgers agree byte for byte |
| Failure investigation | [Plan](incomplete/plan.md) · [Archive](https://github.com/nazeeh111/Silicon-Verdict/tree/4a814a0c8c27bb804d2d6603c7fba25fe2d92d35/audit) | Six controls applied to all twelve placements of 27A + 31B after observing the failure |

## What was learned

**The fitted priority made one different initial choice, and it was slower in the model.** The model used 96 previously disclosed SV4 observations. For [13A + 23B](https://nazeeh111.github.io/Silicon-Verdict/mirror/#task=k13x23&seen=25), Signed and Joint came in at 2,024.500 and 2,031.090 ps. Both orders asked for both costs and then chose Signed. The 6.590 ps gap cannot establish a robust winner under independent ±25 ps errors.

The [locked table](records/scores.json) includes the unqualified delay. Its complete-frame scores, proof counts and intervals are **diagnostics only**. Always read `task_status` before using `certified`. The numerical certificate concerns arbitrary missing costs under its oracle. Qualification of the circuitry is checked separately. The [secondary comparison](records/sensitivity.json) retains only tasks for which all twelve placements passed every timing, electrical and network check. Easier layouts might be overrepresented.

| Rule before any opposite query | Best in 50, ties included | Mean regret | Worst regret |
|---|---:|---:|---:|
| Pre-placement ASIC | 48 | 0.017% | 0.519% |
| Shortest left | 48 | 0.039% | 1.277% |
| Fitted correction | 47 | 0.046% | 1.277% |
| FPGA period | 31 | 2.647% | 15.684% |
| Signed | 27 | 3.058% | 15.000% |
| Joint | 16 | 7.206% | 39.523% |
| Shared | 2 | 26.147% | 69.036% |

The FPGA and ASIC order reversed on 216 of 728 strictly ordered pairs across the complete groups. Among the 50 reference contrasts there were six reversals and one tie. The disagreement search had sixteen reversals and no ties. The arms can overlap. A deliberately difficult sample overstates the error seen in the reference arm.

The [missing-delay analysis](incomplete/sensitivity.md) gives sharp mean regret differences over all 51 functions without accepting the incomplete delay. Identical choices cancel. The fitted correction adds exactly 0.006383 percentage points to the shortest-left rule at the reported precision. Joint minus Signed can range from unbounded below to +4.269 points. Even conditioning on a 20 ns ceiling gives approximately −13.256 to +4.269. Joint minus Shared stays between approximately −18.940 and −18.906 points. This comparison cannot establish an advantage over the strongest conventional competitor.

## When to stop

The [minimum proof](certificate.md) counts second placements after all six first placements per task. Of the 50 complete tasks, 38 need one more, ten need two, and two need three. Both policies achieve the minimum. Query counts exclude shared mapping and the separate qualification sweep. They give no time or financial estimate.

The [stability extension](margin.md) asks whether the lead exceeds twice a stated error radius, including proving that a lead is too small. At ±25 ps the two orders require 77 queries, also minimal. Of these, 64 were acquired on demand in the separate execution. The thirteen additional calls are **replayed** from the completed census. Of 50 winners, 37 pass and 13 fail the margin. At ±100 ps shortest-left needs 97 calls and the learned order needs 99. See [every decision](records/margins.json).

## Why one result stays missing

[27A + 31B](https://nazeeh111.github.io/Silicon-Verdict/mirror/#task=k27x31) lost the timing connection from `bankA0/Q` to `_159_/B` on Signed with inputs on the right. Route geometry links all six contacts. The isolated extracted component has only the sink, one internal node and a 21.936 Ω edge. Independent annotation reports flag it in all three views. Across the original two placements, the checker compared every terminal on 102,261 signal nets. One net was disconnected. Every route reported DRT-0349 and RCX-0514. The warnings concern skipped enclosure rules and a deprecated option. The absence of reported router or antenna violations cannot establish fabrication readiness.

The [72 further placements](records/remedy-report.json) distinguish extraction settings from placement changes. Threshold and via switches left the gap intact. Densities 0.55 and 0.65 yielded twelve complete placements apiece. Both favor Signed, but each changed all twelve routed DEFs and written gate files. Neither supplies the missing original observation.

## Run the checks

Use Python 3.12 or newer. Run these commands from the repository root. The first six use the standard library. The browser arithmetic check needs Node.

```sh
python3 benchmark/mirror/checker.py
python3 benchmark/mirror/adaptive_check.py
python3 benchmark/mirror/net_check.py
python3 benchmark/mirror/witness.py
python3 benchmark/mirror/subset.py
python3 benchmark/mirror/margins.py
node benchmark/mirror/test_web.cjs
```

For the independent cold recovery use `bash benchmark/mirror/recover.sh --fetch`. The command retrieves pinned public evidence and the library files and verifies source history, proof outputs, placement descriptions, STA values, network connections, the two on-demand runs and the controls. Cached Git objects and the pinned PDK permit an offline rerun without the flag. Raw implementation and timing reports are data. No artifact is executed. The [recovery job](../../.github/workflows/recover-reports.yml) additionally checks the unrelated full capacitor archive.

To regenerate from tools, use the [placement workflow](../../.github/workflows/mirror.yml) in order with `prepare`, `left`, `right`. It checks against the committed files on replay. [On-demand routing](../../.github/workflows/adaptive.yml) uses `repeat=true`. [The intervention workflow](../../.github/workflows/remedy.yml) issues new diagnostic placements. These are unblinded repetitions. A new prospective claim requires a new locked cohort and evaluation.
