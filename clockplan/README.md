# Which clock settings would actually distinguish two circuits?

[Open a worked report](https://nazeeh111.github.io/Silicon-Verdict/clockplan.html) · [Download the offline Python app](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-clockplan.pyz) · [Example CSV](starter.csv) · [Import OpenSTA paths](reports.md) · [Instrument and coverage limits](sampling.md) · [Model results and proof](results.md) · [Paper and sources](../paper/capture/)

**After calibration** · [Try rejecting a range of settings](https://nazeeh111.github.io/Silicon-Verdict/reserve/) or [protect specific comparisons against shared losses](reserve/).

You have time to calibrate two clock periods. Do you keep the one that worked best in simulation and add a second? On one pair of routed adders, **every best first setting rules out the best two-setting experiment**. The same tool also handles a feedback circuit with multiple copies and three timing corners.

Give the planner a CSV of setup requirements, output transitions and control paths. It returns periods to request, the model predictions at those periods, the inputs that cannot be distinguished, and the cost of keeping an old setting. It checks its answer with a second algorithm before writing anything.

All calculations are conditional on the supplied model. The app runs offline, does not touch equipment and makes no submission. Hardware is on hold.

## Try it in one minute

Download the single file above. Python 3.12 or later and the standard library suffice. No checkout, package installation, account or upload is required. Save it in a folder where you can write a new result directory.

~~~sh
python3 silicon-verdict-clockplan.pyz --demo adder --budget 2 --keep-ps 47901 --out my-test
python3 silicon-verdict-clockplan.pyz --demo adder --verify my-test
~~~

Open `my-test/index.html`. The plan retains 47,901 ps and adds 48,230 ps. The alternative replaces both. Search for **c0-k05** to inspect a five-bit carry class. Choose **Blocked** to see cases where even a larger budget cannot help under these assumptions. Try **Covered** and expand a run to check each bit, control and margin.

To reproduce the two-setting optimum or plan for an irregular menu, run

~~~sh
python3 silicon-verdict-clockplan.pyz --demo adder --budget 2
python3 silicon-verdict-clockplan.pyz --demo starter --menu-ps 850,969,974 --reversal
python3 silicon-verdict-clockplan.pyz --demo binary --budget 3 --setup-only
~~~

The app prints a summary unless you use `--out`. Output goes only to a new directory. The last example uses published setup estimates for the Binary and Skew feedback circuits. Hold evidence is missing from these particular rows. The explicit option permits that gap and labels it. A known negative hold slack always vetoes the case.

## Bring your own circuit

If you already have maximum and minimum path reports, [start from an OpenSTA map](reports.md). The command `python3 silicon-verdict-clockplan.pyz --example-map example` creates a small synthetic example, including the second report used to verify data directions.

~~~sh
python3 silicon-verdict-clockplan.pyz --demo starter --export pair.csv
python3 silicon-verdict-clockplan.pyz pair.csv --budget 3 --model-ps 25 --delivery-ps 25 --out first-plan
python3 silicon-verdict-clockplan.pyz pair.csv --verify first-plan
~~~

Edit the exported CSV in your own folder. The app accepts a path or `-` for standard input. A row is one observed arithmetic endpoint or one required control limit. Use picoseconds (ps) with up to three decimals. One thousand femtoseconds (fs) make one ps. Use nonnegative integers or hexadecimal words such as `0xff` for data bits. Bit zero is the least significant.

| Column | What it means |
|---|---|
| `case` | One test that only earns credit if every listed run is covered. |
| `run` | One assignment and condition. All cases need the same run labels. Use labels without slashes. |
| `lane` | Physical copy, selected pin, or control name. It must be unique within the run and consistent across cases. |
| `method` | One of two implementation names in this run, or the reserved word `control`. Include at least one control. |
| `setup_ps` | Required period for that path, with clock effects and applicable setup checks included. Smaller is faster. A control row can be the maximum of several required checks. |
| `bit` | Observed result bit. Leave this and all three words empty for a control. |
| `held` | Physical contents of the destination before capture. A missed write leaves this value in the simple retention model. |
| `before`, `after` | Expected logical result before and after launch, independently computed from the input. These must agree across methods and runs. |
| `hold_ps` | Signed minimum hold slack for the check or a conservative bound shared across checks. Missing evidence blocks the case by default. |
| `stimulus` | Optional input label. Defaults to the case ID. Use one stimulus per case. |
| `weight` | Optional positive integer, counted once per case. Default 1. For population fractions, use mutually exclusive classes with known multiplicities. |
| `clock` | Optional group name. Runs with the same group must use the same request for this case. Defaults to the run name. |

Names start with an ASCII letter, digit or underscore. Subsequent characters may also include `.`, `/`, `:`, `+`, `@`, `=` and `-`. No spaces. The parser detects missing runs within a case, conflicting words, inconsistent copy assignments and duplicate lanes. It cannot detect a control omitted from every case, prove equivalence, or establish that an input sensitizes a nominated path. Retain those checks with the source measurements or simulations.

### Change the experiment

- Set `--goal 1/128` or `--goal 0.30` to find the fewest settings at the requested error and the largest error within budget. Both calculations include retained settings. [Interpret the answers](sampling.md).
- Use `--rate-gsps 16 --reader-ps 2` together to require an ideal sampled interval to fit for every phase. Without these options, only model and delivery errors apply. The 2 ps allowance is illustrative. With sampling, `spare_ps` is additional delivery tolerance for the specific pin and request. The exact outer bounds in `plan.json` are rational femtoseconds.
- Set `--budget N` for at most N distinct programmed periods across the whole experiment. Without it, the solver minimizes the settings needed to cover all individually eligible cases.
- Use `--keep-ps 850,969` to reserve existing settings inside the budget. Replanning from scratch uses the same budget. The report tells you which cases each plan would lose or gain.
- Use `--common` to require one period per case for all runs. This differs from a one-setting budget, which requires one period across the entire portfolio.
- Use `--reversal` to require opposite winners in exactly two runs with the same method names. This is on for the adder demo. Pass it explicitly for a CSV exported from that demo.
- Use `--first-ps`, `--last-ps` and `--step-ps` for a regular grid, or `--menu-ps` for an explicit list. The default grid starts at 1 ps and increases by 1 ps up to a nominal upper bound of 10¹² ps. Restrict it to a characterized instrument before interpreting a schedule.
- `--model-ps` applies an extra symmetric error allowance to each threshold. `--delivery-ps` bounds the difference between commanded and delivered periods. Each defaults to 25 ps. Check which uncertainty terms are already in your timing reports to avoid charging them twice.

### Read the answer

| Output | What to inspect |
|---|---|
| `index.html` | A local, searchable report. Shows the binding pass and late paths in each clock group, feasible settings, and tolerance. |
| `cases.csv` | Every case and run. A blocked case has a reason. A budget omission would be possible in isolation. Counts for different reasons can overlap. |
| `pins.csv` | Each scheduled lane, held and expected words, requested period, predicted setup result and spare margin beyond both allowances. |
| `plan.json` | Exact integer-fs settings and weights, input and output hashes, assumptions, and a list of disjoint windows proving how many settings full coverage requires. With retained settings, the list proves how many more are needed. |

A negative local tolerance means even perfect delivery at the nearest setting falls short. The global tolerance is the largest symmetric error for which the best score can still be achieved with the chosen number of settings. The planner checks the optimum one femtosecond later. It allows a new choice of cases and periods at each bound.

The verifier uses the configuration in the receipt and checks the supplied CSV against its hash, then regenerates every output byte. Keep the original configuration and file hashes somewhere independent when freezing a prediction. A self-consistent receipt cannot establish when a file was created or who authored it. Reports include input labels and data. Keep private results local.

### Rebuild from source

At the repository root, substitute `python3 -B -m clockplan` for the app command. The [study](results.md) gives the full research replay. The checked app contains the generic planner, synthetic starter and **derived** CSV examples from public model records. It excludes the original timing archives, test outputs and local input files.

~~~sh
python3 -B -m clockplan.package --exercise
python3 -B -m unittest discover -s clockplan -t . -v
~~~

The app SHA-256 is `df2024d473dc2a5618713962fbd1e73b5c18290759338fbd33a039fafccd67de`. Verify with `shasum -a 256 silicon-verdict-clockplan.pyz`. The package check compares all 17 members byte for byte and runs the rebuilt tool from an empty directory. Add `--exact` to require the same compressed stream. Different compression libraries may encode the same payload differently.
