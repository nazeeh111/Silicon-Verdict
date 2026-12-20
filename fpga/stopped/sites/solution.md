# A candidate using nineteen bank edges

The [plan](https://github.com/nazeeh111/Silicon-Verdict/commit/1cab99051899a14a9077d47603743b0a8f02d31c) predicted that 19 edges would fail. The first test of the four transactions below identified **64 of 64 bits in the functional model**. We now freeze them before fitting physical flip-flop sites to the bit histories. They start at power-on with fresh counters. Values are decimal except for the mask.

| Tag | Input A | Broadcast B | Private slot | Private byte | Capture mask | Capture edges |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 213 | 15 | 6 | 240 | 5 | 1 |
| 1 | 213 | 15 | 7 | 240 | A | 1 |
| 2 | 205 | 51 | 10 | 204 | C | 1 |
| 3 | 0 | 85 | 11 | 170 | 0 | 0 |

Every transaction still includes reset, broadcast, private override, arm and capture. An arm transaction and a seal transaction are exchanged for each of those five stages. Even the zero-edge capture requires the final pair of serial exchanges. Totals are 20 commands, 40 serial frames in each direction and 1,480 bytes, before the idle and reset fault controls.

## Lower bound

1. Two equal copies that never receive a private write have identical histories for all broadcast values, masks, clock counts and tags. Every method therefore needs a private write to at least one copy. The rule of one override per transaction forces at least four transactions and four private edges.
2. With five or more transactions, reset, broadcast and arm already cost 15 edges. Four private edges bring the lower bound to 19.
3. At 18 edges or fewer the only remaining possibility is four transactions, each with a private edge. Exactly one copy of each method is untouched. Fix any one bit index. Those four untouched bits and the corresponding bit of the input echo byte (address 0) have the same reset, broadcast, private and arm values, including captures with zero pulses. The remaining two edges can change at most two sealed snapshots. At most four binary continuations are possible for the five bits. A collision necessarily affects at least one arithmetic bit. Even if one also sampled after every delivered edge, there could still be at most two capture samples that add information. The final seal of each burst repeats the last held value.

No enumeration of possible programs is needed for this lower bound. The assignment objective demands a unique history even against non-arithmetic registers. An address whose full byte can be recognized by other means might need fewer tests.

## Where the bound changes

The lower bound of 19 also holds with settled intermediate post-edge observations and the same edge costs. The candidate uses single or zero capture edges, so extra samples cannot reduce its discriminating power. This statement assumes stable digital values between rising edges. It says nothing about a probe that measures delays, glitches or combinational states.

An independent review supplied a counterexample to applying 19 when the comparison set is reduced to the arithmetic bits alone. In the same column order as above, use these transactions.

| Tag | Input A | Broadcast B | Private slot | Private byte | Capture mask | Capture edges |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 213 | 15 | 6 | 240 | 5 | 1 |
| 1 | 205 | 51 | 7 | 204 | 3 | 1 |
| 2 | 0 | 85 | 10 | 170 | 0 | 0 |
| 3 | 0 | 0 | 11 | 255 | 0 | 0 |

The [comparison](comparison.py) gives 64 distinct arithmetic signatures on each map but only 40 unique against all registers. In the original layout address 8 bit 2 matches address 0 bit 2. In the exchange layout the same collision is at bit 1. An 18-edge program is optimal for this weaker goal since with only 17 edges the four untouched copies could use at most two binary codes. Simply deleting the third capture pulse from the original 19-edge program leaves 48 distinct arithmetic signatures, of which 32 are unique against all registers. Addresses 8 and 12 then agree at bit 0 on both maps. These follow-up comparisons do not change the original selection.

## How the four transactions were found

At 19 edges and four transactions the preceding argument forces three single-edge captures and one zero-edge capture. On each positive capture, the output of each enabled, untouched arithmetic byte must complement B in every bit. Otherwise a bit stays fixed in one round for all four untouched copies. To be distinct the four copies would have to use all four possibilities for the other two rounds. One of the echo and inverted echo bits also stays fixed in that round, forcing a collision.

The [search](census.cc) tries the unique byte A for each B that gives the complement, then enumerates nondecreasing triples of broadcasts. For each bit it records the three-bit change words of the unmodified control registers. The untouched arithmetic change words must avoid the union of those control words over **all** bit indices. A broadcast column code repeated for three or more bit positions cannot be resolved within a method by the last broadcast alone. Require each column code to occur at most twice. These filters are necessary. Candidate programs must still be tested against every physical register.

The first surviving triple is 15, 15, 51. The two equal inputs force identical control changes on their first two captures. Complementary masks 5 and A give every untouched arithmetic bit unequal changes there. Mask C distinguishes the two remaining pairs of roles. The broadcasts 15, 51 and 85 give eight distinct column codes. The private writes complement one member of each identical pair. The [program reader](program.py) compares every expected arithmetic history to all 144 simulated state bits. Identification in each actual decoded configuration is a separate test. No board observation or timing follows from the candidate.
