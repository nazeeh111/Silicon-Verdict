# Which numerical change moved a bit?

This is a post hoc diagnostic on the [headroom assignments](../plan.md). It has no scoring role in the earlier test. The [first replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49487731722) leaves Active at SS with 175 ps added time unqualified at 2813.4095 ps. The two models of numerical error were changed together. An 8 ps maximum step with reltol 1e-4 returned 0001. A 4 ps maximum step with reltol 2e-5 returned 0011. Lane 3's D crossed 175.0035 and 175.8584 ps before the local capture clock. The Stored SS test with the same added time (2238.762 ps) returned 1100 in both. All those outcomes are known. Neither spacing has a positive digital guard.

## Scope

Keep the original commands, 1.08 V slow corner, 125 °C, clock, operand transitions, pre-fill model, initial state, device library, ngspice version, probes and readout times. Keep the four existing traces as fixed design points. Add only the eight missing calculations below, two inputs per setting. No interpolation and no dose or timing adjustment is allowed. Each new deck must be identical to the original 8 ps deck after normalizing only the printed step, maximum step and relative tolerance. The two step settings in the transient command move together. The solver can take smaller internal steps.

| Maximum step and requested output step | Loose, reltol 1e-4 | Tight, reltol 2e-5 |
|---|---|---|
| 8 ps | known | new |
| 4 ps | new | known |
| 2 ps | new | new |

Primary forecast for Active is that all four conditions with a 4 or 2 ps maximum step produce 0011, and both 8 ps conditions produce 0001, independent of the two tolerances. Predict 1100 in all six Stored conditions as a matched stability check. Freeze the exact decks and these calls before dispatch. Do not give any score for previously observed cells. Missing jobs withhold aggregate scores. A job failure must remain visible. A re-run is permissible only for an identified infrastructure or implementation failure and with identical circuit, numerical settings and scoring rule.

## Analysis

1. Independently reload each archived voltage trace under its own declared step and exact input hash. Apply the original dual-parser, path, reference, state, clock, width, rail, onset and settled-output tests to each individual run. The twelve prior 8 ns initialization controls remain development evidence. No new initial-condition check is implied.
2. Report every four-bit code and per-lane input minus local clock crossing. Count exact forecasts among four new conditions per input. A failed quality gate earns no success. A mismatched bit in any qualified run refutes the corresponding exact stability forecast. Also report whether any new Stored control fails.
3. At each fixed step and stimulus, count vector differences under the change of tolerance. At each fixed tolerance and stimulus, compare neighboring step sizes. Report all affected lanes and changes of crossing time. Flag missing cells separately and draw no conclusion for an incomplete contrast. An association with one setting here need not generalize.
4. Agreement on a finite numerical grid cannot certify convergence or assign a physical bit. Preserve the original ineligible cell, both observations and HOLD. No fabrication, operating point or safety margin is authorized by this exercise.
