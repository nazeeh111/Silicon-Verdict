# Will a shared pre-add improve the choice of a signed filter?

**Forecast.** Choosing among all three designs by four-input lookup table count times depth will reduce mean regret on the eight reference filters compared with the same rule over the two conventional designs. A tie fails this forecast. The outcome is the product of count and depth after separate six-input lookup table mapping. The second forecast is a higher fraction of strict product order reversals on the deliberate disagreement pairs than on reference pairs. An empty comparison is unresolved.

The unit of the first test is a filter. The unit of the second is a pair of candidate designs for the same filter. Both tests concern technology mapping in one toolchain. Counts and levels are structural proxies. They do not measure physical area, delay, energy, FPGA behavior or fabricated silicon.

## Inputs and candidates

Each circuit accepts three independent signed four-bit samples. Sample zero occupies the low nibble of the 12-bit input. The output is the exact signed 11-bit dot product with three fixed coefficients. The magnitude cannot exceed 8 × 3 × 31 = 744. No clipping, delay line or state is included. This differs from the [earlier four-tap filters](../sparse/fir/plan.md) with mirrored coefficients, unsigned samples and a biased output.

Order the 220 increasing triples of distinct odd magnitudes from 9 through 31 by SHA-256 of the ASCII string `sv-dsp-1/a,b,c` using decimal integers. Keep the first 16. Cycle the signs of the last two coefficients through ++, −+, +−, −−. The first eight filters are a small hash-selected reference with balanced signs. The other eight supply a disjoint pool for targeted pair comparisons. This is a designed sample of one family. It cannot estimate the frequency of these cases in applications.

For every filter, generate all three proposals before six-input mapping.

* **Infer** uses signed constant multiplications and addition or subtraction, leaving the transformations to Yosys.
* **Digits** uses a conventional nonadjacent signed-digit expansion of each coefficient and a sum of shifted samples.
* **Share** factors out one common weight on a signed sum of two or three samples. A sample enters that sum with its coefficient's sign. Subtract the common contribution from each coefficient and expand the remainders and weight in signed digits. Enumerate weights 3 through 31 that have at least two nonzero digits. Rank by the number of binary additions for the pre-add and the shifted terms, ignoring unary negation. Break ties by the sum of absolute remainders, weight, signed inclusion tuple and remainder tuple, all ascending.

The assistant wrote this Share proposal and implemented both standard controls in the same session. Share uses established algebraic transformations. No claim is made about a first discovery, an external model endpoint, training data or historical exposure of a model to related tasks. Held out here means the six-input mapping results on these new tasks were unavailable when selecting the sources, rules and predictions. The task inputs and four-input maps are public at the freeze.

## Qualification and predictions

Use [contest.py](contest.py) for the exact generator, proof, mapping scripts and scoring. Yosys 0.70+219 at 5053d0e26 and its bundled ABC 1.01 were used for prediction on macOS. First require Yosys SAT to disprove a one-unit mutation on a separate control (7, −5, 19). Prove every candidate against a signed multiply-add specification for every input. Independently evaluate the truth tables of every exported lookup table network on all 4,096 words against Python integer arithmetic at both widths. Any proof, mapping, timeout or comparison failure blocks a complete result. Do not drop a failing entry or substitute another filter.

Each width starts from the original RTL and uses `synth -top filter -flatten -noabc` followed by `abc -lut 4` or `abc -lut 6`. Count all live single-output lookup tables and count the longest chain from any input to an output. Give each table unit weight regardless of its fan-in. Equal products prefer Infer, then Digits, then Share. Two additional selectors minimize count first or depth first over all three candidates, breaking ties with the other dimension and then the same method order.

Freeze [four.csv](four.csv), [picks.csv](picks.csv), this plan and the code at a public revision before acquiring any six-input map. Source digests cover generated RTL and map digests bind numbered ports, wiring and truth tables. The latter may change with net numbering.

## Scoring

For each filter subtract the smallest six-input product among all three candidates from the product of the selected design. Divide by that same minimum and multiply by 100 to obtain percentage regret. Compare the arithmetic means across reference filters, counting ties at the optimum as hits. Report the conventional mean minus expanded mean in percentage points and the range obtained by dropping one filter at a time. Keep each method's raw results, all changes and losses. The pool and combined summaries are descriptive.

Take all three unordered method pairs for each reference filter. Within the second pool, select all pairs in which the four-input count and depth have strictly opposite preferences. Keep the remaining pairs as a separate group. A strict reversal requires opposite signs of the four-input and six-input product differences. Divide by all pairs in the group, including ties. Assign a tie at both stages to the predictor tie category. Each pair is retained even if it maps identically. Related pairs share designs and cannot be treated as independent trials.
