# Can changing only the private write address remove the blind spots?

## What was known first

The [fixed-protocol study](../writes/) saw 192 unobserved byte destinations at the final scan of an eight-block mock-up. Its minimum of 192 extra reads holds when neither commands nor operands can change. The healthy strip designs and their isolated results already exist. Their bus design and lane order are known. The new carrier and schedule outcomes for the strips have not been scored. These are digital follow-ups on known circuits.

## Allowed changes and goal

Use the same eight blocks, reset, broadcasts, private data bytes, carry stimulus, tags, method masks, inputs, command times and two final scans as in the original 48 trials. Keep exactly one private write in each trial. In the largest block the original destination sequence is \(p_i=(13i+1)\bmod32\). Smaller blocks use that index modulo their private byte count. Use the same single permuted list of 48 indices everywhere, preserving every address frequency in every width. Change only the private opcode as seen by a block. The test intentionally changes which byte is overwritten and can change the expected arithmetic output. Do not compare timing on the two sequences as if their workloads were identical.

Under the [destination-set model](../writes/plan.md) determine all membership decisions from final stopped reads on the six small blocks and two squares. Minimize the number of changed indices in the 32-byte sequence subject to zero hidden decisions. Compare to the original, 1,024 random permutations and a steepest pair-exchange search. Random trials use Python 3.12 Random(560396) with in-place shuffle on a fresh copy of the original list each time. For the exchange search minimize the pair (number of hidden memberships, changed indices) lexicographically. Choose the first best improving unordered pair (i,j) in increasing index order. Stop when no single exchange improves the pair. For the proposed solution use an explicit lower bound and a matching schedule when possible. Otherwise give a checked upper bound and the remaining gap. Report counts and costs even if a comparator wins.

The original frequency pattern suggests a lower bound of 20 changed indices. Twelve source commands appear hidden in at least one destination, with eight of those commands occurring just once. A singleton needs a fully visible trial. The healthy repeated commands may be able to release enough such trials. This is a conjecture in advance of the computation. Check that the prior byte is actually distinct on each credited read. If a lower bound construction is available, use the first feasible deterministic matching in the declared trial order, preserving its search procedure. Check the schedule and proof independently. Do not use the four-lane scores to select or revise it.

## Frozen transfer and actual simulation

Commit the selected 48-entry sequence, control outcomes for the original panel and projected arithmetic results for those blocks before evaluating either strip on the new carrier. Project the same command list modulo 16 with no retraining. The four-lane strips are carryspan and carryflipspan, in that order, on the first reflected pair of 1×2 digital anchors sorted by left selector. Use a separate two-block carrier with both factory controls. This is a four-tile alternative to the original 14-tile panel. Test both the original and the new schedule. Predict complete membership coverage on both strips for the new sequence. If the unmodified sequence also suffices, report the tie. This tests an instrument design rule only. It is not independent validation of an AI model.

For the original panel simulate the new sequence with no extra reads, then repeat the exchange 84 ↔ 8A at the two square receivers. Expect both to be visible in final scans. For the strips simulate both orders with healthy and exchanged private commands at each macro. Keep the full selector, isolation, ROM and factory checks and record actual private commands, three status guards per trial and both final scans. Use the same official configuration and compare upstream generators, library logic and routed gates with the ideal source. Preserve the predicted outcomes before these jobs. Test data corruption and false provenance. Failure, ambiguous input identity or missing data blocks a transfer claim.

## Scope

No placement is assigned. No order, programming, spending or submission is authorized. All physical and environmental validation remains pending. Keep all earlier controls and failed cases.
