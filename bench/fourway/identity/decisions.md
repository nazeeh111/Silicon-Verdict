# How much can wrong labels cost?

[Question fixed before this calculation](https://github.com/nazeeh111/Silicon-Verdict/blob/c06745401b0ff76d01418026047c549f7082ff04/bench/fourway/identity/decision-plan.md) · [Complete results and counterexamples](choices.json) · [Optimizer](decision.py) · [Independent enumeration](verify_choices.py)

**Four challenges can protect a known pair of label maps. Six can protect the winner across all 2,520 duplicated assignments. Eight are needed for the separate register diagnostic including the two constant responses.** Every count excludes one all-enabled reference. These are different questions on the same register interface. The original hardware acceptance checks all remain in force.

This is a retrospective sensitivity analysis. The [two routed layouts](../../../asic/fourway/) and their rankings were already known. We read all 384 held-command setup endpoints, eight per arithmetic byte, for two layouts and three library corners. We vary their labels in the record, never the physical positions or delays. The numbers are modeled required periods with 250 ps clock uncertainty. They are neither silicon measurements nor estimated error rates.

## The decision

For an attribution $z$ of method labels to the eight addresses and an archived timing vector $t$, define

$$T_p(z)=\max_{i:z_i=p} t_i.$$

The released map is $a$. Two response words are jointly explainable with one erased and one substituted symbol per lane exactly when their Hamming distance is at most three. For a fixed sequence of masks $M$ let $D_{ij}$ be the number of packets separating role $i$ from role $j$. Keep the attributions in the declared family with $D_{a_i,z_i}\le3$ at every address $i$. This set is a union over possible compromised records. Its members need not all explain a single compromised record simultaneously.

A choice is fixed before viewing a diagnostic record. For an independent bound of $r$ per lane the exact worst loss of choosing $p$ over this set is

$$L_p(M,r)=\max_z\left[ T_p(z)-\min_{j\ne p} T_j(z)+2r\right]_+ .$$

Moving both copies of $p$ later by $r$ and all other copies earlier by $r$ attains the upper bound under each fixed attribution. The competitor must use the same attribution. Choose the method with the least $L_p$, breaking ties in the declared order Binary, Skew, Direct, Signed. If uncertainty also includes changing the arithmetic cell behind an unchanged enable, this calculation loses its interpretation. The [equivalent substitution](README.md#an-identity-control) demonstrates that failure.

## One sequence for all tables

Each row below minimizes the largest decision loss across two assignments, three corners and radii 0 and 25 ps. Methods may be selected separately per table. Break schedule ties by the sum of the twelve losses and then the first mask list in numerical order. All values are picoseconds.

| Allowed maps | Mask menu | 0–3 packets | 4 | 5 | 6 |
|---|---|---:|---:|---:|---:|
| Two released | Any of the three menus | 553.571 | **0** | 0 | 0 |
| All duplicated | Any four-bit mask | 879.800 | 355.550 | 355.550 | **0** |
| All duplicated | Two active methods | 879.800 | 553.571 | 553.571 | **0** |
| All duplicated | Subsequence of the eight issued challenges | 879.800 | 553.571 | 553.571 | **0** |

Zero loss means the same choice is optimal under all compatible labelings and perturbations in the model. The true implementation, validity of a test and correctness of the measurement are separate requirements. Four unrestricted packets suffice if the schedule can be tailored to each known timing table. The best common four-packet schedule instead repeats mask 2. That separates Signed from every other role, leaving 90 compatible maps. At the slow exchanged corner, choosing Signed can cost 355.550 ps. Forcing the original Binary prediction under the same uncertainty costs up to 879.800 ps. On that table the issued six-packet optimum chooses Binary and protects its lead.

## Why the counts are tight

* Fewer than four masks cannot separate even two labels. The released layouts exchange Direct with Signed and Binary with Skew. Their winners change identities when the labels are exchanged. Four separating masks, such as the issued subsequence 5, A, 6, 9 in hexadecimal, settle the two-map case.
* For duplicated mappings, swapping the two complete groups of the original winner and any competitor creates an alternative with a different winner. A zero-loss schedule must separate that winner from each of the other three labels at least four times. With two methods enabled per packet, a packet separates the winner from only two competitors. At least six packets are needed even on one table.
* For unrestricted masks shared between tables, Signed and Binary each win somewhere. Signed, Binary and Direct therefore need all three pair distances to be at least four. One binary partition contributes at most two to their sum. Six packets are necessary. The issued subsequence 3, 3, 5, A, 6, 9 achieves zero loss. Six masks using two of each of the partitions represented by 3, 5 and 6 separate all pairs at distance four. The optimized unrestricted schedule 2, 2, 4, 4, 6, 6 still allows six attributions. The unseparated roles cannot displace either selected winner in these data.
* Adding two constant alternatives changes the lower bound. Each valid method must be distinguished from both always-held and always-updating. The [eight-packet result](README.md) protects this larger diagnostic claim.

For each packet budget the optimizer searches multisets modulo reordering and complementation of individual masks. Both operations preserve all pair distances. For the issued order it searches actual subsequences. The independent checker starts with all 16 masks, reconstructs the 105 pair partitions and all 24 assignments of labels to each partition, and tests explicit corrupted binary words. It verified all 46 common optima, 552 separate choices and every reported ambiguity witness. A separate test evaluates the 256 corners of each selected adverse timing box. The physical protocol discards damaged data regardless of the mathematical diagnosis.
