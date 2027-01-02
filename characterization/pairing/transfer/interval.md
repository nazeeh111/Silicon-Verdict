# Can the 43-trial decision fail between two passing samples?

This is a targeted follow-up to [the three-gap analysis](README.md). It is not a second blind circuit. We have seen 90 and 180 ps and selected the slow condition and the two labels that nearly exhaust the budget at 90 ps. The interior results are unseen when this protocol is fixed.

## Fixed challenge

Run the slow reference at 1.65 V and 85 °C, preserving its GDS-derived diffusion geometry, drivers, receivers, 100 ps ramps, interconnect, 8 ns cycle and supply meters. A workload consists of one independently initialized trial with tag **0001** and 42 identical trials with tag **1010**. Controls remain fixed in each trial. The final two bits describe the two launch slots. For 0001, A starts first. For 1010, B starts first. Move only the later edge. The integer gaps are 90 through 180 ps inclusive. The two endpoints are repeated controls. The 89 interior gaps are challenges. There are 364 decks including the two solver settings. Repeated trials stand for weights and give no sampling degrees of freedom.

A user of the three-gap result might extend its 43-trial guarantee to every intervening time. We predict **that extension will fail**. A pulse on the majority gate can draw energy before the corresponding factored paths fully respond. An endpoint trend cannot establish a monotone difference.

The main prediction is that at least one interior gap gives mean regret for Majority **strictly above 0.05 fJ** under all four matched numerical readings on the total energy boundary. The stronger point prediction is that 120 ps does so. Both are scored even if one fails. The baseline predicts no failure between the two passing endpoints. Report crossings on the full integer grid and the peak, not just a single favorable trace. If a crossing depends on solver or integrator, flag it separately. No claim is made about the continuous interval between samples.

## Scoring

At each gap and numerical setting, sum the three supply energies for each design. Form the weighted mean with weights 1 and 42. Subtract the smaller of the three available mean energies from Majority's mean. Do not select a separate competitor for each tag. Repeat for the core alone as a diagnostic. The common integration limits, two solvers, two integrations and quality checks are unchanged. Require all 364 records, exact deck identities and agreement of the eight endpoint replays with the original archive within 1 aJ per reported rail. Any failure stays visible.

The study can falsify a universal claim by one example. Passing at every interior setting would only settle this particular combination of tags and settings. Changing which bit arrives first, the load, the workload or the allowed delay model changes the question.
