# From raw timing reports to a clock plan

[Planner](README.md) · [Replayed case](raw-case.json) · [Digital fault checks](simulation.json) · [Report reader](opensta.py)

Start with the [portable app](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-clockplan.pyz) and Python 3.12 or later. Try the synthetic example in a new folder. It maps a 17-bit transition, a reference check and a hold report to one request of 770 ps.

~~~sh
python3 silicon-verdict-clockplan.pyz --example-map example
python3 silicon-verdict-clockplan.pyz --sta-map example/map.csv --budget 1 --out plan
python3 silicon-verdict-clockplan.pyz --sta-map example/map.csv --verify plan
~~~

Open `plan/index.html`. The clock label, estimates, observable bits, and spare margins come from the selected rows. `plan.json` records SHA-256 digests of the map, every report read and the derived lane CSV. Verification rejects a changed report even when it would produce identical periods. The tool keeps the source data where you put them. Output can include sensitive pin, stimulus and file names. Keep it private until authorized for release.

## Adapt the example

Use a settled transition with an independently known expected word and a checked logical-to-physical pin map. Put the map and reports together in one directory. Use ordinary files and local basenames ending in `.json` or `.rpt`, up to 32 MiB per report. The importer reads data only. It never runs a design, shell script or timing command.

The [lane format](README.md#bring-your-own-circuit) explains `case`, `run`, `lane`, `method`, `bit`, `held`, `before`, `after`, `stimulus`, `weight` and `clock`. Include all of them in the map. Replace the numeric setup and hold columns with these fields.

| Field | Required meaning |
|---|---|
| `timing_clock` | Actual OpenSTA source and target clock name, distinct from the planner's grouping label. |
| `period_ps` | Reference period used in the timing analysis. |
| `uncertainty_ps` | Single nonnegative clock uncertainty already included in both setup and hold. The planner's model and delivery allowances are extra. |
| `setup_file`, `setup_count` | File and expected number of maximum-delay checks, including those at other pins. |
| `directions_file` | Matching full timing report with input pins and path directions. Leave empty only when the JSON contains complete `sv_transition` annotations. |
| `startpoint`, `endpoint`, `launch` | Exact data pin names and data launch direction, `rise` or `fall`. The output direction follows from the expected before and after words. Leave all three empty for a control. |
| `hold_file`, `hold_count` | One minimum-delay report and expected check count shared by all rows of a run. The smallest reported slack applies to the run. If unavailable leave both empty. Missing evidence blocks selection unless you request `--setup-only`. |

The importer requires an ordinary rising-edge, single-cycle, same-clock path with propagated clock traces and zero input clock latency. It rejects multicycle paths, explicit path delay overrides, path margins, unmatched endpoint signs, duplicate matches and inconsistent clock accounting. A control row takes the worst setup requirement over the entire report. Put unrelated paths in separate reports.

**OpenSTA reporting.** Keep identical constraints, path selection, design and uncertainty for the two formats. For a selected maximum-delay query, use `-digits 8 -format json` and repeat the query with `-digits 8 -fields {input_pin} -format full`. The [OpenSTA report writer](https://github.com/The-OpenROAD-Project/OpenSTA/blob/master/search/ReportPath.cc) provides JSON clock, pin, slack and margin fields. The full path is required here when individual JSON data transitions are absent. The paired text reader supports nanoseconds, with increment, cumulative time, direction and pin on one line. It matches the complete contiguous data pin sequence, checks the cumulative arrivals and rejects ambiguous repeats. The project archive uses its [annotated reporting build](../asic/carrytile/bypass/direction_audit.py).

Use a minimum-delay JSON query to screen hold. The clock path and margin checks assume a single uncertainty value shared between setup and hold for the run. If different constraints or report versions make this contract unsuitable, use a separately validated [lane CSV](README.md#bring-your-own-circuit) and document the translation. A matching pin sequence cannot establish that the proposed stimulus sensitizes the entire transition in silicon.

The reader uses decimal seconds for the reported times. It reproduces the sign of setup or hold slack and the binary32 subtraction of the independently reported arrival and required times. It checks the clock terms against the declared period and uncertainty, allowing the larger of 0.5 fs and four single-precision relative epsilons on the time scale. That check detects gross mismatches. It cannot independently resolve a one-femtosecond change to a 125 ns period. Setup follows the existing archive convention of subtracting slack rounded to integer femtoseconds from the reference period. Hold slack is rounded downward, so a small negative value cannot turn into a pass.

From the checkout, the importer can also write the normalized `lanes.csv` and its separate receipt. The other commands below use existing published timing records and the project's checked simulation inputs.

~~~sh
python3 -B -m clockplan.opensta example/map.csv --out converted
python3 -B -m clockplan.opensta example/map.csv --verify converted
python3 -B -m clockplan.raw_case
python3 -B -m clockplan.demonstrate --roster
python3 -B -m unittest -v clockplan.test_reports
~~~

## A check against 14 original OpenSTA reports

Select the [routed stage 108 pair](../asic/carrytile/early/) at typical, A = 31, Q = 0, starting carry zero. Flipping carry advances the sum from 31 to 32. Bit 5 rises on all four data lanes. Use the uncomplemented launch, require the entire bypass and include both unrestricted control groups. Per order this takes two arithmetic, two bypass, two control and one minimum-delay report. The single-cycle reference was 125 ns with 250 ps uncertainty in the timing model.

The [raw reader](raw_case.py) streams the archived queries in memory, regenerates the input rows and compares them with the independently stored period tables. At ±25 ps each of static threshold error and delivery error, the first and last usable integer settings are

| First lane | Usable period in ps | Example request in ps |
|---|---:|---:|
| Direct | 44,814–44,817 | 44,815 |
| Neural | 45,040–45,204 | 45,202 |

The disjoint ranges prove one setting cannot work. The two listed requests survive ±26.802 ps of clock error under the model. This one input checks the mechanism in the [larger enumeration](results.md). Its selected bits do not establish a whole-word operating boundary.

## What the stopped output can see

The [Icarus replay](demonstrate.py) checks every stage 108 input class that passes the reversal and timing screens at typical if visibility is ignored. Its 78 distinct classes include all 29 with four observable bits and **49 negative controls**. The numbers of hidden targets per class are 0, 1, 2, 3 and 4 in 29, 10, 14, 10 and 15 cases respectively. These are representative classes with unequal population weights.

Run `python3 -B -m clockplan.demonstrate` with Icarus Verilog and the [pinned standard-cell models](../characterization/library.py) available. It builds one temporary simulation at a time. Keep the independent reference calculation, control phases and scans intact when adapting the test to another implementation.

Each layout receives four programs per class. They toggle the carry through the arithmetic path and through the matched bypass, then repeat both with the carry held. The bypass disables both arithmetic decoders. The simulator receives the commands and target bit positions. An external integer model calculates the expected snapshots. Both scans read 27 addresses in forward and reverse order.

| Per layout | Programs | Returned bytes | Forced register reads |
|---|---:|---:|---:|
| RTL | 312 | 33,696 | 0 |
| Mapped | 312 | 101,088 | 624 |
| Routed netlist | 312 | 101,088 | 624 |

For each gate program, force one target at a time to its preloaded value and verify the changed and released scans. For the toggling arithmetic phase on each layout, 92 of 156 such tests change the scan and 64 leave it unchanged. Holding the carry swaps the two counts. The bypass repeats the same pattern. Both gate tiers return identical byte streams in each layout. The [summary](simulation.json) retains the input and response hashes, negative control IDs and per-phase counts. Fresh simulation verifies all 471,744 bytes and 2,496 injections against the reference and the saved hashes.

**Hardware remains on hold.** The simulator uses functional edges. No period from the planner drives a simulated or physical clock here. A forced register models a retained write, one possible symptom. The experiment does not characterize setup violations, metastability, jitter, energy, or any physical device.
