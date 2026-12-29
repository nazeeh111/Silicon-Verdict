# Which reversals could a paired experiment distinguish?

The six F outcomes are already [public](https://github.com/nazeeh111/Silicon-Verdict/tree/47eb91d8ba9a7ce22360b3242322611e1c040080/asic/carrytile/encoded/layout). This **retrospective design study** fixes an additional question before computing schedules. Each pair has opposite modeled mean winners for uniform inputs. A lab needs an individual input that can reveal the difference. How often could the same input expose both method rankings under a fixed clock budget?

Keep the [previous period model](../common_pulse/transfer/plan.md). Keep the three pairs of original, unfilled layouts, the three library corners and all 66 classes. Use independent uniform 32-bit operands A and Q and one uniform starting carry c. Each width and corner has the same denominator of 2 to the 65th power. Run the two orders **separately** on the same logical request. A pair of layouts does not constitute a single integrated device.

## Mechanism and outcome

* For each starting carry and trailing-ones length of A XOR Q, use the longest compatible period in each lane, breaking ties in favor of the higher bit. Keep the target from the primary arithmetic view when deciding the old word. The [encoding study](../../../asic/carrytile/encoded/layout/decisions.md) checked the dependence of the query on the control bits.
* For each of the four lanes complement its protected positions only if the target is protected and its Q bit differs from the pre-toggle sum bit. A lane whose register retains an already correct bit contributes no witness. Recompute the longest eligible endpoint and delay under each actual choice using the extracted timing table for that lane. Verify the repeated nomination, population and signs against the released evidence.
* For each layout assume an unknown static threshold within ±25 ps of each method's point estimate. A period at the threshold passes. Allow additive uncertainty of ±g around the requested pulse period independently between the two tests. The two lanes in a layout see the same pulse. There is no additional variable lane perturbation. Evaluate g of 25 ps primarily. Also report 0, 95.75 and 250 ps. The 95.75 ps point is an illustration motivated by the [sampling analysis](../../../docs/fabrication-window.md), with no guarantee that any instrument attains it.
* Each input must expose all four individual retention faults and the two layout gaps must have strictly opposite signs. For a faster period F and a slower period S in femtoseconds, an integer-picosecond request t qualifies only if 1000t − g ≥ F + 25000 and 1000t + g < S − 25000 with g expressed in femtoseconds. The equality at the fast end is intentional. Require the condition on both layouts. This criterion is sufficient in the deterministic interval model. It implies neither full path sensitization nor a physical capability.
* Report all strict sign reversals, those with both margins over 50 ps, those also visible, and those also admitting two individual timing windows. Keep the same unfiltered denominator throughout. Check visibility separately, including non-reversals. Keep a control with no complement on the same routed endpoint tables, without transferring any period across settings.

## Optimization and verification

Within each width, corner and allowance, choose one fixed request reused on both orders or one fixed request per order. Maximize exact whole-population mass meeting the criteria. Choose the smallest request or lexicographically smallest pair on ties. Emit an empty result on zero support. The choices can depend on the model corner and width, never on a particular input. Optimize the no-complement control by the same rule. Use two independent algorithms to establish each optimum. Verify both with direct inequalities, include off-by-one controls and retain the complete zero outcomes.

For every positive primary solution produce one concrete request with known arithmetic expectations, both encoded preloads, the required polarities and the four target bits. Keep an independent integer-arithmetic test. Rehearse the logic with the paired controllers without operating hardware. Use simulated faults for a hypothetical split between the two lanes. A fault injection cannot verify a timing boundary. No electrical configuration, physical prediction freeze, submission or purchase follows.

## Inputs

SHA-256 of uncompressed tables, in fixed order.

| Evidence | SHA-256 |
| --- | --- |
| Classes | `1d2d84a912b85b944e81271374f744335a6c6a3de986259f7b32bd25284ce428` |
| Primary endpoints | `232dc416757afd5e05127a5788c819669db43fe2758ea77f05ad6c7dc29d9b62` |
| Complemented endpoints | `359886be932a1b368e28fed6ee061f1e79c61e951083156aa0c994c3c3fb2256` |
| Control tests | `6bc5634dfdce066baa120a5d965d2fe4b09d8f0a6af9530aa88f1db01bff2d25` |

All operating decisions stay on **HOLD**. Hardware admission still needs separately proved clock transfer, measured limits, actual device identities and predictions fixed before testing.
