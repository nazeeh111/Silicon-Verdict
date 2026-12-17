# Does a cheaper capacitance model choose the same fill?

This experiment is about choosing a fixed layout for a known workload. The workload may concentrate on one transaction. No test changes physical filler at run time. We have already seen the standalone rule checks, printed capacitor totals, two 1-port studies and the earlier timing predictions. We inspected connectivity and counted active nets before this plan. We have not evaluated the joint transition scores below. These are five known simulated layouts. No claim of prospective silicon testing is possible.

## Decisions before scoring

Use every standalone marker-free copy of each one-tile assignment in the named studies at [the input revision](https://github.com/nazeeh111/Silicon-Verdict/commit/29895675170176c05153ed9c329b5ca106fbc4f9). The eligibility is conditional on different edge policies. None has integration approval. Hold the register order, logic placement and routed drawing metal fixed within each comparison. Exclude the primary 420 nm diagnostic because its standalone density check failed. Never compare absolute scores between the two assignments as evidence of a fill effect.

| Assignment | Candidate | Source | Filler GDS SHA-256 prefix | Sum in fF |
|---|---|---|---|---:|
| Primary | 210 | [Neighbors](../panels/neighbors/four/) | 387f06128da61e92 | 17051.81411 |
| Primary | 285 | [Perimeter](../panels/perimeter/) | cd5b0247e40b8abb | 17046.77819 |
| Primary | 325 | [Corner placement](../panels/corners/validation/rim/) | f1c9643cc765e151 | 17049.00236 |
| Exchanged | prior | [Refinement](../panels/refined/exchange4/) | 2c2a958d5e7570d7 | 17405.14107 |
| Exchanged | revised | [Corner placement](../panels/corners/validation/exchange4/) | a67ae35b0bff96b1 | 17404.65960 |

The simple sum forecasts 285 and revised. We predict that in **each assignment** at least one of the 2,048 single-bit launches has a strict reversal between the effective diagonal and the full quadratic score for some eligible pair. Report both tests even if neither succeeds. Also predict that the independent-node lower and upper bounds below alone will certify a unique minimum for more than half the 65,280 changing words in each assignment. This second forecast is a test of the screening method. Both use the complete frame, before any fitting. Keep ties. A result that cannot be ordered at the available precision stays unresolved.

## Inputs and observable

Use the placed gate netlist and the [existing launch definition](../../asic/fourway/README.md) for each of the 65,536 words $w=A+256B$. The enable command is 0x2f throughout the capture. Evaluate the cones feeding the eight data lanes 6 through 13 immediately before and after the ideal launch from $B$ to $C=21A+25B\bmod 256$, with $A$ held. Check the corresponding next-state functions and count every net that changes anywhere in the frame. Expected counts are 909 primary and 885 exchanged. A net shared between cones enters only once. Validate the Boolean states on the routed gate models in Icarus, including a deliberate bad read. Log incomplete or inconsistent checks. The 256 words with $C=B$ supply zero-score controls. Retain all modes, including the 2,048 words with exactly one changed launch bit. One common launch moves all eight copies together.

Recover the correspondence with the earlier [schematic comparison](../loading/one-tile.md) only after checking the exact source netlist, the placed connectivity and the complete extracted MOS graph. Check all five archive identities and identical bare layouts within each assignment. Take the value of each capacitor exactly as printed in the SPICE export. Sum parallel edges, including couplings to other active gates. Set terminal voltages to the **signed change** in the settled Boolean value. Clamp the change at every other device-connected node to zero, including unmodeled internal nodes. Minimize over capacitor-only nodes. We label this quadratic score $S$, in capacitance units.

$$ S(x)=\min_y\sum_{\{i,j\}} c_{ij}(z_i-z_j)^2,\qquad z=(x,y). $$

Use exact elimination to obtain the matrix on the selected terminals. Treat isolated floating components separately. Recheck the effective diagonal against a separate solver and the complete quadratic form by an independent reduction or exact variational witnesses. Verify the effect of common, opposite and single-pin switches on small examples. Bound all rounding on the full population before calling any ranking or certificate. Use adverse mutations and deliberate ties.

This is a quasi-static comparison of linear capacitors under prescribed changes. It omits nonlinear and resistive effects, time ordering, glitches, switching of other logic, clock transitions, driver energy, package, supply and temperature. It does not predict measured energy, dynamic power or timing. All assignments remain on hold. Standard foundations include [Kron reduction](https://doi.org/10.1109/TCSI.2012.2215780). The extraction of actual floating metal is a separate physical problem, e.g. [Yu, Zhang and Wang](https://doi.org/10.1109/TCAD.2005.853690). Our comparison starts from the archived model output.

## Cheap models and a checkable selection rule

Compare the printed total with the following word-dependent baselines. Lower scores win. Resolve numerical ties by the table order and publish tie counts.

1. Sum incident capacitance over switching terminals. This drops all cross terms and grounds all capacitor-only nodes.
2. Use the exact effective diagonal. This permits floating nodes but still drops cross terms.
3. Clamp the capacitor-only nodes to zero and include direct coupling between active terminals.
4. Delete all edges between capacitor-only nodes. The resulting stars have independent optima. Use this lower bound $L$ as a score. Evaluate the omitted edges on those same optimizing voltages for an upper bound $U$. A vertex without any terminal neighbor is assigned zero for the upper bound. Nonnegative edge weights give $L\le S\le U$. Only a strict upper bound below all competing lower bounds certifies a choice. Count false certificates and abstentions. Do not count an abstention as success.

Use the midpoint for an additional baseline. Try learning a single weight in $L+t(U-L)$, $t\in\{0,1/16,\ldots,1\}$, on one quarter of the words in each assignment. The first two bits of the SHA-256 of the ASCII string `sv-joint|` followed by the unpadded decimal word must both be zero for training. Minimize total excess over the full quadratic oracle on those training words, breaking ties by the smaller weight. Freeze both weights before scoring the remaining words. Keep all failed predictions. Compare learned and fixed policies to choosing the best single candidate on training. If the exact best weight is ambiguous, resolve the training sum by exact arithmetic. No model may use a test label in training.

Report counts and regret, the excess over the minimum eligible score for that word. Give average and worst regret. Compare a layout chosen for uniform operation with a layout chosen by minimizing the largest per-word regret. Separate assignment, single-bit subset, full frame and fitted-policy evaluation. This is a census of artificial input words. The split supplies no independent chips or circuits. A successful proxy forecast or a win on these words confers no manufacturing credit.
