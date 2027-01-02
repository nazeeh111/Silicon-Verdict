# Silicon Verdict

**Which equivalent circuit would you fabricate, and what would you lose if you picked the wrong one?**

**[What the input counts miss](https://nazeeh111.github.io/Silicon-Verdict/activity/)** · [Reproduce the study](characterization/pairing/) · [Offline decision tool](output/replication/silicon-verdict-activity.pyz)

Two workloads agree on every pair of input waveforms but reverse the simulated energy ranking of two carry circuits. At 720 ps the missing information matters. At 90 ps the same summary already settles a choice within 0.05 fJ. In a [separate partial-product test](characterization/pairing/transfer/), adding a conventional majority cell settled all six nominal comparisons without another workload count.

Silicon Verdict is an open arithmetic and DSP benchmark, an iCEBreaker prototype and a paired IHP test macro. It freezes predictions before evaluating a later stage. It keeps model estimates, simulated interfaces, programmed boards and manufactured chips in separate evidence records.

**Pre-silicon pilot.** No chip has been submitted or fabricated. No board has been tested. The public challenge accepts entries for reproducible evaluation. Physical selection depends on signoff, funding, equipment and explicit approval.

[Explore results](https://nazeeh111.github.io/Silicon-Verdict/) · [Test a placement decision](https://nazeeh111.github.io/Silicon-Verdict/margins/) · [Check a timing table](https://nazeeh111.github.io/Silicon-Verdict/race/) · [Choose the next test](https://nazeeh111.github.io/Silicon-Verdict/next-test/) · [Change one carry bit](https://nazeeh111.github.io/Silicon-Verdict/one-tile/) · [Enter SV Open 01](benchmark/README.md) · [30-page preprint](output/pdf/silicon-verdict.pdf) · [arXiv LaTeX](paper/silicon-verdict-source.tar.gz) · [Replicate](docs/replicate.md)

**[What should you measure?](https://nazeeh111.github.io/Silicon-Verdict/compare/)** Compare fixed and adaptive tests, keep the actual readings or plan a third comparison if the timing forecast fails. Replay either answer, remove a channel and [check the proof offline](bench/filter/duel/). [Get the Python kit](output/replication/compare.pyz) or [read the seven-page paper](output/pdf/what-to-measure.pdf).

**[Which circuit stays ahead as wire delays change?](bench/filter/stress/outcomes.md)** A queue stopped after 64 of 120 placements. Eight designs won throughout the specified range. On two other tasks, no fixed choice could meet the target. All ten proofs used the fewest possible reports for their conclusions. The nominal order with the same stopping test tied the adaptive queue. [Remove one report](https://nazeeh111.github.io/Silicon-Verdict/margins/#reserve-11-15) or [download the offline kit](docs/downloads.md#check-placement-margins-and-compare-your-own-rtl) to test your own Verilog. [Read the proof](output/pdf/placement-margins.pdf) and [rebuild the paper](paper/placement/).

[Try both matched controllers without cloning (111 KiB)](docs/downloads.md#try-the-two-matched-controllers-without-cloning) · [Download the one-tile kit (3.68 MiB)](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-one-tile.zip) · [Verify it offline](docs/downloads.md#replay-the-one-tile-experiment) · [Step through two FPGA simulations](https://nazeeh111.github.io/Silicon-Verdict/burst/) · [Inspect clock uncertainty](https://nazeeh111.github.io/Silicon-Verdict/clock/) · [Rehearse the lab handoff](docs/continuation.md)

**[Extended paper](output/pdf/silicon-verdict-full.pdf)** · [Standalone LaTeX](paper/technical/silicon-verdict-full.tar.gz) · [Reproduction guide](paper/technical/README.md). The extended edition includes the decision proofs, placement diagrams, voltage comparisons, and external data analyses.

**[Which clocks distinguish the two circuits?](clockplan/)** [Open a worked report](https://nazeeh111.github.io/Silicon-Verdict/clockplan.html) or [download the offline planner](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-clockplan.pyz). Give it timing bounds and transitions. It checks which tests survive the clock error, finds the fewest settings and quantifies the cost of keeping an existing one. [See why all 64 best first settings exclude the best pair](clockplan/results.md) in one adder model. [Read the paper and reproduce each table.](paper/capture/)

**[What survives a lost calibration?](https://nazeeh111.github.io/Silicon-Verdict/reserve/)** Reject one clock setting and see which cases remain complete. In a four-setting adder model, protecting the same four cases costs one part in 8,388,608 of worst-case coverage. [Reproduce the two searches or check your own plan.](clockplan/reserve/)

**[How much observation error can the design tolerate?](asic/carrytile/early/clock_charge/precision/)** In one extracted capacitor model, adding a ninth clock wire raises the best error limit from 0.00058 to 0.03117 fF. [Run the offline checker](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-wires.pyz) on the six comparisons or optimize your own response matrix. [Read the ten-page access study and download its LaTeX source.](paper/observations/)

**[Trade places on six new layouts](https://nazeeh111.github.io/Silicon-Verdict/orders/).** Exchange the two adders and the mean winner changes in every width and corner pair under uniform inputs. In six of the nine pairs, both gaps exceed 50 ps. Compare [the frozen forecasts and decision costs](asic/carrytile/encoded/layout/decisions.md) and inspect the [separate process checks](asic/carrytile/encoded/layout/process-results.md). These are modeled layouts.

**[When an Adder Test Misses the Carry Chain](output/pdf/paired-adders.pdf)** · [arXiv source archive](paper/orders/paired-adders-source.tar.gz) · [Rebuild the paper](paper/orders/) · [Check the clock experiment](bench/carrytile/orders/). The best shared setting for the eight-bit pair at typical covers 25% of uniform inputs, all at bit 0. Requiring higher targets reduces the optimum to 1 in 512. [Replay six designs and inspect 1,248 forced-register cases without cloning (104.4 KiB)](docs/downloads.md#check-the-six-layouts-and-the-low-bit-result).

**[Two reversals on one layout](https://nazeeh111.github.io/Silicon-Verdict/inputs/).** On the original matched layout at the typical corner, Direct led by 73.464 ps on the inputs the first timing query could score. Checking both transition directions put Neural ahead by 69.096 ps on that same subset. Including the missing 62.5% of inputs under uniform weighting put Direct ahead by 166.738 ps. These are mean differences in estimated periods. [Read the 12-page paper](output/pdf/adder-rankings.pdf) · [Get the arXiv source](paper/controls/adder-rankings-source.tar.gz) · [Check the internal gates](asic/carrytile/bypass/pin-results.md).

**[Choose before placement](https://nazeeh111.github.io/Silicon-Verdict/assignment/)**. On the two recorded one-tile layouts, Signed minimizes the worst extra modeled period across three corners. The first possible tie is with Direct under separate timing errors and with Binary under a shared bias per program. [Recheck all 384 endpoint estimates](benchmark/assignment/). The result applies to the six known contexts.

**[When a correction fails](https://nazeeh111.github.io/Silicon-Verdict/filters/).** A timing correction trained on three terms helped in all four changes on [24 accumulators](https://nazeeh111.github.io/Silicon-Verdict/choice/). We then froze its choices on 64 four-tap filters. It helped twice and hurt nine times. Mean worst-case loss rose from 18.506 to 25.854 ps in routed timing estimates. [Read the 12-page paper](output/pdf/timing-transfer.pdf) · [arXiv source](paper/selection/timing-transfer-source.tar.gz) · [Recompute both studies](benchmark/sparse/fir/).

**[Predicting reversals on 37 filters](benchmark/sparse/polarity/consensus/).** [Inspect the pairs and test the sensitivity bounds](https://nazeeh111.github.io/Silicon-Verdict/polarity/). At 111 comparisons each, a learned search found 56 reversals, closest mapped margins found 48, simulated disagreements found 14 and a reference draw found 6. Only the reference found the one reversal over 50 ps at both stages. The proposed circuit selector tied the mapped rule. The [full census](benchmark/sparse/polarity/consensus/records/census.csv) now covers 64 altered-sign functions.

[Do more reversals reveal costlier choices?](output/pdf/paired-timing-errors.pdf) With one distinct pair per task, the learned search found 25 reversals against 24 for closest margins. It exposed 29.904 ps less total delay across those separate decisions. This [retrospective comparison](benchmark/sparse/polarity/consensus/cost/) has an exact tie within 0.787 ps of error per routed netlist. [Rebuild the paper](paper/scenarios/).

**[Does the cheapest circuit win?](https://nazeeh111.github.io/Silicon-Verdict/sparse/)** We ran the released Trace-RTL-1B Boolean policy twice and checked 216 distinct Verilog implementations. A change that recovered eight full adders lost nine exact minima on net across 257 other function classes. [Inspect the timing exclusions, paired decisions and exact cost proofs](benchmark/sparse/).

## What does a win tell us?

[Check the first clock edge](fpga/dualpol/launch.md) · [Download the offline lab kit](output/replication/silicon-verdict-e-series.zip) · [View simulated pin replies](fpga/dualpol/)

All 9,660 simulated register responses matched. Only six of 24 reference-path pairs passed the combined test for the desired transitions and conservative first-edge sampling. The 24 cases reuse four layouts and three library corners. No device was tested.

**[Follow a carry decision](https://nazeeh111.github.io/Silicon-Verdict/carry/).** We reproduced a [released Trace-RTL carry pilot](benchmark/trace/), tested 420 programs and [froze predictions](benchmark/trace/forecast.md) before the 522 held-out IHP layouts. The fitted selector and uncorrected product made the same 12 reference choices. Both won 11 times with 0.809% mean regret. Mapped period alone won nine times with 0.463%. The expensive miss was a 23-bit add/subtract circuit. [See every decision and qualification flag](benchmark/trace/results.md).

**[Check the cost of a repair](benchmark/trace/diode.md).** Of the 522 later orientations, 18 had antenna flags and one missed setup. Separate reroutes cleared the flags under the same checks. They changed none of the five affected minimum-cost sets. Keep the [original test results](benchmark/trace/layouts.csv) separate from these retrospective estimates. No evaluated block is qualified for a shuttle by this comparison.

**[Inspect the stored bytes](https://nazeeh111.github.io/Silicon-Verdict/probes/#capture).** In [100 frozen transistor simulations](characterization/monitor/), 50 of 229 correct target bits occurred in wrong bytes. On four held-out words, a fitted rule reduced bit errors from 11 to 4 out of 192. It saved no bit-level choices and cost four extra failures when scored on whole bytes. These were new inputs on known gates.

**[Compare all four designs](https://nazeeh111.github.io/Silicon-Verdict/probes/#path).** The [path study](characterization/variation/results.md) used 612 simulations. The predicted Skew–Binary reversal held across all 49 primary comparisons. On the exchanged placement Binary always beat Skew and always lost to a third design. Restricting selection to that pair cost at least 194.999 ps summed across the two placements in each comparison. This follow-up measures modeled propagation to D, before capture.

[Trace an error through a shared gate](https://nazeeh111.github.io/Silicon-Verdict/shared/) on either decoded FPGA image. Eight simulated bytes can agree on the wrong answer. One input detects each modeled inversion, and three distinguish every separable group. [Data and proof](fpga/stopped/sites/shared.md) include the failed guard checks.

[How soon can a failed test stop?](output/pdf/stopping-costs.pdf) Three operand pairs minimize a strict digital screen across four FPGA images. The [proof](fpga/stopped/sites/pairs/adaptive/remap/edges/boundary/) accounts for every control field. It finds 3,117 detectable cases, 53 indistinguishable passes and a minimum of 3,782 trials. [Reproduce the paper](paper/screen/).

[Try the fifth probe](https://nazeeh111.github.io/Silicon-Verdict/fifth/). Three simulated faults passed four one-edge serial checks after remapping. [The longer preflight](fpga/stopped/sites/pairs/adaptive/remap/edges/) exposed one on the second edge. Two required the fifth input, 266. [Replay the data](fpga/stopped/sites/pairs/adaptive/fifth/) and see how [the same test moves between layouts](fpga/stopped/sites/pairs/adaptive/remap/ports/serial.md).

[Inspect two simultaneous changes](https://nazeeh111.github.io/Silicon-Verdict/two-faults/). Even the two echoes can pass with eight wrong answers. Compare [the shortest test orders](fpga/stopped/sites/pairs/minimum.md) on the recorded simulations and try corrupting an answer. Five inputs identify the class, eight handle a known loss and twelve can correct one unknown substitution. The [two serial replays](fpga/stopped/sites/pairs/wire.md) agree on all 1,120,064 bytes per run. [Read the paper](output/pdf/shared-logic.pdf) or [rebuild the LaTeX](paper/sites/).

[Remove a diagnostic packet](https://nazeeh111.github.io/Silicon-Verdict/identity/) to see what a label error could cost. Four masked tests protect the winning method for the two released maps. A common schedule across all 2,520 labelings needs six. The [eight-test check](bench/fourway/identity/) also separates two constant responses. Replacing a circuit by a functionally equivalent one on the same enable can still escape detection. The [cost analysis](bench/fourway/identity/decisions.md) uses known routed timing and a stated error model.

[Inspect a full test cycle](https://nazeeh111.github.io/Silicon-Verdict/preload/) or [replay the proof](bench/preload/). The 65,536-input sweep takes at least 98,739 data writes under the stopped-read protocol. One order meets that bound. It saves 24.89% of cyclic rising edges against reloading all three bytes. Both savings forecasts failed. RTL and routed simulations on both assignments returned the same 4,194,336 stopped bytes. No timing or energy gain has been measured. [Eight-page proof and limits](output/pdf/stopped-clock.pdf) · [Rebuild the note](paper/preload/).

## Can the chip test the prediction?

**[Does a correct answer prove the write happened?](paper/retention/)** With eight protected bits per lane, each adder order exposed a simulated missed write at both chosen positions in 255 of 256 reference requests. A deliberately difficult set gave 16 of 66. [Read the 10-page paper](output/pdf/capture-visibility.pdf) · [Download the arXiv source](paper/retention/capture-visibility-source.tar.gz) · [Replay the raw register scans](asic/carrytile/encoded/#independent-check-of-the-pin-records).

**[Can a bit fail without changing the answer?](bench/carrytile/complement/)** Two complementary inputs exposed each simulated retention fault on one of the two tests. Transferring the original target list missed 174 nominations on two new placements. A [second sweep](bench/carrytile/complement/#what-happened-when-we-tested-every-changing-bit) checked all changing bits in 310,272 injections across eight layouts. A fault confined to one input can still be invisible.

**[Try a missed write in the capture lab](https://nazeeh111.github.io/Silicon-Verdict/bit-lab/).** The earlier inputs exposed 359 of 720 nominated bit faults. The new inputs exposed 620 in gate simulation. In a separate transistor simulation, the eight preselected arrivals shifted by less than 1 ps each at the typical corner. [One other bit shifted by 8.899 ps](https://nazeeh111.github.io/Silicon-Verdict/bit-lab/#page=signals&view=1&d=neural&pin=29&pair=modular&z=zoom). [Inspect the voltage data](characterization/transient/preload_exchange/) or [replay the fault injections](bench/carrytile/targets/).

[Test a list of unavailable sites](https://nazeeh111.github.io/Silicon-Verdict/fallback/). On the [December 27 drawing](characterization/shuttle27/expanded/branches/routes/refresh/), the [same three branch assignments](characterization/shuttle27/expanded/branches/routes/) cover any **fourteen** further withdrawals if local slots can change. This is the smallest such menu. Fifteen specific losses block every panel. Three forced placements passed digital simulation in all three models. [Replay the archives](characterization/shuttle27/expanded/branches/routes/#independent-replay) or verify the planner's JSON download. No sites are reserved.

[Prepare for lost shuttle sites](characterization/shuttle27/expanded/branches/). Choosing the branches first leaves a choice of slots after any nine site losses on the December 26 map. Ten disjoint panels suffice. Keeping the preferred addresses as an additional option requires eleven. All eleven passed the official placement check, and three digital models passed the full workload on the preferred panel.

[Try a placement on the dated shuttle maps](https://nazeeh111.github.io/Silicon-Verdict/shuttle/) or [verify the relocated eight-block test](characterization/shuttle27/expanded/relocation/). Selector 417 was no longer free on December 24. Moving the first pair to 420 and 484 preserved all 23,808 reference bytes and 1,539,648 preload bytes in each of three digital simulations. These sites are examples. No reservation or fabrication submission has been made.

**[A one-tile comparison](asic/carrytile/)** pairs three 32-bit adders in both orders. Direct led Neural by 672.827 ps at the typical library corner and fell behind by 206.129 ps on exchange. Conventional Skip 8 won all twelve matched comparisons in which it appeared. The [exact position test](asic/carrytile/position-model.md) puts the smallest possible worst-case residual after fitting one lane adjustment at 175.428625 ps. All six layouts passed the recorded block checks. These are timing estimates. [Read the derivation](output/pdf/silicon-verdict.pdf) or [inspect the scores](asic/carrytile/records/comparison.json).

**[Explore a ranking reversal](https://nazeeh111.github.io/Silicon-Verdict/carryspan/).** After a lane exchange, the small Trace-RTL pilot's Neural adder went from a 503 ps lead over Direct to a 634 ps deficit at the typical corner of the placement retry. The conventional Skip 8 design ranked first in both. The [four layouts](asic/carryjoint/) include one disqualifying fanout failure. The explorer traces 6,144 arithmetic and bypass pairs through the timing model and the exact command sequences. [Verify the data offline](asic/carryjoint/independent.py).

A [new single-clock panel](asic/offset/) delays a common data transition and samples all eight lanes on the next edge. In static timing, the worst arithmetic requirement moved into the planned 20–100 ns window. Direct beat the predicted winner, Skew, in both matched layouts. Taking separate maxima before subtracting the bypass reverses five of 36 bit-7 signs on those two layouts. The [wiring and timing reports](asic/offset/records/) also show why a later tap can have an earlier capture threshold. The one-tile exchange failed placement. No measurement has been made.

The [eight-layout comparison](manufacturing/comparison/README.md) found four held-command period contrasts at an assumed 25 ps error radius. **None passes the added requirement that every limiting path can be exercised** in both copies at all three corners. Two solvers checked all possible ordered operand pairs. The result applies to the specified pin changes and stable side inputs. A different path could still determine the first physical failure.

[Inspect 2,304 paths](https://nazeeh111.github.io/Silicon-Verdict/exercise/) · [See a placed circuit](https://nazeeh111.github.io/Silicon-Verdict/paths/) · [Reproduce both minimum workloads](characterization/exercise/README.md)

The seven electrically eligible layouts have 252 limiting paths. Of these, 77 meet the stability rule. The original 383 transitions cover 57. Four additional trials are necessary and sufficient to cover the remaining 20. The [supplement](characterization/exercise/supplement.json) is separate from the [frozen workload](manufacturing/predictions/).

For bring-up, an [11-pair diagnostic](fpga/workload.md#compact-diagnostic) reaches all 77 supported paths from scratch. An independent gate evaluator found eleven mutually incompatible cases. The [FPGA simulation](fpga/diagnostic-frames.jsonl) checks the operand transactions. Physical path delays remain unmeasured.

In a [second chip experiment](characterization/toggle/README.md), **zero of four** frozen one-bit tests transferred between two mappings of the same RTL. One predicted order reversed at both copies and all three corners. A [follow-up search](characterization/crossmap/README.md) tested every eligible input and bit across the two disclosed layouts. Ignoring reference timing would admit 156,400 combinations. Including it leaves none, even with no added uncertainty. [Explore the four predictions](https://nazeeh111.github.io/Silicon-Verdict/decisions/).

The [two- versus four-tile test](characterization/footprint/) used the same inputs and observed bits on both layouts. The larger layout cleared two conditional timing comparisons when allowed its own inputs. Neither survived the second timing model.

A [new placement of two conventional adders](asic/carrytile/density82/) tests how much the timing gap moves. Both detached fill proposals reached 35% Metal2 coverage at 420 nm edge clearance. The [six-block check](asic/carrytile/density82/records/neighbors.json) covers inserted metal across abutting tiles. Integrated clearance remains open.

A [controlled enclosure change](manufacturing/panels/powerpads/) cleared the selected carrier rules at 35.003348% Metal2 coverage. The original layout's SPICE export reproduced byte for byte while the intermediate capacitor count changed. The edited block needs independent timing and integration checks.

The [transistor comparison](manufacturing/devices/) matches all eleven original GDS layouts hierarchically and rejects 22 deliberate faults. The reference block still fails flat port recognition and four standalone density checks. Fabrication remains on hold.

The [two-vehicle rehearsal](bench/lineage/) asks if one run could train a correction for the next. On four tasks a change of edge monitor moved the number with clear static control margins from zero to four. Only three of eight revised comparisons also separated the periods at both copies and all three corners. [Inspect the control margins](https://nazeeh111.github.io/Silicon-Verdict/controls/) or [repeat the calculation](bench/lineage/monitor/).

[Test one clock across both copies](https://nazeeh111.github.io/Silicon-Verdict/readout/). Of 11,145,688 eligible input and bit combinations in a [shared-input search](bench/lineage/period/), none cleared the static control test in the SDF screen at ±25 ps. None of 32 frozen choices passed both timing models. A [follow-up](bench/lineage/pulses/) timing only the active controls found two guarded subtraction openings in eight comparisons. Slow-lane setup can still pass without the 250 ps allowance. We [froze the expected output bits](bench/lineage/aperture/frozen.json) before the separate capture simulation.

[Move the clock across two timing builds](https://nazeeh111.github.io/Silicon-Verdict/headroom/). Both builds accept four of six fixed periods. At the fast corner, two replicas require incompatible spacings for one subtraction. [Check the paths](bench/lineage/outline/response/history/builds.md) or [test a proposed sampling rate](bench/lineage/sampling/). In a separate [transistor comparison](bench/lineage/headroom/), predicting more stored bits did not translate to choosing a successful pulse in every case.

## Did a learned cut cost help?

The [registered Trace CPU experiment](benchmark/cutmap/) gave **seven wins and nine losses** against the same mapper with zero weights. The predicted reduction in mean regret failed. Four ideal-wire rankings reversed after routing, all within the declared timing sensitivity. The [downloadable rankings](benchmark/cutmap/verdict.json) include both orientations, ties and stress cases. Read the [seven-page analysis](output/pdf/cut-transfer.pdf) or [rebuild the standalone source](paper/cutmap/).

The [fill explorer](https://nazeeh111.github.io/Silicon-Verdict/toggles/) lets you move through all 65,536 byte pairs. [One held-out word](https://nazeeh111.github.io/Silicon-Verdict/toggles/?pair=exchange&mode=reversal&word=56865&rule=6) defeats an interpolation fitted on training inputs. The [two translated layout pairs](manufacturing/toggles/shift/) test whether a bound can certify a choice on previously unscored geometry. These studies use extracted models.

In the [shared-error test](manufacturing/toggles/shared/), matching edges in two layouts have the same fractional error. At one percent the first bound left 43 cases open. [Replaying the voltages](manufacturing/toggles/shared/refined.md) certified 20 stable orders and found 23 reversals. [Read the proof](output/pdf/signed-fill.pdf) or [rebuild the nine-page note](paper/toggles/).

[How many repeated inputs can change the choice?](https://nazeeh111.github.io/Silicon-Verdict/repeats/) At 1% common error and 25 ppm separate error, West keeps its lower modeled score for every allocation of up to **46,426 extra launches** in Mixed and **24,300** in Swapped after one full sweep. In each assignment a specific input repeated one more time can reverse the order. The [second calculation](manufacturing/toggles/mixture/turnover.md) settled all 659 counts left open by the [first screen](manufacturing/toggles/mixture/counts.md) on the same data. [Six-page proof](output/pdf/workload-boundaries.pdf) · [LaTeX and checks](paper/mixture/).

## Does the FPGA choice carry over to ASIC routing?

On [twelve new filters](benchmark/portability/), the FPGA rule picked eight ASIC-model winners. The pre-placement ASIC rule and its learned correction made identical choices and picked ten. Both averaged 0.081% excess period. [Follow the rankings](https://nazeeh111.github.io/Silicon-Verdict/portability/) across two pin configurations and three cell libraries. These are diagnostic timing estimates.

## How much routing decides a winner?

[Remove a reading and check the cost](https://nazeeh111.github.io/Silicon-Verdict/race/). Six new smoothing filters needed **36 of 72 placement jobs** to establish six strict winners over three declared seeds. The later audit ran the other 36. A separate analysis of archived oscillator data shows how sensitive a choice can be to shared calibration. Bring a CSV, inspect the missing jobs and export both independent readers. [Try it offline](bench/filter/desk/) · [Experiment](bench/filter/assessment.md) · [Proofs and results](output/pdf/comparison-proof.pdf) · [LaTeX](paper/decision/comparison-proof-source.tar.gz)

On [88 new arithmetic tasks](benchmark/cutoff/), an adaptive search proved the winner in **743 simulated layout calls** across the cohort, compared with 749 for the registered fixed order. We actually ran all 1,760 layouts to check both policies. Among equally good training orders, 1,152 tied the adaptive schedule on the new tasks. [Try removing an observation](https://nazeeh111.github.io/Silicon-Verdict/queries/) · [Eight-page paper](output/pdf/layout-queries.pdf) · [LaTeX](paper/queries/layout-queries-source.tar.gz) · [Inspect the 32 development tasks](https://nazeeh111.github.io/Silicon-Verdict/representation/).

[Reveal the second placement](https://nazeeh111.github.io/Silicon-Verdict/mirror/) for any of 51 additional filters. In the 50 complete groups, two frozen policies each used the exact minimum of **64 opposite placements after 300 initial routes**. The sole changed initial choice increased the modeled period by 6.590 ps. An incomplete connection leaves the last group unresolved. [Read the evidence and limits](benchmark/mirror/), including all failed and repeated calls.

## What changed the choice?

For the two-tap filter `(3a + 5b) mod 256`, Split had a shallower generic gate graph than Direct. With fixed iCE40 pins the routed estimate favored Direct by 0.477 ns. [All seeds](data/train.csv) and [pairwise deltas](data/pairs.csv) are public.

| Pilot comparison | Strict order | Ties | Reversals |
|---|---:|---:|---:|
| Unit-delay simulation vs mapped depth | 81 | 87 | 23 |
| Unit-delay simulation vs FPGA routing estimate | 128 | 40 | 49 |
| Mapped depth vs FPGA routing estimate | 103 | 65 | 39 |

The eight tasks share seven recipes. The 168 pairs overlap. The reference sample and the deliberate disagreement search have [different denominators](data/summary.json). These comparisons cannot establish how often fabrication reverses a ranking.

The first residual model chose the wrong circuit on one of two withheld functions. Its mean excess period was **12.32%**, while direct synthesis chose the best median both times. See the [prediction commit](https://github.com/nazeeh111/Silicon-Verdict/commit/931d224384d97a0623743351ab230df3c34ac538), [scored decisions](data/regret.csv) and [second test protocol](docs/transfer.md). The first freeze was local, and publication came later.

On [24 new functions](docs/transfer.md) the refitted selector incurred 3.82% mean regret and direct synthesis 4.78%. The 95% paired interval for the difference was −4.49 to +2.77 percentage points. This test establishes no improvement. The [external calibration study](external/README.md) uses previously published recordings from other devices and keeps them outside the Silicon Verdict trial.

[Recalculate the oscillator choices](https://nazeeh111.github.io/Silicon-Verdict/anchors/). On historical external readings, the rule trained to reduce the cost of a wrong choice lost to the rule trained on prediction error by 365.859 ppm. One pair of devices accounts for every disagreement. The [calibration paper](output/pdf/calibration-gains.pdf) and [standalone LaTeX](paper/anchors/calibration-gains-source.tar.gz) show which two comparisons protect the ranking under the tested error model. [The study](external/anchors/) includes the choices published before scoring, the effect of removing a device and an exact sensitivity test for recalibration.

## Reproduce

[Download the verified prerelease](https://github.com/nazeeh111/Silicon-Verdict/releases/tag/v1.1.0-rc.1) · [2.24 MB offline carry kit](output/replication/silicon-verdict-carry.zip) · [Restore the 63-file package](docs/downloads.md)

The prerelease pins the pre-silicon evidence at `e74186f3`. Later studies on main are separate. Neither review files nor test images authorize physical use.

Clone this repository and open [docs/index.html](docs/index.html) in a browser for an offline explorer. Run the offline evidence audit with Python 3.12+ and checked-in data.

```sh
python3 scripts/replay.py
python3 -B scripts/rehearse.py --out build/handoff
```

The second command works offline in a fresh directory. It checks the example submission, replays serial responses and injected errors, regenerates the measurement and learning exercises and verifies both one-tile manufacturing holds.

The [replication guide](docs/replicate.md) explains how to add the fault tests, inspect individual logs or repeat full tool runs. To check just one area, choose one of these commands.

```sh
python3 scripts/report.py
python3 fpga/build.py --verify
python3 benchmark/entry.py benchmark/example/entry.json
python3 characterization/compare.py
```

The first command writes results in `build/report/`. The second checks the bitstream, timing summaries and 19 simulated UART replies. The example enumerates 65,536 input pairs. The last command audits 112 mapped proofs and 672 modeled timing cases.

For a fresh tool run, use OSS CAD Suite 2026-10-25 on PATH. On Linux x86-64 the pinned download helper is `bash scripts/ci-toolchain.sh`. The complete public [clean build workflow](.github/workflows/reproduce.yml) records the commands.

```sh
python3 test/verify.py --full
python3 scripts/screen.py train
python3 scripts/choice.py
python3 scripts/screen.py test
python3 scripts/report.py --data build/screen/data
python3 fpga/build.py
```

The first command checks 65,556 trials, a deliberate counter fault, a bounded protocol proof and a generic gate simulation. Replays reproduce a disclosed holdout. Use new designs and a new recorded freeze for a prospective experiment.

## The experiment

| Component | Inspect or run |
|---|---|
| Candidate generator | [Recipes and provenance](cases/provenance.md) · [Generator](scripts/designs.py) · [Model interchange](benchmark/propose.py) |
| Experiment design | [Pilot protocol](docs/study.md) · [Prior work](docs/literature.md) · [Inference](docs/inference.md) |
| ASIC | [RTL](src/project.v) · [Pins and transaction](docs/info.md) · [IHP mapping](data/asic/map.json) · [Physical design study](characterization/physical.md) |
| Fabrication files | [IHP packages, DRC, LVS and replays](manufacturing/README.md) · [Implementation review](characterization/routed.md) |
| Hardware prototype | [FPGA demonstration](fpga/README.md) · [33 directed pairs](fpga/workload.md) · [Build record](fpga/evidence/summary.json) |
| Measurement | [MicroPython firmware](firmware/sv_board.py) · [Raw traces and replay](bench/README.md) · [Separate phase experiment](bench/phase.md) |
| Model correction | [Interval-aware fitting and unseen-design evaluation](docs/learning.md) |
| Execution | [Fabrication and Virginia Tech facilities](characterization/access-and-cost.md) · [IHP workflow](.github/workflows/gds.yaml) |
| Paper | [LaTeX and source package](paper/README.md) |

Two independent launch and capture banks per recipe allow paired observations. Repeating the source does not force the same mapped topology. The experimental placement study exchanges the locations of the same realized banks. It does not replace foundry checks.

## Contribute

The [open call](https://github.com/nazeeh111/Silicon-Verdict/issues/2) accepts one graph and forecast per [pull request](benchmark/README.md). [Prepare an entry offline in 83 KiB](docs/downloads.md#prepare-a-competition-entry-without-cloning). A [working example](benchmark/vehicle.md) compiles a selected roster into a test macro. Independent teams can use the [replication call](https://github.com/nazeeh111/Silicon-Verdict/issues/1) to compare results. Submissions are data only. The [standings](benchmark/standings.csv) have no sample entries. A second build by the maintainers does not count as independent adoption.

[Apache-2.0](LICENSE) · [Third-party provenance](NOTICE) · [Contributing](CONTRIBUTING.md)
