# From the public benchmark to a device experiment

**Current decision — HOLD.** No Silicon Verdict FPGA or chip has supplied measurements. Nothing in a download, a passing check or a hash grants permission to power a board, reserve space, submit a design or spend money.

[Reproduce the evidence](replicate.md) · [Try the stopped readout](https://nazeeh111.github.io/Silicon-Verdict/burst/) · [Inspect clock resolution](https://nazeeh111.github.io/Silicon-Verdict/clock/) · [Offer a public replication](https://github.com/nazeeh111/Silicon-Verdict/issues/1)

## Do this first, without equipment

The [111 KiB paired kit](downloads.md#try-the-two-matched-controllers-without-cloning) needs only Python to check the two E designs and every simulated reply. With Yosys and Icarus it also exercises the selector, the independent scoreboards and five deliberate faults. The [fabrication decision](fabrication-window.md) and [Virginia Tech equipment review](virginia-tech-access.md) list the remaining prerequisites. Check [energy resolution](../bench/carrytile/rail_check/) before planning a power experiment.

For a hardware lab with no repository checkout, [download both routed E designs](downloads.md#inspect-both-routed-designs-without-cloning) and follow the [offline instructions](../asic/carrytile/bypass/paired_views/portable/). Choose which tests to rerun. Keep the fresh `lab.json` for each run and retain the raw report folders until review. The [reference jobs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52425161683) tested Windows extraction, masks, 60 timing runs and all six selector cases. An evidence-only check leaves the tool list empty.

Start with the [compact one-tile prerelease](https://github.com/nazeeh111/Silicon-Verdict/releases/tag/one-tile-v2) or reproduce a [202-event rehearsal](../bench/carrytile/measurement.md) from the current checkout. A separate [602-event exercise](../bench/carrytile/measurement.md#compare-three-preloads-on-the-same-device) counterbalances the three frozen preload choices. It marks identical inputs and any timing targets that could pass on a retained bit. The two-lane protocol requires a continuous clock record through both scans. The [routed gate checks](../bench/carrytile/) identify read pulses that are invisible in all 142 stored bits.

For a separate test of decisions made before routing, [explore the 24 four-term tasks](https://nazeeh111.github.io/Silicon-Verdict/choice/) or [recompute the losses and error bounds](../benchmark/sparse/accumulate/). Keep the predictions and routed timing estimates separate from any later measurement.

For the [placement lab](https://nazeeh111.github.io/Silicon-Verdict/carryspan/), run `python3 -IB asic/carryjoint/independent.py` and `python3 -IB asic/carryjoint/certify.py 60`. Expect four ranking reversals on the retry with three robust to the specified perturbation. The registered schedule solver stopped on one budget. The separate enumeration in [the diagnostic](../asic/carryjoint/after-stop.md) does not change that result. Use the [dated shuttle drawing](../characterization/shuttle27/space/) before assuming any rectangular footprint can fit.

From a clean checkout on Linux or macOS with Python 3.12 or later, choose a new output directory.

```sh
git rev-parse HEAD
python3 -B scripts/rehearse.py --out build/handoff
cat build/handoff/receipt.json
git status --porcelain
```

This [rehearsal](../scripts/rehearse.py) uses the published command line interfaces and standard library. It refuses to replace a run. Report the commit, Python version, receipt digest and any failed stage in the public replication issue. The receipt appears only after all five stages succeed. An interrupted directory is useful for diagnosis.

| Receipt section | What to check | Evidence class |
|---|---|---|
| `entry` | All 65,536 input pairs for the competition example. Save the RTL digest and verify the forecast stage. | Functional enumeration |
| `stopped` | Both assignments return 18 serial replies each. The separate error exercise retains bad bytes at 6 and 7 and a bad selected bit only at 7. | Decoded image simulation and a separately labeled injection |
| `acquisition` | Recompile and replay 116 events with a synthetic rail and 71 timing-only events against two different plans and terminal digests. | Artificial voltage, timing and device records |
| `prospective` | Rebuild a model and forecast, compare them with the [exact-clock exercise](../bench/lineage/implementation/fixture/exact-clock/) and replay the sealed score. Keep the absent device in the result. | Software test of the learning procedure |
| `review` | Reconstruct both 1×1 inspection ZIPs. Each original has four block markers. Each diagnostic copy has zero. Each decision remains HOLD. | Pre-silicon evidence |

The exercise uses a known answer on purpose. A fresh copy of that example cannot be a prospective research trial. Use [the competition](../benchmark/) for new entries and [the full audit](replicate.md#one-command-evidence-replay) for the retained studies.

## Decide what would justify a chip

The proposed first paired test asks whether a winner changes when the same four implementations exchange positions. In [two routed one-tile assignments](../asic/fourway/), the winner changes from Signed to Binary. Three of six pair directions reverse. Static timing includes the entire registered path. A short experiment can observe only the bits it actually excites, through an imperfect clock and readout. The [shared-input screen](../asic/fourway/observability.md) uses 818 shared word and bit combinations. Of those, 192 support a modeled interval for Signed before Direct, and 256 for Binary before Skew. **Zero** clear the stricter control test for measuring both boundaries. The [coupled simulations](../characterization/transport/) also show why a requested pulse cannot substitute for an observed one.

| Decision | Required evidence before proceeding |
|---|---|
| Functional FPGA replication | Named board revision, verified I/O rails and constraints, authorized operator, independently qualified low-rate signals, immutable image, test plan and calibration. |
| Timing feasibility | Measure actual delivered pairs against a surrogate load first. Demonstrate a bounded interval at the relevant observation point, including the carrier path and uncertainty in transfer to the internal clock. Check that this can separate the **specific** registered alternatives. |
| Fabrication | Select final placements, obtain integrated signoff and a fresh quote, and secure explicit approval for the exact revision, quantities, terms and all-in cost. A new geometry requires new checks. |
| Physical scoring | Identify each device and the approved protocol, freeze predictions publicly before testing, retain all raw attempts and obtain an independent evidence review. |
| Learning claim | Reserve new tasks and hardware for blinded evaluation. Freeze the fitted model and future predictions before opening their outcomes. Report the baseline and inconclusive cases. |

A different [preload schedule](../asic/controlpreload/) writes the control byte separately. Five probes meet a 50 ps separation requirement in a conditional digital model with just 0.157 ps to spare. Replay the logic and decoded FPGA images before considering a physical run. [Transistor simulation](../characterization/monitor/) also showed that a correct selected bit can hide an incorrect byte. Keep the complete data word and a terminal-edge witness. No result from the [isolated carry comparison](../benchmark/trace/) substitutes for a test of these macros.

The [common data launch](../asic/offset/) is a separate option for a slower clock. It holds a command over successive external rising edges and moves the intentional delay into a shared data path. It tests a different stimulus. The complete matched pair occupies two 1×2 blocks. For that pair, archive all 16 tap bits as well as every lane, both operands, control, token, extra-edge count and status. Calibrate the raw and bypass conditions within the same lane before comparing copies. The order of the tap thresholds cannot be presumed. The model's 20–100 ns research window is not an operating specification.

[The full transition test](../asic/offset/switching.md) found no shared stimulus for all eight specified arithmetic bit-7 paths. A static setup threshold must not be treated as a witnessed boundary. Use the [one-clock FPGA controller](../fpga/offset/) to rehearse the protocol and keep its functional evidence separate. Select and preregister realizable paths before any application for physical access.

### 1. Check instrument feasibility first

The [Virginia Tech inventory and price ledger](../characterization/access-and-cost.md) records candidate facilities and source links. No board, sponsor, reservation, compatible pulse generator or energy rail is confirmed. Use [the GitHub call](https://github.com/nazeeh111/Silicon-Verdict/issues/1) for public offers. Do not post personal details or restricted lab files.

Run `python3 -B -m characterization.sampling.audit`. Under the [specified threshold rule](../characterization/sampling/) the listed 16 GSa/s rate gives a 95.75 ps all-phase tolerance floor, even before bandwidth and jitter. The study asks for 25 ps. Even arbitrary sampling times cannot certify the smaller inverse-versus-fixed comparison on the retained simulated traces at the specified 1% voltage band and 2 ps allowance. A faster digitizer alone does not resolve this. A different observation rule, voltage budget or instrument requires independent calibration, new controls and a separate forecast. If the clock transfer cannot be bounded, restrict that run to functional evidence.

A separate [edge calibration](../characterization/edgecal/) met the 25 ps goal on all 24 short simulated pad traces at 16 GSa/s. It requires a repeatable calibrated edge shape and independent evidence of no hidden pulse. The tighter bounds still did not certify the inverse-versus-fixed advantage. Qualify a new reader on independent traces before any proposed physical use. Do not substitute it for the current admission rule.

For an eligible iCEBreaker, verify the [pin and clock assumptions](../fpga/stopped/) and the [operator procedure](../fpga/stopped/operator.md). First reproduce the published image and check the deployed hash. Test quiescence, reset, known words, both complete stopped scans, independent edge witnesses, fault isolation and readback before any speed experiment. Use only reviewed laboratory limits. A serial reply does not certify pulse width or jitter. Keep any resulting FPGA record out of ASIC training.

### 2. Resolve the manufacturing holds

The four-program exchange and the two-lane adders are distinct experiments. For the latter, [two placements starting at 82%](../asic/carrytile/density82/) yielded detached copies with a 420 nm Metal2 inset. The unmodified layouts still had four standalone markers apiece. The six-block spacing check covers inserted islands alone. Retain the original ZIPs and require final carrier signoff before attributing any timing to an altered drawing.

For the two matched E designs, [reconstruct the named routed views](../asic/carrytile/bypass/paired_views/) and compare the two-root library before requesting integration. The old top name is also an internal tie instance. Change only top declarations. All 6,144 directed timing slots reproduced on the isolated copies. The 14 unannotated clock loads per condition, density shortfalls and power warning stay visible.

The working choice is the two 1×1 assignments on a common die if both can be independently selected and timed. This permits within-die contrasts while retaining two copies per method. A separate allocation cannot answer the same paired question. The [December calculator scenarios](../characterization/access-and-cost.md#one-tile-follow-up) give €1,105 for three shared academic kits if joint billing is allowed, or €2,050 for separate orders. These are planning figures. Verify the customer tier, clock interface, die pairing, run availability, tax and delivered price before any commitment.

Two further checks narrow the decision. First, [an upper bound](../manufacturing/panels/carrier/) excludes reaching 35% standalone Metal2 by rearranging just the two carrier square sizes at 420 nm clearance on the fixed wires. Second, [a public 27a assembly](../manufacturing/panels/wrapper/) has a different, whole-die geometry. A two-footprint perturbation bound keeps all complete 800 µm windows of that example inside 25.349–69.700%. No project positions were reserved or offered. Request the actual assembled mask, the integrator's density convention and the run-specific deck before interpreting the standalone shortfall. Recalculate the bound if the host, fill recipe or changed area differs.

1. Obtain the integrator's decision on filler dimensions, spacing to neighbors, permitted layers and combined density windows. The [standalone checks](../manufacturing/panels/corners/#standalone-checks-on-the-three-copies) found zero markers on separate 325 nm primary and 420 nm exchanged copies. The primary has just 0.167760 µm² of Metal2 surplus at 325 nm. It would need another 95 nm at a facing straight obstruction. The 420 nm primary still fails density. Neither the new geometry nor the [285 nm diagnostic](../manufacturing/panels/perimeter/) has an approved boundary. The [passive load study](../manufacturing/panels/perimeter/loads.md) cannot certify timing. Keep every diagnostic GDS separate from the official macro.
2. Rebuild the selected geometry and carrier using the applicable template and pinned process kit. Recheck RTL and mapped equivalence, retained replicas, negative controls, low-rate readout, extracted RC, setup and hold, clock constraints, pulse widths, exceptions and unconstrained endpoints. Inspect integrated DRC, density, antenna, LVS and the shuttle precheck on those same files. Retain tool versions, logs and geometry hashes. Repeat the observation screen on the final paths.
3. Present the decision, residual risks, accepted layout hashes, rights, quantities, full quotation and timeline for explicit approval. No booking, checkout or fabrication upload is part of the software.

### 3. Freeze and replay a real observation

Freeze the target bit, full byte, both placement choices and tie handling. The [simulated stored bytes](../characterization/monitor/) give 50 counterexamples to treating one good bit as a good byte. Rehearse both [five-probe pin sequences](../asic/controlpreload/) and the [independent stopped-clock witness](../bench/witness/) before selecting inputs for a physical run. Keep every candidate in the decision set even when testing a pair. In the [path study](../characterization/variation/results.md) both members of the featured pair were slower than another candidate on every exchanged draw of the primary probe.

Use a fresh directory per attempt. The following commands consume **reviewed external inputs** prepared according to the [one-tile schema](../bench/fourway/). The rehearsal directory contains artificial settings and cannot serve as this input. Generate the basis first, then complete `integration/predictions.json` with both bit and byte choices and all endpoints for each corner.

```sh
python3 -m bench.fourway basis "$RUN/settings.json" "$RUN/procedure.txt" "$RUN/integration"
python3 -m bench.fourway bind "$RUN/settings.json" "$RUN/procedure.txt" "$RUN/plan.json" --integrated
```

Before exposure, publish the plan digest, permitted inputs, assignments, release and procedure hashes, workload weights, enrollment, stopping and missing-data rules. Recover `PIN` from that witnessed commitment. The following command emits passive recipes.

```sh
python3 -m bench.fourway compile "$RUN/plan.json" "$RUN/procedure.txt" "$PIN"
```

An authorized operator must supply a calibrated rig adapter to [collect](../bench/fourway/capture.py) the unchanged recipes. Record independent preflight and reference signals, waveform samples, environmental readings, device pseudonyms and full readbacks. Retain failed, partial and censored attempts. Post the terminal digest independently. Recover `END` from this second commitment.

```sh
python3 -m bench.fourway replay "$RUN/plan.json" "$RUN/procedure.txt" "$PIN" "$RUN/raw" "$END"
```

For the two broadcast layouts on the same die, follow the [paired enrollment and scoring protocol](../bench/fourpair/operator.md). It binds both sets of plans and the analysis before either run, preserves lost attempts and reports all possible counts of joint reversals. For a private write to the monitor, use the [five-probe cohort reader](../bench/witness/). It requires its own precommitment, control and timing estimates. The command-line rehearsal is synthetic and cannot authorize operation.

For a distribution claim on that vehicle, [fix the pilot criteria](../bench/fourpair/pilot/operator.md) after freezing the roster and **before** collecting anything. Define the sampling frame, independent units and shared instrumentation errors. Keep full-byte and selected-bit results separate. Three all-success observations would give a lower 95% confidence bound of only 36.84% on the pass rate for one prespecified policy under independent sampling. No physical cohort has been established.

Use a slow functional check first. Sweep approved conditions with paired assignments on the same identified device. Block by lot, temperature and supply, balance order, reuse held inputs, include clocked idle and repeat near each transition. Do not replace a measured interval with a setpoint. Separate reference and disagreement-selected inputs. Keep a bit pass distinct from a byte pass. Report uncertain order, failure brackets and paired excess period separately. Only integrate synchronized rail traces with a measured uncertainty budget. Omit an energy claim when the contribution cannot be isolated.

### 4. Fit once and test on new designs

The [two-vehicle protocol](../bench/lineage/) requires new unexposed tasks, approved integrations, calibrated archives and separate enrollment for calibration and evaluation. Its schema differs from the four-way experiment. Keep their records separate. Use the exact `freeze` and `score` commands in that protocol after independent data admission. Publish the correction, predictions, alternatives, denominators and digest before viewing the new traces. Compare against direct and strong conventional synthesis and uncorrected extracted timing. Count missing and overlapping intervals and retain a negative result. No model has learned from a manufactured Silicon Verdict device.
