# Can a clock correction transfer to two different layouts?

**The inverse estimate reproduced the modeled interval. It did not make more bytes correct overall.** A command derived from a prior **two-tile** clock model delivered 1,532.070–1,532.098 ps at a 1,532 ps target across two **one-tile** layouts, both inputs and both numerical settings. On the primary input it reproduced all 16 earlier bit forecasts, including eight predicted errors. Only 5 of 16 stored bytes were correct.

[Explore the clocks and stored bytes](https://nazeeh111.github.io/Silicon-Verdict/clock/) · [Sampling limits](../sampling/) · [Registration](plan.md) · [Input freeze](https://github.com/nazeeh111/Silicon-Verdict/commit/5d45ae194c3ee86b840b82599fa824bb80ad7242) · [Additional validity check](attribution.md) · [Scored comparisons](records/summary.json) · [Run index](records/index.json) · [Download 256 lane observations](records/voltages.csv)

These are prospective **software simulations** on two related loads of a historical TT0004 carrier model. The eight lanes, two numerical settings and two layouts do not constitute independent samples from manufactured chips. No physical pulse, package, board, die or 27a signal path was measured.

## The prediction

Hold the driver, temperature, process corner, 1.20 V core and 3.3 V I/O model fixed. Change the project, stimulus and requested burst. On both layouts take the absolute difference of the local project spacing from 1,532 ps. Predict that the inverse estimate beats the uncorrected and constant-adjustment commands separately even when the two numerical settings disagree. The two solver settings probe sensitivity of a single model.

The earlier two-tile calculation delivered 1,413.926 and 1,533.183 ps for 1,462.5 and 1,575 ps commands. Inverting that segment at the target and rounding the request gives 1,574 ps. Correcting by the bias at 1,700 ps instead gives 1,567 ps. These choices alter the programmed high times too. An equal shift of both rising edges could not change their spacing.

## Primary result

The table uses the second numerical solution for the point estimate, both settings for each absolute-error interval and the best of the **three tested policies in the same layout** for excess error. Numerical settings change the maximum step, relative tolerance and wire segmentation together. The last decimal comes from the simulator records. It carries no claim of physical accuracy.

| Layout | Command (ps) | Delivered (ps) | Absolute error (ps) | Excess error (ps) | Bit 3 correct | Byte correct |
|---|---:|---:|---:|---:|---:|---:|
| Original | 1,532 | 1,487.656 | 44.344–44.387 | 44.267 | 4/8 | 2/8 |
| Original | 1,567 | 1,524.675 | 7.303–7.325 | 7.248 | 4/8 | 3/8 |
| Original | 1,574 | 1,532.077 | 0.077–0.096 | 0 | 4/8 | 3/8 |
| Exchanged | 1,532 | 1,487.657 | 44.343–44.394 | 44.273 | 4/8 | 3/8 |
| Exchanged | 1,567 | 1,524.675 | 7.302–7.325 | 7.255 | 4/8 | 2/8 |
| Exchanged | 1,574 | 1,532.070 | 0.070–0.098 | 0 | 4/8 | 2/8 |

The smallest gap between the inverse estimate and the constant-adjustment error intervals was **7.204 ps**. Independent errors acting in opposite directions could erase that advantage at 3.602 ps per policy. Against the uncorrected command the corresponding gap was 44.245 ps and the tie radius was 22.1225 ps. Those are deterministic sensitivities conditional on these models.

### Why it matters which observation you score

For input 205 and preload 2 the two expected updates are 3 and 28. At 1,574 ps both assignments gave exactly the same eight bytes as [direct drive](../aliases/). The Signed and Binary copies all passed bit 3. The Direct and Skew copies all failed it. **Only Binary passed both complete bytes in both layouts.** The eight-byte readouts at the corrected command were

| Layout | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original | 68 | 28 | 24 | 64 | 28 | 84 | 52 | 28 |
| Exchanged | 60 | 6 | 68 | 124 | 4 | 28 | 28 | 116 |

The uncorrected command already matched the 16 predicted bit outcomes. It reproduced 12 earlier bytes, versus all 16 for **either** correction. In the original assignment the Signed copy at address 7 changed from 92 to 28. In the exchanged assignment the Signed copy at address 9 changed from 28 to 124. Those two changes in byte correctness cancel in the total. Reproducing the direct-drive state and recovering a correct result are different objectives. No continuous range of operation follows from those isolated commands.

### Reference and guard

The first unfiltered reference input used 88 and preload 131. Both assignments gave all eight expected bytes at every tested command. Its two updates return to the preload, so a final value of 131 alone could conceal a missed clock. All 124 registers were checked at preparation and launch. Both 5,000 ps controls also passed in each assignment. The reference replicated the clock ordering with no bit forecast. One reference word cannot estimate a population pass rate.

All 16 conditions and 32 solver records survived both the original reader and the [supplemental pulse check](attribution.md). The scan assigns 19,840 individual local pulses to terminal windows. The minimum clearance was 359.428 ps. The largest difference in interval, high or intervening low across settings was 0.051 ps. This difference cannot bound process spread or common model error.

## Reproduce

From the repository root the first two commands use only tracked evidence. The second reconstructs all 124 bits from rail-normalized voltage triples at five times per solution and checks the integer arithmetic without importing the simulation reader. The data have no rounding ties. To deliberately avoid attributing precision to a rounded boundary, the independent reader rejects such values.

~~~sh
python3 -B -m characterization.transport.verify
python3 -B characterization/transport/independent.py
python3 -B -m unittest characterization.transport.test_transport characterization.transport.test_attribution
~~~

Using a full clone, the following command fetches the locked model inputs and archived raw waveforms. It checks each deck against the registered source tree and recomputes the complete readout, including local timing attribution. See [the run index](records/index.json) for each public run ID and evidence commit. Each `transient-transport.json` contains the exact archive paths and digests. Use `--raw` instead of `--fetch` with the required model inputs and evidence objects already present.

~~~sh
python3 -B -m characterization.transport.verify --fetch
~~~

If you want to repeat a solver run, use the exact [manual build workflow](../../.github/workflows/reproduce.yml) with stage `transient-transport` and set `panel` to `four` or `exchange4`, `pattern` to `original` or `draw0`, `level` to `a` through `d` and `corner` to `tt`. See [the generator](run.py) for its input checks. Preserve all original outcomes and report the new solver version. The workflow has no permission to order a part or operate equipment.
