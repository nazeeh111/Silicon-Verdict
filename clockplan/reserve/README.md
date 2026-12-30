# Which comparisons survive a lost calibration?

[Try the explorer](https://nazeeh111.github.io/Silicon-Verdict/reserve/) · [Download the standalone checker](https://github.com/nazeeh111/Silicon-Verdict/raw/main/clockplan/reserve/reserve.py) · [240 model results](results.csv) · [Proof and assumptions](proof.md) · [Clock planner](../)

**Already promised specific inputs?** [Protect exactly those cases and verify the minimum budget](replication.md). [Run the 57,775-byte kit](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-reserve.pyz) with Python 3.12 or later. The example needs no checkout or equipment.

Suppose you finish a sweep. The calibration log rules out one range of requested periods, invalidating **every** use of those settings. No reruns are available. Can you still compare the same two circuits on the cases you promised to test?

On a pair of routed adder models, optimizing the amount of evidence left can leave **no particular case** protected. A different plan with the same number of settings protects four named cases. Both plans use 16 case and clock assignments, including backups. This is a retrospective study of conditional setup predictions. The loss scenarios are hypothetical. There are no hardware measurements.

## A decision that a single coverage score hides

Use the typical-corner [stage 108 model](../../asic/carrytile/early/outcomes.md), keep the same input across both lane orders and require opposite leaders, adequate hold slack, observable missed writes and control timing. Allow ±25 ps per threshold and ±25 ps of delivery error on a 1 ps programming grid. Reject all settings inside one **closed interval 50 ps wide**. The endpoints count. This models one bad range of presets. It is independent of the error allowance in the timing model.

The two columns below use the same denominator. Each unit represents 1 in 8,388,608 of the full uniform input population. The score includes blocked inputs in the denominator.

| Four calibrated periods | Keep the most weight | Keep the same cases |
|---|---:|---:|
| Weight before a loss | 98,305 | 32,768 |
| Least weight left after a loss | 32,769 | 32,768 |
| Weight of cases that survive every loss | 0 | 32,768 |
| Protected cases | 0 of 7 | 4 of 4 |
| Group hits required for these schedules | 16 | 16 |
| Settings in ps | 44,814 · 45,040 · 45,103 · 47,869 | 44,995 · 45,046 · 45,103 · 45,154 |

**One unit separates the two worst outcomes.** Protecting fixed cases also sacrifices 65,537 units of initial coverage. Choose the first plan if the remaining total is what counts. Use the second for a replication that must preserve its named comparisons. The second objective selects the protected set during planning. If specific cases have already been promised, check their names in `fixed_cases` before accepting any result.

Try rejecting 44,814 ps in the first schedule. Both five-bit cases disappear. Reject 45,040 ps instead and all four six-bit cases disappear. Losing 47,869 ps removes the last distinct case. In the second schedule each required group has a pair separated by 51 ps. No one 50 ps interval can erase both.

## Use a new report locally

Use Python 3.12 or later. Download [the offline planner](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-clockplan.pyz) and [reserve.py](https://github.com/nazeeh111/Silicon-Verdict/raw/main/clockplan/reserve/reserve.py) to the same working directory. Neither tool needs packages, network access or equipment. Choose new output names.

~~~sh
python3 -IB silicon-verdict-clockplan.pyz --demo adder --budget 2 --out original
python3 -IB silicon-verdict-clockplan.pyz --demo adder --verify original
python3 -IB reserve.py original --budget 4 --band-ps 50 --out backup.json
python3 -IB reserve.py original --verify backup.json --policy fixed --roster keep.csv
~~~

For your own circuit, replace `--demo adder` **in both commands** with your lane CSV or `--sta-map path/to/map.csv`. Choose the test assumptions when creating the original, including `--reversal` if required. Verification recovers the assumptions from the stored plan. Keep the original folder, input files and checksums. The reserve tool validates the complete four-file folder and its timing windows. Run the upstream verifier to check the windows against the actual inputs.

Open `backup.json` using **Open local result** in the [viewer](https://nazeeh111.github.io/Silicon-Verdict/reserve/). The [single HTML file](../../docs/reserve/index.html) also works offline. The viewer recomputes loss totals in the tab. It does not send the data anywhere. It accepts results up to 8 MiB. The source report, roster and JSON can reveal the names and structure of your tests. Keep private work local.

- `--budget` counts distinct periods. The result includes each smaller feasible budget. The original is shown separately at its own cost. Previously locked settings count and are also exposed to loss. Use `--release` to free them.
- `--band-ps 0` removes one setting, including every use of it. Use an unsigned decimal width with up to three decimal places for a shared loss. One ps is 1,000 fs.
- `--policy ordinary` maximizes weight before loss. `survivors` maximizes the least remaining weight. `fixed` maximizes the weight of the same cases under all losses. [Tie rules](proof.md) apply after the primary objective.
- `--roster` writes the smallest list of case, clock group and request combinations for the **selected schedule** preserving exactly which cases remain at every position of the specified band. Use every run sharing that clock group. Join case and clock group to the original `cases.csv`. This CSV is an observation checklist. It supplies no voltages, clock programming or operating authorization.
- The budget omits repeats, controls, run time and equipment cost. A schedule with fewer periods can require more observations. The ledger counts all matching hits before trimming. The compact roster does not optimize among tied schedules.

Exact search can grow rapidly. Each search stops at four million witnesses by default. On a limit stop no optimum is issued. Use a smaller budget or a restricted instrument menu, or raise `--limit` deliberately. Zero disables that limit. The implementation accepts budgets through 128. A smaller menu changes the problem.

## What else changed the decision?

| Modeled condition | Guaranteed share for a fixed set |
|---|---:|
| Four adder settings, one lost preset | 1 / 128 |
| Same budget, 2.999 ps loss band | 1 / 128 |
| Same budget, 3 ps band | 1 / 256 |
| Same budget, 73.999 ps band | 1 / 256 |
| Same budget, 74 ps band | 1 / 512 |
| Keep 47,901 ps, four total, 50 ps band | 1 / 65,536 |
| Four settings, ideal 16 GSa/s reader with 2 ps allowance, 50 ps band | 1 / 4,294,967,296 |

These thresholds follow from a discrete request grid. In one layout the two five-bit cases accept just 44,814 through 44,817 ps. At 3 ps a single closed band can wipe out that whole window. The observed changes do not establish any instrument’s physical resolution.

The separate feedback panels permit missing hold data and count 818 probes equally. With five periods Binary versus Skew reaches 256 probes before loss and cannot guarantee even one afterward. With six periods Signed versus Direct protects all 48 eligible probes under the 50 ps rule. The panels have different eligible populations. These comparisons establish neither a physical advantage nor an unconditional ranking.

## Reproduce the calculations

From the repository root with Python 3.12+ and Node 22+ for the page test, run

~~~sh
python3 -B -m unittest -v clockplan.reserve.test_search clockplan.reserve.test_reports
python3 -B -m clockplan.reserve.study --quick
node clockplan/reserve/check.cjs
python3 -B -m clockplan.reserve.study
~~~

The quick check replays all 240 choices against the public model windows. It recomputes losses and report digests, including the seven viewer examples. It trusts the recorded search sizes and does not check optimality. The last command reruns both optimization searches across all 15 combinations of source and rejection width and checks the files byte for byte. The [tests](test_search.py) additionally enumerate small arbitrary grids and menus, including repeated obligations, ties, large weights, retained clocks and cases with no feasible observation. All example inputs predate this analysis. No prospective claim is made.

The clock-pair [paper](../../paper/capture/) covers scheduling before loss. This follow-up uses the same archived planner and adds a separate loss model.
