# Would both pulses reach the test circuit?

**Eight of twelve** primary cases delivered a clock pair to the hypothetical project pin. The other four shared the earlier pad schematic and a fast or typical corner. Every wide-pulse guard passed. No clock was applied to a device. The model combines historical wiring, two alternative pad schematics and an SV5 load. Nothing assigns this project to either site.

[Inspect the signals](https://nazeeh111.github.io/Silicon-Verdict/feedback/#view=clock&corner=tt&site=high&pad=legacy&run=base&focus=ctrl_input) · [Location selection](records/locations.json) · [Pulse criteria](delivery.md) · [Core input study](../transient/)

## Why the input needs its own test

A trial can report a valid arithmetic word after **one** edge even when the operator asked for two. A timing prediction at the clock input says little about the pulse a pad and shared carrier can deliver. Counting transitions at the source misses a lost pulse, and the [status circuit](../../bench/feedback/README.md) can itself miss a third pulse. This motivates separate checks on both sides of the carrier.

The evidence starts with the [released TT0004 geometry](https://github.com/TinyTapeout/tinytapeout-ihp-0p4-foundry-submission/tree/66fb0eb377f4e565a6f7b275ad748bc21783f57a/release/v.1.0.0) and its [harness](https://github.com/TinyTapeout/tinytapeout-ihp-0p4/blob/e5834cb4dccc7cd4eee6e99d8a19492347f565a7/verilog/dv/mux/test_mux_tb.v). The [layout probe](records/outline.json) and [clock probe](records/route.json) trace 64 connected components, including pad 49, two spines, 17 multiplexers and 40 populated positions. KLayout supplies the polygons. Independent code reconstructs layer contacts, checks areas and perimeters and discretizes a [passive sheet model](mesh.md) from the older technology LEF.

The sum of passive first moments picks the two extreme positions, stub 26 at 346.284 ps and stub 34 at 525.423 ps. These scores omit active gate delay and output resistance. Halving the longitudinal spacing limit from 40 to 20 µm changed no selection and moved no score by more than 1 fs. The pad net alone contributes an estimated **313.703 fF** before pin loading. The last pad table point is 240 fF. We do not extrapolate that table.

### Are the two input models interchangeable?

The [pad study](pad.md) checks each schematic against its own Liberty at three input slews, three capacitive loads and three corners. All 54 conditions qualified on the tighter solver check. The 108 simulations give 617,766 recorded rows. Both schematic versions use the same project-era transistor model cards. A residual is the simulated value minus its table counterpart, in ps. Width change equals falling delay minus rising delay.

| Schematic | Median rise residual | Median fall residual | Median width-change residual | Range of width-change residuals | Largest solver change |
|---|---:|---:|---:|---:|---:|
| Earlier | −59.972 | −18.870 | 38.942 | −27.343 to 673.605 | 0.430 |
| Project era | −38.508 | −45.210 | −0.428 | −8.701 to 2.117 | 0.618 |

Medians in the width column are taken after differencing matched measurements. A difference of medians need not agree. The large discrepancy for the earlier model could reflect assumptions in the characterization, differences in the devices or both. Neither is a calibration against a physical pad.

## At the project pin

For each corner, the source separation is the center of a conditional model interval after removing the common 250 ps clock uncertainty. Each external high lasts half that period, capped at 1,000 ps. Both cycles must have ordered half-supply crossings, reach at least 80% and fall to at most 20% between highs. The table reports the nominal **rise-to-rise interval** at each loaded project pin. Units are ps. The last column gives the first and second high widths at stub 34.

| Corner | Input | Input cell | Stub 26 | Stub 34 | High widths at stub 34 |
|---|---:|---|---:|---:|---:|
| Fast | 965 | Earlier | One rise | One rise | Unresolved |
| Fast | 965 | Project era | 899.696 | 898.743 | 256.401, 355.104 |
| Typical | 1,462.5 | Earlier | One rise | One rise | Unresolved |
| Typical | 1,462.5 | Project era | 1,414.123 | 1,413.939 | 488.360, 549.772 |
| Slow | 2,333 | Earlier | 2,200.388 | 2,199.897 | 1,325.436, 1,471.351 |
| Slow | 2,333 | Project era | 2,312.840 | 2,312.814 | 660.295, 686.284 |

At the fast and typical corners the older pad's level shifter produced two pulses. At the far end of its output wire the intervening minima were 48.8% and 40.9% of supply, respectively. The selected AND gate produced one rising edge. In the fast project-era case the same controller input reached only 70.8% and 75.8% on its highs, yet later logic regenerated a full pair at the terminal. An intermediate amplitude diagnostic and a terminal qualification answer different questions.

### Controls and dependencies

| Change | Pairs delivered out of 12 |
|---|---:|
| Nominal termination and mesh | 8 |
| Finer mesh and tighter solver | 8 |
| Half project termination | 8 |
| Double project termination | 8 |
| Remove interconnect R and C, retain receiver loads | 12 |

There were 297,261 rows across 60 accepted trials. The 44 complete pulse pairs share inputs and models. They are **not** independent samples or a yield estimate. Each nominal pair kept its classification under refinement. The largest change across the measured separation, either high and the low gap was 0.139 ps. Neither this check nor the load sweep bounds systematic error. The no-wire experiment changes both resistance and capacitance and cannot attribute the full difference to either one. The [first two traces](rounding.md) had a 50 fs source-width error. They remain separate rejected records.

The [one-way test](cascade.md) takes the complete terminal waveform into a 36-register closure. The [joint test](joint.md) connects one route electrically to both the reduced circuit and the closure of all 124 registers. Both require independent checks of the clock, preload, references and final outputs. They leave the package, real carrier, external driver, non-clock delivery, power distribution, noise and process spread unresolved.

## Reproduce

From the repository root, the first group needs only Python 3.12+ and the files in the main branch. The second retrieves the pinned public library files and data branches. It never runs a simulator or executes stored content. For a disconnected archive with the public Git objects and libraries already installed, change `--fetch` to `--raw`.

```sh
python3 -m characterization.carrier.pad_audit
python3 -m characterization.carrier.audit
python3 -m unittest characterization.carrier.test_surface characterization.carrier.test_pulses characterization.carrier.test_delivery
python3 -m characterization.transient.export --check

python3 -m characterization.carrier.pad_audit --fetch
python3 -m characterization.carrier.audit --fetch
```

The full replay verifies the original files and [library manifest](libraries.json), reconstructs every circuit and compares the deck hashes. It recomputes crossing order, slew, swing, idle loads and the guard from the saved grids. The terminal sources retain every saved point from 14 ns onward. The separately simplified graphs never enter the calculations.

To generate new records, use a clean Linux tree for each experiment and follow the [workflow](../../.github/workflows/reproduce.yml). The simulator pilot, [OSDI extensions](extras.sh) and the matching input files must all pass first. Stage `transient-pad` runs the pad experiment. Stage `transient-route` runs the two nominal low-score typical cases. Stage `transient-delivery` runs each corner, omitting those two cases. The following receipts identify the original immutable branches.

| Input | Receipt | Local scores |
|---|---|---|
| Pad models | [Archive](records/transient-pad.json) | [54 conditions](records/pads.json) |
| Typical pilot | [Archive](records/transient-route.json) | [Two nominal cases](records/pilot-delivery.json) |
| FF | [Archive](records/ff/transient-delivery.json) | [20 cases](records/ff/ff-delivery.json) |
| TT | [Archive](records/tt/transient-delivery.json) | [18 additional cases](records/tt/tt-delivery.json) |
| SS | [Archive](records/ss/transient-delivery.json) | [20 cases](records/ss/ss-delivery.json) |

## A correct target bit with an incorrect word

The [directly coupled model](joint.md) connects historical stub 34 and the project-era pad to the extracted SV5 core. This retains distributed loading through the first buffer. The small circuit has 36 registers. The larger backward cone contains all 124 registers in 2,247 project cells with 17,358 transistor calls. It omits package effects, supply motion and the full readout tree. One external spacing per corner and a 5 ns guard were fixed before solving.

The [18 accepted direct-start trials](records/gmin/contrast.json) contain 204,716 time rows and 5,760 sampled state values. For the nine smaller circuits, changing the solver and DC startup left all 1,296 matched state observations and all nine decisions unchanged. The largest difference over 3,240 local transitions and the four delivered timing quantities was 1 fs at the recorded precision. This agreement tests numerical sensitivity on the smaller loads only.

| Model corner | Requested spacing (ps) | Pin at 36 registers (ps) | Pin at 124 (ps) | Wrong data bits of 96 at 124 | Largest pin change on refinement, 124 (ps) |
|---|---:|---:|---:|---:|---:|
| Fast | 965 | 898.725 | 898.716 | 19 | 0.082 |
| Typical | 1462.5 | 1413.939 | 1413.926 | 18 | 0.049 |
| Slow | 2333 | 2312.840 | 2312.839 | 18 | 0.029 |

Periods in the table use the coarser run. The last column maximizes the absolute change in period, either high width or intervening low. All 124 stored bits passed the wide guard at each corner. At the shorter spacings, both circuit sizes agreed with the earlier direct and one-way clock models on the low two bits. Skew captured them correctly. Binary missed bit 1. Every retained bit agreed across the two mesh and time settings. The one-way comparison also changes preparation and cannot isolate feedback loading.

The [full-byte reconstruction](../words/prior.json) gives a different picture. Both Binary bytes read **30**. The two Skew bytes read **4** and **0**. The correct result was **28**. All three corners and both numerical resolutions gave these same four bytes. This observation motivated a [separately specified follow-up](../words/plan.md) at intermediate external spacings. No timing point is a device measurement.

```sh
python3 -m characterization.words.prior
```

## Why some solver results are missing

The original Sparse solver supplied nine 36-register observations. All nine full-network attempts in the [reduced recording experiment](records/aborted/sparse.json) stopped. Seven preserved journals report timeout. The two earliest typical runs saved only their pilot. A [subsequent classification of the workflow messages](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49394047489) found the timeout category on both. Their original journal status stays unknown.

Changing to [KLU](matrix.md) allowed the run logs to reach the row and completion messages. All six typical jobs also reported singular-matrix diagnostics. The category summaries for [three small loads](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49394047489), [the full guard](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49397812554) and [both remaining full loads](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49401068802) do not establish their order or numerical adequacy. All six [incomplete records](records/aborted/klu.json) retain null outcomes.

The [follow-up](startup.md) changes the initial DC solution strategy while retaining the strict diagnostic checks. Its [reader](matrix_audit.py) compares all 144 sampled states and 360 local clock transitions of each matched small load with the earlier Sparse record. It withholds the associated load inference on a failed or missing control. The within-solver result remains separate.

```sh
python3 -m characterization.carrier.stalled
python3 -m characterization.carrier.matrix_audit
python3 -m characterization.carrier.stalled --fetch
python3 -m characterization.carrier.matrix_audit --fetch
python3 -m unittest characterization.carrier.test_matrix_audit characterization.carrier.test_startup
```
