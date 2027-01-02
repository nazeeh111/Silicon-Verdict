# Transfer protocol for a partial-product carry

## What changes

For a compression column let A and B be two incoming data bits. A partial product contributes U AND V at that column. Evaluate the carry out of A + B + U×V. The sum bit is out of scope. [Yosys](multiplier.ys) checks all 16 settled inputs against addition of an unsigned product. The cells are deliberately preserved, with no remapping between estimates and evaluation.

| Candidate | Gates in signal order |
|---|---|
| Sum | P = A OR B, G = A AND B, J = P AND U AND V, carry = G OR J |
| Product | P and G as above, J = (U AND V) OR G using one A21O, carry = P AND J |
| Majority | W = U AND V, carry = MAJ3(A,B,W) |

The first pair changes the internal cells of both first-study choices. The third candidate is a smaller standard-cell baseline. Keep the controls U and V separate, including the two ways for exactly one to be high. A reduction to the Boolean value of the partial product could otherwise hide input-dependent internal energy.

## Information

Each trial has four bits UVXY. U and V remain fixed. X and Y select the late slot independently for A rising and B falling. The two balanced workloads consist of all eight even or all eight odd trials, with equal weight. The joint histogram of every three primary input waveforms is identical. The observation model gives all such counts. It discards temporal order between independent trials. This is a deliberate challenge, not a sample from deployed accelerators.

Use three gaps of 720, 180 and 90 ps. These were chosen after the first carry experiment for a fully developed pulse, a near cancellation and a partially suppressed response. No tuning on the reference results is allowed. Include the [seven-column workload projection](../projection.py) as a descriptive stress test. For the partial product use columns 2–7, with U and V from the two lower bit positions whose indices sum to the column. Require both controls to be unchanged. Use the same activity-based timing labels as in the first projection. Report exclusions and empty projections. The source is a pattern generator, not a measurement of when bits switch.

## Forecasts

1. Predict a tie using settled changes on the two carry implementations. For a stronger baseline, settle *every* intermediate input state completely. Weight each rising transition by the actual Liberty pin load plus 3 fF of internal wire, or 8 fF on the terminal, times 1.8 V squared. Ignore cell-internal energy. Report every candidate. This can favor a smaller cell merely because its internal nets are invisible.
2. Transfer the first carry's signed energy table with K = U AND V, preserving the slot pair. This prediction is for Sum versus Product only. It knows the old pulse attenuation, but neither new gate.
3. Use a schematic preview of all three new netlists to repair the pulse assumption. Integrate the rail even if a pin never crosses half supply. Retain separate values for all four controls. Use ideal 80 ps ramps, a simultaneous return, 3 fF per intermediate node, an 8 fF terminal load, nominal device models, no added junction geometry and no resistance or coupling. Use Gear at 0.75 ps maximum step. An initial 1.5 ps preview did not pass the secondary integration check on the first slot (0.991548 vs 0.993609 fJ for Majority with both controls low). No failed trial contributes an energy. There is no fit to the more detailed circuit.

Freeze a machine-readable prediction for all three methods before running the reference. The primary question concerns the schematic preview. Score each gap for both the pair and the menu of three. Given only the three-input histograms, can one fixed implementation guarantee regret at most **0.05 fJ per trial**? Regret is energy above the best candidate on the same complete table in the same scenario. Where necessary allow a counter with a worst-case error of one increment in either direction. A count belongs to a specified subset of UVXY trials. Count increments once per matching trial. This is an information requirement, not an estimate of a hardware monitor's cost.

Score the guaranteed loss of the frozen policy under **every** compatible report on both workloads. Break equal worst-case losses in lexical order among candidate names. Score choosing the best fixed candidate without the counter separately. Include incorrect positive decisions, unnecessary requests and cases where better costs would be needed. These six questions overlap. They are not independent statistical observations.

## Reference kept separate

Use a separate deck generator. It receives no forecast values. Each candidate gets its own two BUF_2 drivers, identical symmetric source edges, its own input nets and two inverter receivers with isolated supplies. Use junction areas and perimeters reconstructed from the public GDS and cross-checked against the cell pin graphs. Model the load beyond each switched input driver by a 70 ohm line with 2 fF at each end. Put 90 ohms and 1.5 fF at each end of each internal line. Add a 0.20 fF G–P coupling between the two distant endpoints on the four-cell candidates. Put 80 ohms and 2.5 fF at each end on the output. The two real inverter inputs add capacitance. The back-end estimates are controlled loads, not a routed macro.

Launch the primary source ramps at 2 ns and 2 ns plus the applicable gap with full span of 100 ps. Both return at 5 ns. Integrate from 1 to 7.8 ns with an 8 ns stop. Use the isolated core rail for the primary decision to match the preview boundary. Report the extension including driver and output inverter rails separately. Discharge and charge of the two receiver outputs each see a 3 fF load. Never count supply energy twice. Compare trapezoidal and second-order Gear runs. At nominal settings repeat every slot. Treat each setting and each integration method as a complete scenario shared across all candidates. Compare the maximum regret over those scenarios to the same 0.05 fJ budget. Report voltage and process perturbations as secondary sensitivity analyses, outside the primary score.

## Run identities and decision statistic

The reference uses nominal 1.80 V at 25 °C, slow-model 1.65 V at 85 °C and fast-model 1.90 V at −20 °C. These are three stress points, not estimates of a fabrication distribution. At each point the first numerical configuration uses trapezoidal integration at a maximum step of 1 ps with relative tolerance 0.00002. The other uses second-order Gear, at most 0.5 ps and relative tolerance 0.000008. Save an ngspice integral and an independent integration of the raw transient for each of three supplies per design. Require agreement to the larger of 2 aJ or 0.2% on each supply and check the settled output and the two buffer outputs before and after return. Each method, integrator and operating point labels a matched scenario. An omitted, failed or unqualified run must not silently tighten a guarantee.

The primary score is the maximum regret of the schematic policy on **core-only, nominal** results over models of numerical integration, compatible reports and both completions. List all six decisions individually. The primary 0.05 fJ budget is unchanged from the first circuit. A policy succeeds on a question if that maximum loss is at most the budget. Also score an always-fixed choice, settling every input event, considering only stable endpoints and transferring the old difference on the pair. The cost of the information discarded by the endpoint model is distinct from the error of the new predictor.

The matched menu of alternatives is common to the estimator and the adjudication within each comparison. A fixed circuit is the one with smallest worst-case loss. When a count is prescribed, apply the simulated reading and again choose the smallest worst-case loss under the original estimate. For the primary balanced challenge each allowed full histogram is one of the two stated workloads. For a diagnostic projection use the recorded joint table for the realized workload and compute information requirements from its margins. Separate these projections from the primary score.

The independent generator's 240 distinct decks are pinned by the SHA-256 of the sorted deck identity map, `dfa2761371559e16d75aeb8d5857f3a67d0678eb6c553ca3c382430cb82b26e1`. This covers three operating points, two integration settings, four masks and ten launch pairs. The 00 launch pair is common to every gap. No reference waveforms are needed for this audit. Any revision of a deck or endpoint after the prediction must be disclosed.

The new reference is still an open-model transient simulation. None of the results imply a process distribution, signoff, physical measurements, an improvement from learning or adoption by another laboratory.
