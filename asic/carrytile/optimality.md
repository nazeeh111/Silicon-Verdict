# The minimum bus cost for two lanes

The [protocol](packet-plan.md) fixes full reloads, both capture branches and the signed path observations. The [selected bytes](records/packets/selection.json) specify the operand pairs before consulting the input-support oracles. All numbers below count commanded clock edges in the fixed testbench. The claim excludes physical clock fidelity, analog response, energy, link time and sequences that rely on retained state.

## Derivation

Write A XOR Q for the bitwise exclusive-or of the operands. Bit j of the sum can respond to the incoming carry only when the lower j positions propagate it. That fixes those XOR positions to one. The initial carry and the required direction at result bit j then fix XOR bit j. Each signed requirement is a string of ones followed by one prescribed bit, read least significant bit first. Repeated or shorter requirements implied by a longer one can be dropped. The survivors on one lane are mutually incompatible.

Let **n** be the larger number of survivors on either lane. Let **b** be the number of survivors obtained by pooling both lanes and repeating the reduction. At least n operand pairs are necessary. If a schedule uses k pairs, each can cover at most one pooled survivor when the two words agree. A pair with different words can cover at most two pooled survivors and must pay at least one extra byte write. Each pair costs at least 37 edges per branch, including reset and readout. Hence one branch costs at least

~~~text
37 k + max(0, b − k) ≥ 36 n + b.
~~~

The two branches require the identical operands and separate transactions. The lower bound doubles.

## Construction and verification

A pair of surviving strings agrees wherever both specify a bit, or disagrees at exactly one bit. A disagreement can only occur at the last bit of the shorter string. Copy prescribed bits into the other word's unconstrained positions. Each match now needs four Q writes when the strings are compatible and five when they conflict. Fill unused positions in the shorter lane list with empty requirements.

The bipartite graph of compatible nonempty requirements consists of disjoint stars and isolated vertices. Two strings are compatible precisely when one extends the other. A shorter string with multiple extensions cannot itself extend another requirement in the opposite lane, since that lane's survivors are mutually incompatible. Pooling removes one occurrence per nontrivial star, the shorter center or one copy of an identical string. Match one edge of each such star. All unmatched opposite-side nonempty requirements now conflict. Pair the rest and match empty requirements at no additional cost. Exactly b − n extra byte writes suffice. This attains the lower bound for every group.

The [optimizer](packets.py) solves the integer assignment problem and supplies row and column potentials. The [second reader](packet_check.py) reconstructs the direction strings, checks dual feasibility and equality on each chosen edge, finds a maximum compatible matching by shortest augmenting paths and evaluates the lower bound directly. It decodes the actual transmitted bytes independently of the generator. A third check exhausts all 512 binary three-by-three cost matrices and all 4,096 pairs of allowed signed prefix types.

## Forecast from directions only

| Cost rule | Paired edges over twelve layout and polarity groups |
|---|---:|
| Shared operand word throughout | 10,730 |
| Separate complete words throughout | 9,840 |
| Shortest first with compatible byte broadcasts | 8,986 |
| Best of those three, selected independently per group | 8,966 |
| Assigned pairs with byte broadcasts | **8,930** |

The twelve groups have Σn = 120 and Σb = 145. The equation gives 2 × (36 × 120 + 145) = 8,930 edges. Assignment saves 36 edges out of 8,966 (0.40%) relative to the strongest comparison, with five strict wins and seven ties. Most of the difference from private writes already comes from using byte broadcasts. The sign conditions are necessary at the selected endpoints. A separate evaluation must establish whether the paths are supported internally and whether the commands return the right bytes.

~~~sh
python3 -B -m unittest asic.carrytile.test_packets
python3 -B -m asic.carrytile.packets
~~~
