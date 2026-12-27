# Does the reported transition reach the register through the listed pins?

## Prior information

This follow-up starts from the [two-direction tables](direction-results.md)
at [b34beafb](https://github.com/nazeeh111/Silicon-Verdict/tree/b34beafb28a3c2cde8bf45d03a707391469a0489).
Both output directions exist in every arithmetic slot. In the original
matched layout the uniform gap among old eligible inputs and the gap over
all inputs have opposite signs. Those results, the earlier D-series
[common-input analysis](../common-results.md) and the logic of the
[side-input test](../../carryspan/masking.py) are known. No internal
pin-support count from these E reports was used to set this protocol.

The goal is to determine when inferring a path from the output direction
alone is defensible under settled Boolean logic. We will examine all four
82% E layouts at typical. The fast and slow models are sensitivity checks
on those same placements. Use the 3,072 arithmetic paths with zero mask,
both carry launches and both end directions. The other masks produced
identical reports and supply no additional samples. Do not reroute, seek
alternative timing paths inside a slot, tune a cutoff or discard a failed
comparison.

## Four nested tests

Use the extracted netlist, exact source and destination registers and the
ordered standard-cell arcs from the archived reports. Require the same
A and Q in both lanes. Hold all controls at their settled capture values.
Compute gate values before and after the carry changes in a two-state
model. Treat input combinations as equally weighted over all 65 bits.

1. **Endpoint** requires only a change in the nominated result bit in the
   reported direction. Recover the earlier means and class counts exactly.
2. **Pin directions** require every signal along the recorded path to
   change in its reported direction between the two settled states.
3. **Cofactors** also require every path gate to transmit that transition
   under all values of side pins whose constancy the logic cannot certify.
   Fix each certified side pin at its known level. Universally quantify
   the other side pins independently, including pins that reconverge.
4. **Stable sides** additionally require certified constant values for
   all side pins. This is the primary logic screen.

Certify stability at a gate if all its arguments are certified or a
certified controlling value forces the result. Use the library expression,
including intermediate gates in that expression, as the compositional
rule. This is a sufficient Boolean certificate under those assumptions.
An exclusion can be conservative. It does not establish a physical glitch
or impossibility in a richer timing model.

## Primary and secondary questions

For each layout and corner fix the pair already selected by the endpoint
rule, with larger bit number breaking a period tie. Report the exact
fraction of all input triples for which both selected paths satisfy each
test. This is the primary comparison. Use symbolic set intersection, not
the product of the two lane fractions. Count how much of the previously
rankable and newly recovered populations survives. Predict that the stable
screen excludes at least one selected pair in the primary panel. No
effect size or winner is assumed.

As a secondary calculation, apply each test before choosing the largest
period per lane. Keep every input missing either lane unranked. Report
the common mass, mean Direct minus Neural gap on it, the endpoint mean
on that same mass, the number of changed selections, and opposite
winners with both absolute gaps strictly greater than 50 ps. Report the
mean excess of choosing the unconditional peak winner over the faster
per-input score. The unchanged protocol still uses its frozen targets.
Reselected targets form a diagnostic. A missing path never has zero cost.

For every arithmetic path compare its support to the complete class of
operands giving that endpoint direction. Disclose partial support if it
occurs. Never infer a population total from the first representative.
Test at least the fixed 4,096-input stream by direct gate evaluation using
an independent representation. Include the earlier one-direction data in
the analysis of sign changes. Keep exact counts and fractions. Publish
the checks and any counterexample needed to explain a loss of logic
support.

**HOLD.** No timing result from this experiment is a measured period.
The proof does not model pulse shape, internal analog behavior, relative
arrival times, setup or hold sampling, or manufacturing variability.
