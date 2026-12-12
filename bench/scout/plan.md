# Control-only calibration before a one-tile measurement

This is a construction to test on previously published timing models. No physical data have been observed. Alternative to the [reference-relative grid](../accumulator.md), using the **same four predictions, three stimuli, target bits, lane groups and two copies**. Here we do not take the control ceiling as an accurate estimate of the control threshold. For example, an upper bound of 1,222 ps does not imply that any control switches at 1,222 ps.

## Proposed screen

Can we design a procedure that is insensitive to a bounded, unknown timing offset, without fitting any timing parameter from an arithmetic observation? Before scoring, use the pulse monitor, echo and two XORs alone. Read no arithmetic result after a pilot edge. Reinitialize the entire bank before every capture. Keep every failed pilot. Freeze the pilot levels, the rule for selecting a scoring grid from pilot results and every possible grid before any physical observations. Repeat the slow old/new endpoint guards on the scored sweep. Abort on a control error during scoring.

The endpoint stays the signed lead of UI0 before capture in the one-tile AREA 0 implementation. Orders, paired excess leads and uncertainty use only the new scoring transactions. This design does not try to infer a maximum clock or isolate a single logic cone. It uses more transactions in exchange for weaker assumptions about the control.

## Hypotheses fixed for the calculation

All inequalities below use ps. Retain timing inputs as integer fs. Each stimulus may independently have *any* of the three disclosed library scenarios and one unknown constant shift z in [−500, +500] ps. At a given stimulus the same z applies to the arithmetic targets and the control bound. Calibration of the measurement plane must establish the range for any later physical exercise. It need not estimate the exact z. Also report stress ranges of 0, 250 and 1,000 ps.

* Assume a single monotone threshold per readout at the chosen plane. For the chosen scenario and stimulus let T be any predicted target lead and C the maximum modeled control requirement. Each actual target lies within T+z±r. The worst relevant control threshold during pilots is at most C+z+r, with **no lower bound**. During scoring it can be up to d later than it was at any successful pilot. Use r = 25, d = 10. Require a fixed target threshold throughout scoring. A time-varying threshold that stays inside the same band is insufficient. Require each control threshold to be fixed during the pilot. For every selected target and dynamic control, old and new must be distinguishable. A late clock changes the target to the new value. An early one retains the old. At the exact boundary allow either value.
* For a requested integer q the entire measured crossing interval, including delivery uncertainty, lies within [q−e,q+e]. Use e = 10 and a minimum integer spacing h = 2e+1 within a sweep. Require two repeats at each level. Use independently calibrated rising and falling transitions. Keep a constant approved electrical and environmental envelope for both phases. Invalid monitor, unstable duplicate, reference, delivery or guard results veto a run.
* All limits are hypothetical. A die need not resemble any of these scenarios. Neither a successful pilot nor agreement with a prediction validates the hypotheses. No license to use any voltage, timing or instrument follows from these numbers.

## Construction for one stimulus

Let F be the minimum lead of any target for this stimulus in one scenario. Set J = 2e+d+1. In a single precommitted pilot grid require at least one integer p in

```text
C+z+r+e < p < F+z−r−e−J .
```

Require this for **every** scenario and real shift in range. Measure all pilot levels in a predetermined randomized order. A level passes when all three control bytes agree with the post-edge oracle on every repeat. Require at least one passing level. Reject a return to failure at larger levels. In addition, check each control and scoring target separately within its own phase across all repeats. For a fixed threshold the largest lower bound at any failure cannot exceed the smallest upper bound at any pass. Equality allows a boundary tie. Every dynamic control byte must equal the old or new oracle. Use the smallest passing level p*, irrespective of the actual sensitivity of the controls. Its use for setting the lower endpoint is the only adaptation.

Start a fresh scoring block at b = p*+J. Because the actual control threshold at a passing pilot cannot exceed p*+e, b−e is later than that bound plus d. Because a guaranteed passing pilot in the specified interval exists, b+e is earlier than the minimum possible target. Thus the first scoring level clears the controls and fails every target under these hypotheses. Fresh duplicate reads and all three controls are still mandatory.

Independently construct one master list of scoring levels q per stimulus. For every scenario, shift, selected pair and copy, with nominal faster and slower leads L and H, require two levels

```text
L+z+r+e < q < H+z−r−e .
```

Require a final level strictly above every H+z+r+e. Append to b only the master levels at least b+h. The guaranteed separators survive this cut because any interior q is more than 2(r+e) later than b, and so separated by at least h. The two levels force disjoint brackets under the [existing interval rule](../reach.md). Reuse the same score transaction for multiple endpoints of the same stimulus. Both predictions on the FIR stimulus must survive. Store each vector separately when grids differ. A shorter valid transfer grid for some other implementation does not change the declared experiment.

Find a minimum-cardinality pilot list and a minimum-cardinality master list **separately under these sufficient requirements**. Claim no optimality over general adaptive policies. Check coverage at all discontinuities of the sliding open windows and on the intervals between them, including both endpoints. Report an independently checkable lower bound on the list lengths or state its limitations. Cross-check a brute-force solver on small examples and the unmodified signed-interval reducer on adversarial cases. Record operation counts, both feasible and infeasible outcomes, the comparison to prior grid assumptions and any corrections.

## Evidence and aborts

Write the software before any laboratory use. The hardware-facing pilot procedure must omit arithmetic-result reads, including in its logs. A control status cannot authenticate a waveform. The replay must require raw waveforms, preloads and repeated control words for both polarities, reject reordered or substituted events and prevent switching between fixture and device evidence. Link any scoring records to the published parent plan and exact pilot digest. Require measurements taken after the pilots. Unknowns, overlap, censoring, nonmonotonicity and contradictory copies stay explicit. A software replay does not establish that an actual instrument produced a file.

The separation argument is conditional on the independent vetoes passing. Require all fifteen bytes to be old on the early guards and new on late guards, with status 0xA1 after each capture. Qualify these guard conditions separately. In particular, the one-sided bound on controls cannot guarantee that a specific early guard will give the old value. Keep a strict time boundary between pilot and scoring records.

The registered clock settings and geometry have unresolved integration checks. A different GDS, carrier, fill, clock path or workload requires a fresh review of predictions and procedure. No funding, equipment, laboratory, timing accuracy, manufacturing readiness or owner approval is inferred.
