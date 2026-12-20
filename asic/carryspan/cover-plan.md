# How many operand trials are necessary for signed path coverage?

This new forecast concerns signed timing paths in a pair of already routed [fanout studies](../carryline/records/repair/). The macro layouts, unrestricted checks, corner summaries and the fanout defect are known. The signed input populations in this test have not been scored. They are the evaluation set for a rule inferred from the [earlier six layouts](side-results.md). These two layouts reuse the same four programs and are not unseen programs, independent silicon or new training data.

## Frozen evaluation units

Use the 334-register designs [carryseven](../carryline/records/repair/carryseven.json) and [carryflipseven](../carryline/records/repair/carryflipseven.json). Their routed Verilog hashes are `430719789ecb1bdba9e39d45f7604bcbebf22ffab9689305df74024a4c99c4bf` and `17ef9309584f8ed29a4ade11aa97c1de217d5f4743c35b925013d892afe3ea46`. The latter has one unresolved fanout violation, fanout440/X, limit seven and observed eight. Include that layout as an adverse control. This test cannot qualify either for manufacture. Never change the applied limit, timing exceptions or acceptance rule to make it pass.

Run the existing [OpenSTA queries](../carryline/timing.py) on each original parasitic network, at ff, tt and ss, with arithmetic and bypass controls, and rising and falling launch. Retain the exact fanout fault separately from extraction, setup, hold, annotation and pulse checks. Each of 2 layouts × 3 corners × 2 signs × 8 lanes × 32 bits gives one arithmetic and bypass pair. Preserve every outcome, including invalid conditions.

## Predictions to score after path extraction

1. For every one of 3,072 pairs the signed arithmetic endpoint condition is sufficient for the internal directed transitions and for the side-pin cofactor criterion in both views at identical operands. Predict exactly 2^(63−j) joint inputs at bit j and 2^64 bypass inputs. A single differing count falsifies this universal forecast.
2. Under the earlier stable-side rule at least one pair per layout will have no joint input. Predict at least one of the twelve layout, corner and sign combinations will require two broadcast operands at bit 31 under the cofactor rule. Report the separate counts.
3. For each layout, combine the three corners by taking the union of requirements, separately per launch sign. Predict that each of the four resulting groups needs at most 33 distinct arithmetic and bypass operand trials when broadcasting all Q, and no more with private Q. Predict that the 104-entry panel does not cover all signed endpoints in either layout. Keep the 32 ordinary samples and the high-bit stress populations for estimation. The shorter targeted sequence is a separate diagnostic.

## Rule and budget

For an initial carry c and initial arithmetic output y, require the least significant j+1 bits of `A XOR Q` to encode `2^j − 1 + (c XOR y) × 2^j`. Bypass must track the carry. Derive the signed requirements from the timing paths before opening any input-support results from these two layouts. Publish the required XOR classes, counts and command schedules before scoring. Test the frozen schedules in the mapped logic, including any mixed lane assignments.

Two low-bit requirements are either disjoint or nested. Keep the finest nonredundant requirements. They are disjoint and supply a lower bound. One word per such requirement attains the bound under the sign model, with unused high bits set to zero. For private words compute this independently by lane and combine by index. Use the maximum lane count as a lower bound and pad shorter lists with their first representative. Always use shared A zero for the diagnostic and distinct transactions with settings 0F and 8F. Count a pair of transactions with the same initial words as one operand trial. Also report the number of transactions. Extra writes, serial transfer, resets, thermal controls and actual laboratory time are outside that objective.

Validate exact operand counts independently by decision diagrams over the 64-bit broadcast space. A separate packed concrete replay must check directional transitions, the Boolean side-input condition and register values on each scheduled input in the routed network. Preserve the earlier criterion and count schedule failures. A conflict, uncovered case or erroneous predicted equality must remain visible. No timing survival, frequency, energy or physical improvement is inferred.
