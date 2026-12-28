# What can a shared pulse tell us about an adder ranking?

## Status and prior information

**HOLD.** This is a conditional design calculation and synthetic replay. No new silicon, FPGA measurement, calibration, instrument access or purchase is involved. The published E-series timing rows, visibility counts, selector programs and planted failure thresholds are already known. No layout or timing prediction is a holdout here. Keep the [original analysis](../measurement.md) and [its pretest](../selector.md) intact. Report the additional result separately. Do not feed it to a device optimizer.

The question is whether one lane passing while another fails in the *same two-edge transaction* can constrain their order more tightly than subtracting separately reported period brackets. A second question is how many distinct nominal periods a fixed comparison would need under either rule. The object being ranked is a preselected bit of the stopped readback including its clock and instrumentation. We seek no intrinsic gate delay.

## Trial model

Take the zero-selector addition only. Do not combine settings, operands, carriers, corners, layouts, targets, commands or chips. Retain every failed recording, invisible target, censored result and abstention. One die is the unit of replication across devices. Pulse repeats and reference words are repeated observations on that die. The two lane assignments are separate designs, even if both are on one die. Keep the E pretest's six arms, both controller identities, matched guards and reversed order within repetition pairs. No model here licenses a between-die inference.

On a qualified capture j let the true externally referenced period x be within its measured interval [L,U]. Use one positive threshold per lane for this fixed experiment. At a given lane, pass means threshold at most x plus a signed perturbation with magnitude at most r. Failure is the strict opposite inequality. Treat fixed lane skew as part of the threshold. Variable skew, drift or any unremoved lane dependence must fit the declared perturbation. Allow independent perturbations per lane and transaction. For the numerical calculation, intervals for separate captures may vary independently. These are outer bounds when additional calibration correlations are unknown.

Project this feasible set onto Direct minus Neural in exact arithmetic. Keep strict endpoints. Include an independent calculation with constraints on individual pulse variables. Compare three rules on the same data.

1. The existing conservative difference of two reported closed brackets.
2. Subtraction that respects strict failures but gives each lane its own pulse variable.
3. Both lanes share one true period for each capture.

Require a complete verified transaction chain and preserve the original gates against mixed repeats, nonmonotone levels, missing targets and overlap of distinct levels. Report directional evidence separately from a positive minimum penalty. Keep zero as an infimum when a positive sign alone is known. Check r of 0, 1, 25,000 and 100,000 femtoseconds. The one-femtosecond test is a logical counterexample to exact synchrony. No number is a specification for equipment. A change of conclusion at positive r must be apparent. Reject incompatible responses instead of forcing an order.

Test a complete artificial run on each E matched assignment with both targeted cases, the first reference, two repeats and the fixture periods. Repeat with three nominal levels at 40, 50 and 60 ns. The planted 44 and 56 ns thresholds in physical lane order are known. The shortened grid is a designed stress test of one separating level. Recheck direct versus exchanged order, common clock versus separate captures, readback failures and receipt integrity.

## Planned comparison using archived models

Use the two matched E assignments, three recorded library corners and the first 66 cases per assignment and corner from the frozen selector procedure at [b4bfcdfe](https://github.com/nazeeh111/Silicon-Verdict/tree/b4bfcdfe347c3c9ad6bfce474f74693d6999c7c4). Keep the two targeted cases separate from the first 64 unfiltered reference triples. Do not pair targeted words across assignments on index alone. Keep all 396 cases in counts. Admit a forecast order only on visible pairs with an absolute signed gap above 50 ps under the existing endpoint model. No direction inferred from an unranked or hidden target counts as confirmation of a predictor.

Consider a hypothetical fixed sweep with the same positive integer-picosecond levels across all six configurations. Assume the reported true interval lies within the requested period plus or minus g. Let each unknown fixed threshold range independently within a ps of its model value. For this part use r equal to zero and retain the original stopped-clock gates. Test g in 5, 10, 25, 50, 100, 250 and 650 ps and a in 0, 25 and 50 ps. The main illustration uses g of 25 ps and a of 25 ps. Neither scale is inferred from calibration. Do not pick a corner or a new setting after seeing the result.

For each ordered case find all requests forcing both a pass of the predicted faster lane and a failure of the other for every value in the model boxes. Require adjacent nominal levels strictly more than 2g apart. One such separating level suffices for the common-period sign. Two separated levels suffice for a strictly separated pair of closed brackets even at the extreme clock errors. The uncertainty set permits identical repeats. Any guarantee is conditional on an otherwise admitted, internally consistent sweep. No schedule guarantees the absence of mixed repeats, hazards or other invalidation.

For each demand count individual feasibility, then minimize the number of distinct levels meeting every individually feasible case of that demand. State if their union cannot be scheduled. Also compare both rules on the identical subset individually feasible for two levels. Report target and reference counts separately. Require at least two levels in a nonempty schedule, two repeats, and at most 100,000 sweep transactions per pretest. Count all six arms, all 66 inputs and both guards even when some cases remain unranked. Additional guard, hardware and calibration constraints are outside this mathematical problem. Do not output device commands.

Supply a lower bound matching each constructed grid or an infeasibility proof. Check the evidence independently and exhaust small grids against enumeration. Report the one-level requirement only under the common, deterministic threshold model. A finer nominal grid cannot establish that premise. Any physical experiment needs independently verified response, calibration, co-residence, provenance and a new frozen plan before acquisition.
