# From the control screen to the simulated stored bit

This is a prospective numerical stress test on **known** IHP layouts. We already inspected the earlier [simulations of three inputs](../aliases/), [clock transfer study](../transport/), all 818 conditional path tables and the [monitor selection](../../asic/controlpreload/plan.md). The new observations are ngspice voltages for the pulse histories specified here. No physical device, carrier, instrument or approval enters this study. New input words in this exercise use previously placed gates. They cannot establish generalization to unseen designs.

## Primary prediction

With address 3 initialized to 1, the [minimum robust full-order witness](../../asic/controlpreload/records/proof.json) contains five probes. Use this exact witness including its tie resolution. In each assignment, rank methods by the maximum conditional time over both copies and all five selected bits. Only the stated bit matters for that probe.

| Identifier | A | Initial Q | Selected bit |
|---|---:|---:|---:|
| w00061-3 | 61 | 0 | 3 |
| w00122-4 | 122 | 0 | 4 |
| w00534-3 | 22 | 2 | 3 |
| w03035-3 | 219 | 11 | 3 |
| w50816-7 | 128 | 198 | 7 |

The archived times include 250 ps of clock uncertainty. Subtract this allowance for a deterministic direct-clock forecast. This is a modeling convention. Use the midpoint between each adjacent pair, rounded to the nearest ps with half steps upward. Rank the four methods from least to greatest required period.

| Assignment | Predicted order | Low | Middle | High |
|---|---|---:|---:|---:|
| Original | Signed, Direct, Skew, Binary | 1,695 ps | 1,801 ps | 1,887 ps |
| Exchanged | Binary, Signed, Direct, Skew | 1,564 ps | 1,731 ps | 1,900 ps |

At each of those three points predict that **exactly** the first one, two or three methods in that row pass the entire five-probe suite, respectively. Passing means two correct copies on every target bit. A trusted wrong bit fails the method. A valid suite requires the slow guard below on every probe in the assignment and valid controls on all five tests at that spacing. For a valid suite with no known failure for a method but some unknown target bits for it, that method is unresolved.

Count exact pass-set matches out of all six planned comparisons. Report counterexamples as well as matches, failed controls and unresolved sets. The primary joint prediction requires all six matches. A known contradiction refutes the corresponding pass set. A missing reading cannot count as a pass or a refutation. A faster appearing success followed by a slower failure violates monotonicity, so do not turn that series into a unique boundary. These tests probe a few spacings. They cannot identify a continuous maximum frequency.

## Exposure and controls

Use both original full banks with their nominal parasitic networks. Keep the prior model interpretation, typical library, ideal 1.20 V supply, 25 °C, 250 ps input clock ramps and 50 ps data ramps. Hold enable high. All widths and times here are **simulator inputs only**.

- Reset at 1,500 ps. Release reset and apply broadcast at 3,000 ps. Load Q at 5,500 ps. At 7,000 ps present a private write to address 3 and execute it at 9,250 ps. Set the control byte to 1. Present A and arm at 11,000 ps, clock arm at 13,500 ps and hold command 0x2F from 15,000 ps.
- Launch at 18,500 ps. Capture after the named separation. The first four pulse widths are 1,000 ps each. The two test pulses have width min(1,000 ps, half their separation). End the simulation 3,500 ps after capture.
- In each assignment and word, add a 5,000 ps guard with the same private value. It must pass all state and clock tests and every arithmetic byte. Also run the low spacing with a matched extra write of Q to address 3. This sham retains the broadcast value with exactly the same clock schedule. Compare the monitor vetoes and arithmetic states directly. A matched write may change other electrical effects such as data pin switching. Do not attribute an observed difference solely to the monitor gate delay.
- Use the two [established numerical settings](../transient/cone.py) on every circuit. The coarser one has relative tolerance 0.0001 and an 8 ps maximum step. The finer one uses 0.00002 and 4 ps. This gives two assignments, five probes, five conditions and two settings, or 100 simulations. The jobs cover guard, low and sham in batch `check` and middle and high in batch `rank`. Each job uses one layout and one probe. Preserve failed jobs and original input identities. Retry an interrupted machine on the same inputs. Treat a solver or design failure as an outcome. Any revised experiment requires a new registration.

## Admission

Save the 124 Q voltages, 124 local clock voltages, source clock and supply current. Require six ordered high and low transitions at each clock, one pair per input pulse, and the exact ordered source schedule. Compare the five pre-capture states at 2,850 ps, 8,300 ps, 12,500 ps, 18,000 ps and 100 ps before capture with independent arithmetic and control states. Compare the final state at 2,500, 2,750 and 3,000 ps after capture. At each point require the enclosing samples and linear interpolation to agree. Relative voltage in [−0.1, 0.2] means zero and [0.8, 1.1] means one. Withhold anything else. A disagreement across the three snapshots or the two settings makes the affected bit unknown. Reject a condition for any unresolved or incorrect pre-capture bit, bad clock or final control fault. Keep unknown arithmetic bits local. Do not infer full-byte success from a correct target.

## Secondary forecasts and decisions

Use the prior 192 lane records on bit 3. Exclude the sixteen vetoed records and fit each method to its 44 remaining binary results. A predicted pass occurs if the required period in femtoseconds minus its offset is at most the separation. Choose an integer offset minimizing the number of errors. At ties prefer the offset closest to 250,000 fs and then the smaller number. Compare fitted, nominal (250,000 fs) and unadjusted (zero) predictions. Calibration uses overlapping layouts, positions and inputs. The resulting coefficients are descriptive.

Evaluate the prediction rules separately on the four words absent from calibration at the three private test spacings, with 192 planned lane decisions. Keep the calibration word out of this secondary score. For each rule and assignment choose the single method that minimizes the number of predicted failures across the twelve held-out word-spacing cells, counting a failure if either copy fails. Break ties by the smallest worst adjusted time and then alphabetically. Compare both choices to the direct baseline and the other conventional candidates. Report missing and incorrect cells and bound excess failures against the best available choice, leaving each missing binary outcome free. Retain separate bit and whole-byte results.

The energy diagnostic integrates the signed supply current by trapezoids from 250 ps before launch to 3,000 ps after capture. Report whole-bank model integrals for each numerical setting, including the paired low and sham differences when both qualify. No physical energy or isolated lane energy follows from this model.

## Freeze and reproduction

The committed `schedule.json` binds this file, the training labels, predicted choices, all signal lists and 100 exact input deck hashes. These must precede new transient jobs. Recreate the schedule with `python3 -B -m characterization.monitor.decks --fetch` or omit `--fetch` in a full offline evidence checkout with the pinned cells. The command `python3 -B -m characterization.monitor.decks --forecast-only` checks the source forecasts without fetching models or running a simulation. Historical numerical labels must stay separate from future hardware inputs and unblinded analyses.
