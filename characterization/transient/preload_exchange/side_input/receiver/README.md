# What the NOR receives

Two input edges can take the same time to traverse the middle 60% of a voltage swing and still produce different delays. In the [masked-input experiment](../) we attributed most of a shift to the wrong gate. We checked the next gate by disconnecting it from its driver and replaying its simulated input. **Replaying the recorded shape reproduced the change in propagation time much more closely than a straight ramp with the same transition time.** The source and the target came from the same ten pairs on one simulated receiver.

[Prior plan](https://github.com/nazeeh111/Silicon-Verdict/blob/0efec30b2a6754616594bee776c5c0c01648b8ad/characterization/transient/preload_exchange/side_input/receiver/plan.md) · [120 frozen inputs](https://github.com/nazeeh111/Silicon-Verdict/blob/da4455f6f5dcc9f39aebaca6161f376866c4236c/characterization/transient/preload_exchange/side_input/receiver/inputs.json) · [Raw voltages and solver logs](https://github.com/nazeeh111/Silicon-Verdict/tree/94f5e61ec4b286fc1158a6039edc4627867bd999/audit/transient/reports) · [All estimates and errors](comparison.csv)

[Try the gate replay](https://nazeeh111.github.io/Silicon-Verdict/bit-lab/#page=gate). Hold the two waveform shapes at a common transition time or restore the original contrast. The explorer shows 5,400 points chosen from the 60 fine-grid recordings. It exports the two selected input and output windows in fs and fractions of supply. Rebuild the 5,400 values from the public raw archive with `python3 -Bm characterization.transient.preload_exchange.side_input.receiver.window --raw --fetch`.

## A matched test

We took the final NOR's falling input from the low and high A1 states in each branch-circuit pair. We centered both on the same half-supply crossing and retained the samples within 500 ps of that point. The isolated gate kept its device model, supply and temperature. The other NOR input stayed low and the output drove a fixed lumped load. Wire resistance and dynamic coupling from the full branch were absent.

We crossed the two voltage shapes with the two observed 80% to 20% transition times. We also applied a straight ramp of each transition time. Six interventions, two numerical grids and ten pairs gave 120 runs and 696,368 output rows. All required transitions were unique. Every stimulus reproduced its target midpoint and transition time to the nearest fs. Both grids used identical donors from the 2 ps branch simulations.

For each arm we subtracted the input crossing from the output crossing, then compared low A1 minus high A1. The target was the same contrast across the actual NOR in the simulated branch. The table shows mean absolute error, in ps. All estimates covered all ten pairs.

| Estimate | 1 ps maximum step | 0.5 ps maximum step |
|---|---:|---:|
| Zero change | 8.2786 | 8.2786 |
| Liberty at observed input transition times | 4.0531 | 4.0531 |
| Simulated straight ramps | 3.0461 | 3.0458 |
| Simulated recorded shapes | 0.0019 | 0.0019 |

The fine-grid error advantage over ramps was 3.0439 ps. It changed by 0.00035 ps on refinement and exceeded the registered allowance of 0.0107 ps. The largest absolute change of any one propagation interval between grids was 0.00165 ps after rounding up. The advantage concerns **paired differences**. Neither the small residual nor the step check certifies absolute delay to a few femtoseconds. The frozen input simulations have their own approximation error.

## Holding transition time constant

The byte-background clamp changed the NOR interval by −7.996 ps in the branch. Its two measured input transitions took 72.149 and 85.586 ps. Here are all six isolated fine-grid propagation intervals, in ps.

| Source of shape | 72.149 ps transition | 85.586 ps transition |
|---|---:|---:|
| A1 low | 75.581 | 79.593 |
| A1 high | 79.080 | 83.574 |
| Linear ramp | 74.795 | 79.743 |

Read down either column. Changing the shape between the two recorded inputs moved the delay by about 3.5 or 4.0 ps even at fixed transition time. Across columns, the transition time also mattered. Averaging each effect over the two settings of the other factor gave −3.740 ps for shape and −4.253 ps for transition time. The interaction was +0.482 ps. Their two averages sum to the diagonal difference of −7.994 ps before display rounding. The ramp difference was −4.948 ps.

[Earlier work by Jain, Blaauw and Zolotov](https://blaauw.engin.umich.edu/wp-content/uploads/sites/342/2017/11/258.pdf) studied gate delay under different input shapes, including time-scaled waveforms. This experiment locates one error in an adder test and provides the input samples to reproduce it. The decomposition depends on the two donors and the chosen normalization. It cannot establish a unique internal physical mechanism. The actual NOR input is required, so this test gives no prospective performance claim for a new circuit or a manufactured chip.

## Replay

The [acquisition run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51613561995) used [d579386b](https://github.com/nazeeh111/Silicon-Verdict/commit/d579386bcdf4a89b8aa1cc84b34f0915c6b82f44). Its parent published the decks. The intervening FPGA changes left the experiment and workflow unchanged. [Timing records](timing.json) include the unrounded rational crossing interpolants, enclosing sample brackets and all source hashes. [Effects](effects.json) retain the individual signed errors, conditional contrasts, interaction and refinement changes. The primary analysis interpolates before taking differences. It can differ by a few femtoseconds from subtracting already rounded timestamps in the earlier experiment.

~~~sh
python3 -Bm characterization.transient.preload_exchange.side_input.receiver.verify
python3 -Bm characterization.transient.preload_exchange.side_input.receiver.export
python3 -Bm unittest -v characterization.transient.preload_exchange.side_input.receiver.test_record characterization.transient.preload_exchange.side_input.receiver.test_effects
python3 -Bm characterization.transient.preload_exchange.side_input.receiver.verify --raw --fetch
~~~

The last command obtains the archived Git objects and device files, reconstructs all decks and reads the samples again. Omit `--fetch` with a complete local cache. Numerical results here are simulated. No laboratory observation was used.
