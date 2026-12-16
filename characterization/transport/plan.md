# Can a clock correction move between two routed loads?

## Question and separation from earlier work

The earlier coupled [two-tile simulations](../words/) and the [one-tile direct-drive responses](../aliases/) are known. We have not coupled either one-tile four-program netlist to this pad and carrier model. Predict the external rising-edge spacing needed to reproduce a **1,532 ps** ideal project-pin spacing at the new loads. Separately check whether the eight selected bit values and the eight whole bytes at a single direct-drive input are preserved. Matching the interval need not reproduce the local clock slew, high time, internal skew, current, data history or answer.

Use the same archived TT0004 stub 34 network and project-era receiver as the earlier two-tile comparison. Replace only the modeled project, its input protocol and pulse pair. This is a prospective transfer within software, chosen using earlier results. The public [27a digital fixture](../shuttle27/) checks a different question. These SPICE decks do not model 27a routing, a particular die or equipment. They have ideal DC supplies, no package, no random device variation and ideal non-clock control drivers.

## Conditions chosen before acquisition

Test both routed assignments at typical devices, 1.20 V core and 25 °C. Retain every feedback register, the coupling network and the cut-load rule used by the previous one-tile test. Apply the previous 150 ps pad drive, 50 ps non-clock ramps, full preparation sequence and all four programs enabled. Use KLU and direct gmin startup, max steps 6 and 3 ps, wire sections at most 40 and 20 µm respectively, and relative tolerances 0.0001 and 0.00002. Treat the two settings as sensitivity checks on one calculation.

* **Original** uses A = 205 and preload 2. The intended states are 2 → 3 → 28. Retain the earlier bit prediction and the earlier observed decimal bytes as two separate comparisons.
* **Draw 0** is the first of the 32 unfiltered reference words from the earlier catalogue. Use A = 88 and preload 131. Its sequence 131 → 3 → 131 returns to the initial value. A check of the last byte alone could therefore accept zero clocks. Require the distinct preparation, launch, clock and monitor criteria below. No earlier bit forecast is assigned to this input. One draw cannot estimate performance over the population.

The original input is the primary test. Draw 0 is a separate reference condition. No search over seeds or replacement of invalid stimuli is permitted.

| Level | Rule | Requested separation (ps) |
|:--|:--|--:|
| a | Request the ideal interval directly | 1532 |
| b | Correct a constant bias estimated by the earlier two-tile simulation at 1,700 ps | 1567 |
| c | Invert a line segment between the two surrounding delivered spacings | 1574 |
| d | Wide control | 5000 |

For b use the original numerical setting at the previously selected 1,700 ps word comparison. For c take the same setting at the old short probe and at the first new two-tile grid point. The delivered intervals are 1,413.926 and 1,533.183 ps for external spacings 1,462.5 and 1,575 ps. Compute the inverse with exact fractions and round half up to the nearest whole ps. In each case set the two pad high times to half of the requested interval, capped at 1,000 ps. The altered width is part of the policy. A uniform time shift on both rising edges cannot change their separation.

## Frozen decision rules

For each policy in each assignment take the absolute error between the simulated pin spacing and 1,532 ps. Use the second numerical solution for the point estimate and the hull of both settings for sensitivity. We predict that rule c will have strictly less error than a and b on both original-input layouts. Require every upper error bound of c to be strictly below both lower bounds at its own layout. Classify a robust opposite ordering against any comparator as contradicted. Overlap or equality without a contradiction is unresolved. Missing evidence takes priority. Report the reference case separately. Give the absolute residual, difference from the best of the three tested policies and the maximum opposing additional error per policy before the sign could change. This is a finite decision loss. No optimization over untested commands and no distributional confidence statement are intended.

As a second prediction, rule c will preserve all sixteen original bit-3 forecasts from direct drive. Both Signed and Binary copies must pass bit 3. Both Direct and Skew copies must fail. Test every condition. Report the exact whole-byte matches to the mathematical target and, for the original input, to the earlier eight direct-drive observations, without turning that byte agreement into a policy success criterion. Report changes in byte pass across a, b and c. Give the complete outcomes of both numerical settings including rejected observations.

## Validity

Require a complete raw trace and accepted startup messages. Attribute exactly five ordered high and low crossings at half rail to the pad, the clock terminal and each of 124 local clocks. Check the source times, terminal swing and slew, inactive nodes at most 20 percent of rail, and a complete pair at the terminal. Across settings require no more than 10 ps shift on the project interval, either high width or the intervening low. Take register readings relative to the two observed project rising edges at the same offsets as the direct-drive test. At 500 ps before launch and 100 ps before the second edge require all 124 bits correct. At 2,500, 2,750 and 3,000 ps after capture require all 60 non-arithmetic bits correct. For each sample require agreement of both bracketing raw samples and their interpolant in the previous normalized rail windows. An uncertain arithmetic bit withholds that bit and its byte. No wrong byte invalidates an otherwise useful clock measurement. Require every one of the 124 bits correct on the wide control at both settings. Withhold the relevant input's headline if any required condition is missing, censored or invalid. Do not average devices, count numerical settings as samples or infer a clock limit from an isolated pass.
