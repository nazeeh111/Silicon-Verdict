# Can both lanes expose a missed write on the same input?

Two tests can expose either of two registers separately while leaving no single trial that exposes both. That matters for a chip comparing two implementations under one clock pulse. If one lane's stored bit already equals the right answer, the readout cannot establish whether that bit captured.

This follow-up uses the [published endpoint table](records/maxima.csv.z) from [eight routed layouts](https://github.com/nazeeh111/Silicon-Verdict/tree/d90d2f1cdb59d6fb8280000895f49a2ef9de60c6/bench/carrytile/complement). All layouts and the earlier [complement experiment](README.md) were known. This is a **retrospective logical calculation**. The choices below do not amend the earlier experiment or its freeze.

## What one comparison means

Fix the layout, timing corner, input family, low propagate length and initial carry. Take the bit at the largest eligible path estimate in each lane. For a particular transaction to expose both writes, the expected result at each of these two physical registers must differ from its own preload. Read both lanes in that transaction. Check addition and bypass separately. Each branch can use its own transaction. There is no inference from a success on another input or branch.

The 9,504 endpoint rows give 4,752 comparisons. In 216 of them at least one lane has no strict candidate. We retain those rows as unavailable. There are no tied maxima in this table. The reader rejects multi-bit ties. Corners, carry directions and reordered layouts reuse paths. These counts describe the complete table and do not represent independent samples.

| Choice of preloads | Complementary pairs | Transactions per layout | Both branches, original six | Both branches, two additional layouts | Rows with byte floor 4 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier inputs | 99 | 1,584 | 2,123 / 3,411 | 573 / 1,125 | 55 |
| Fit to the original six | 190 | 3,040 | 3,411 / 3,411 | 1,029 / 1,125 | 50 |
| Fit to all eight | 190 | 3,040 | 3,411 / 3,411 | 1,125 / 1,125 | 49 |
| Independent of positions | 374 | 5,984 | 3,411 / 3,411 | 1,125 / 1,125 | 3 |

Of the 96 misses when using the six-layout choice on the two additional layouts, 84 miss both branches, seven miss addition alone and five miss bypass alone. Another minimum-size choice using all eight layouts eliminates those misses on this table. The six-layout construction uses only the first six sets of bit indices, but was designed after the other results were public. This comparison cannot estimate prospective transfer performance.

The position-independent schedule covers every pair of changing sum positions and every pair of bypass positions. This includes choosing the same index in the two distinct registers. The sum positions stop at the first non-propagating bit, or at bit 31 if the carry traverses the word. Bypass includes all 32 positions. Counting unordered position pairs with replacement for each direction and branch gives **143,616 checks**. This guarantee concerns two selected positions. It makes no claim that three or more selected positions are visible at once.

## Constraints and cost

Use all 99 rows from the [original trial generator](../../../firmware/carrytile.py), even when two rows have the same propagate word. Each row retains its 32-bit word P = A XOR Q. Each stored representative Q specifies A = P XOR Q and also requires the whole-word complements of A and Q. Arithmetic returns the low 32 bits of A + Q + t for final carry t. Bypass returns t in all 32 positions. In every byte, require a Hamming distance of at least three from Q to **each** of the four possible return bytes. The floor applies to both members. It preserves a minimum amount of contrast in the surrounding readout. Instrument sensitivity requires separate calibration.

A pair costs 16 transactions, from two preloads, two initial carries, two branches and active and inhibited controls. Every transaction starts afresh with three synchronous resets. The 124 steps include 16 clock edges and 108 stopped byte reads. We minimize the number of pairs with those requirements fixed. Allowing asymmetric operands, skipping controls, merging rows or accepting a lower byte floor defines a different problem.

### Why the known positions require 190 pairs

Below the first stop k, all active sum bits agree with one another. The stop, when present, has the opposite value. Complementing both operands preserves the active sum bits and flips the stored bits. Consequently, if two targeted Q bits are equal, one member exposes both in bypass. The same rule works for addition except when the targeted pair straddles the stop, where the stored bits must differ. Each link from a lower position to the stop therefore needs at least two pairs. A byte-by-byte search tracks both carries and only the stored bits that occur in these links. It finds the smallest union of satisfied requirements and tries a floor of four at the same cost.

In each fit, nine rows need just one pair and 90 have a stop link. One of those 90 requires a third pair. Row 85 has family 2, k = 19 and P = `fff7ffff`. Suppose two pairs suffice. Swap the members of each pair if necessary to set bit 19 of both representatives to zero. Each of positions 16, 17 and 18 must have code 01 or 10 across the representatives to meet both conditions with 19. The links (16, 18) and (17, 18) require equality on at least one input, so all three codes must agree. One representative then has four zeros at positions 16 through 19. Its third byte is a multiple of 16, and the corresponding sum byte at t = 1 is `f8`. At least three ones in that stored byte leave at most two differing bits with `f8`. This violates the floor. The constructive choices `07070707`, `07130707`, `071b0707` meet all the requirements. The total is 9 × 1 + 89 × 2 + 1 × 3 = **190**.

### Why position-independent coverage requires 374 pairs

Read each bit position as a column across the representatives. To expose any two positions together in bypass, no two columns can be complements. The byte floor requires three to five ones in each representative's octet. The [independent checker](verify_simultaneous.py) enumerates sorted multisets of eight columns. One or two representatives are impossible. With three there are 26 valid multisets, each using all four even-parity columns or all four odd-parity columns.

Normalize a stop column to 000. This rules out 111 everywhere and leaves only the even set. A full octet below the stop must then contain a 000 column. That position can never differ from the stop in a representative, as required for addition. Thus k from 8 through 31 requires at least four pairs. For k below 8 the checker independently tries all admissible first bytes. Two such bytes determine the third by XOR. This rules out three pairs at (family, k) equal to (0, 6), (0, 7), (1, 5), (1, 7) and (2, 7). When k = 32 there is no stop.

The [constructor](simultaneous.py) supplies actual 32-bit choices. Checking these words by direct integer addition closes the bound. Twenty-two rows use three pairs and 77 use four, for **374** total.

## When rows may share a transaction

The [methods supplement](../../../paper/visibility/) considers a second cost model. Count identical reset-isolated transactions once within a schedule. The 99 labels contain only 94 distinct propagate words. The coincident zero-based row groups are (31, 64, 97), (32, 65, 98) and (63, 96). They have identical target positions and timing values in the endpoint table.

For each distinct propagate word, the largest lower bound among its labels is necessary. A physical operand pair determines exactly one propagate word by XOR, so the group bounds add. The [assignment checker](pool.py) reconstructs every command and both scans, verifies contiguous blocks of eight controls and compares 6,913,152 repeated pin values. Within each fit the shared schedule attains 182 pairs or 2,912 transactions. The position-independent schedule attains 356 pairs or 5,696 transactions. The earlier 99 inputs use distinct operand pairs even when their propagate words coincide.

Run `python3 -B -m bench.carrytile.complement.pool --csv eight` to map original indices to shared indices and the first transaction carrying that command. This alternative leaves all prior observations intact. Keep real repetitions for drift, ordering effects and variability.

## Reproduce or inspect one trial

Run from the repository root with Python 3.12 or later. The optimizer and the independent checker use the standard library and read the [stored choices](records/simultaneous.json). The command decoder compares two software oracles and verifies [stream digests](records/simultaneous_bus.json). Nothing here communicates with a device.

```sh
python3 -IB bench/carrytile/complement/simultaneous.py
python3 -IB bench/carrytile/complement/verify_simultaneous.py
python3 -B -m bench.carrytile.complement.simultaneous_bus
python3 -B -m bench.carrytile.complement.simultaneous_bus --menu eight --csv
python3 -B -m bench.carrytile.complement.simultaneous_bus --menu eight --transaction 253
python3 -B -m unittest bench.carrytile.complement.test_simultaneous bench.carrytile.complement.test_simultaneous_bus
```

The CSV gives the first transaction index for each branch. `absent` means the comparison lacks a strict endpoint, and `miss` means no transaction supplies both contrasts. Transaction indices are zero-based within the named schedule. The trial number identifies the original control setting. The command stream is in [stopped-clock format](../../../firmware/tile_capture.py). Each index can be verified by comparing the appropriate before and after bits at addresses 0–3 and 4–7.

## Gate checks to run separately

Before interpreting the new stimuli, compare the complete reference command stream and predicted scans with the archived pair, and every probed pin with the earlier Icarus results. On all eight pinned bare netlists, expect exact settled scans, the original strict path directions and stable side inputs at strict hits. Keep changes outside strict support separate. For each selected transaction, predict that replacing the two nominated register outputs by their preloads together changes exactly the two selected bits and release restores the scan. Check both directions and all other bytes. Report exceptions and retain the source and stimulus hashes.

These are predictions for a two-state functional model. Even a successful check cannot show that an edge was fast enough, that changing an operand leaves delay unchanged or that a real timing fault persists. Hardware remains on [HOLD](../../../docs/continuation.md).
