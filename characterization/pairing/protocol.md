# Can identical pairs hide opposite choices?

This is the forecast for the first circuit. It uses only logic and the typical SkyWater input capacitances. An isolated RC network and an inverter are tool controls. The energy results of the carry experiment have not been used to choose the inputs.

## Decision

Choose one of two exact carry functions for lower mean supply energy over a specified set of independent return cycles. The ordered energy difference is sum of products (SOP) minus product of sums (POS). A positive difference favors POS. Ignore magnitudes through 0.05 fJ per cycle in either direction when scoring a winner. This is a declared engineering indifference band. It has no probabilistic interpretation.

Both implementations first form G = A AND B and P = A OR B with minimum-drive cells. SOP uses J = P AND K and Y = G OR J. POS uses J = G OR K and Y = P AND J. The first named input is pin A. Each uses two AND and two OR gates. K is the carry in. The reference bit is the high bit of the unsigned sum of the three inputs. A formal miter checks all eight static input states. Waveform differences during a transition are permitted.

## Workloads

A trial has three binary labels K, X and Y in that order. Here the last label Y describes B's launch slot and the output is called the carry. Each trial starts at A = 0, B = 1 with K held fixed. A rises and B falls. X and Y determine whether each respective edge starts early (0) or late (1). Return A and B together to their initial values after settling. Start each trial at its own DC equilibrium. Include the return in the energy. Trials are independent initializations, never a concatenated trace. The two workloads have uniform mass on the four even or four odd parity trials. Parity means the sum of the three labels modulo two.

These workloads have the same counts of all settled transitions, the same joint launch slots for A and B, and the same complete pairwise input waveform histograms over trials, including K paired with either switched input. They differ in a three-way coupling. A timing simulator supplied with the actual ordered trial list can see the difference. No claim is made that a tool given such a list will miss it.

## Prediction

The settled toggle score ties. For a stronger prediction, allow every intermediate logic state to settle fully. Count rising events at G, P, J and the carry. Weight each by its receiver pin load plus the wire capacitance, times supply voltage squared. This deliberately omits internal energy, short pulses, simultaneous-input effects and driver energy. The first two nets drive identical loads across styles. The output truth table is identical at each step. A skew that briefly gives two zeroes exercises SOP's extra J transition when K is one. Two ones exercise POS's extra J transition when K is zero.

I predict **POS on even, SOP on odd** at 720 ps. I also apply the same rule without fitting to 360, 180, 90, 45 and 15 ps as separate challenges. The primary success needs both winners at 720 ps. Report every challenge, including abstentions and misses. The magnitudes in the forecast are scores under the simple model. They are not promised bounds on the transistor results.

## Independent check

Use ngspice and the public SkyWater SKY130 high-density schematics with the standard nominal 1.8 V, 25 °C typical BSIM4 devices. Use ideal common input ramps of 80 ps full span, the first at 1 ns, both return edges at 4 ns and a stop time of 6 ns. Give each of the three intermediate nets a 60 ohm series resistor and 3 fF wire capacitance split equally between its ends. Use a lumped 8 fF load on the carry. Measure supply energy from 0.5 through 5.9 ns by integrating the current drawn from the positive rail times 1.8 V. Include the four cells and loads. Exclude input sources. This configuration is fixed separately from the logic predictor. Never choose a schedule based on its electrical output.

Check both directions of the return, settled nodes and charge recovery. Repeat all cells at a finer time step and tighter tolerance. Count a primary or challenge winner only if both runs agree outside the band. With disagreement, report unresolved. Keep isolated contexts, operating conditions and numerical repeats separate. There is no manufacturing or sampling distribution. A wider or differently driven circuit, omitted geometry, a different operating point or a different return waveform can change the answer. Any subsequent repair needs its own forecast on a new circuit.
