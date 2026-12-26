# Three branch choices cover the full placement guarantee

On the [December 26 map](../snapshot.json), **three** preselected assignments of block pairs to multiplexer branches suffice to survive **any fourteen** withdrawals. The slots within those branches stay movable. No menu of one or two branch assignments reaches that guarantee. A specific fifteen-site loss blocks every assignment on the map.

[Before the search](https://github.com/nazeeh111/Silicon-Verdict/blob/a73fd6feaad46948f0e50f207ecdab18a860ce7b/characterization/shuttle27/expanded/branches/routes/plan.md) · [Coordinates](../free.csv) · [All counts, cuts and example placements](certificate.json) · [Independent reader](independent.py) · [Digital trial protocol](bench-plan.md)

Each row below names the four **left** branches in role order. Right partners use the corresponding branch plus two. The first three roles each carry two 1×1 modules. The last role carries two 2×2 modules. Each realized panel therefore occupies 14 physical tiles. A site belongs to a footprint even when it is not its selector address.

| Policy option | Pair 1 | Pair 2 | Pair 3 | Squares |
|---|---:|---:|---:|---:|
| Preferred | 13 | 17 | 25 | 21 |
| Move the first pair | 9 | 17 | 25 | 21 |
| Move the squares | 13 | 17 | 25 | 9 |

These are conditional placement calculations. No site is held. The cost example for one 14-tile experiment, three kits and the displayed shipping option is €2,065. It is a historical calculator result, not a quotation. The menu describes alternatives before submission. It does not purchase three panels or authorize moving a project afterward. Recheck the [actual grid](https://app.tinytapeout.com/shuttles/ttihp27a), carrier revision, assignment, electrical conditions, process checks and written approvals. **HOLD.**

## What has to stay flexible?

| What may change after a site disappears | Worst-case losses tolerated |
|---|---:|
| Nothing | 0 |
| Slots on the December 24 branches | 4 |
| Slots on the best single branch assignment | 9 |
| Selection among the eleven complete [prepared panels](../menu.json) | 9 |
| Slots on any of the three assignments above | 14 |
| All slots and branches | 14 |

The three choices admit 158,400 complete ordered panels without withdrawals. The unrestricted search admits 4,276,800. They agree on the worst-case loss budget. They can differ on specific lists of 15 or more losses. A guarantee of 14 does not mean that every list of 15 fails. Each role keeps its left and right orientation. No routing, timing or yield model enters the comparison.

## Why the guarantee is exact

Collapsing each reflected pair of sites into one opportunity leaves five left branches. Branches 9 and 13 have ten singleton opportunities each. The other three have twenty each. A given square pair consumes at most two such opportunities in any one branch. One physical loss removes at most one singleton opportunity.

The paired square footprints occupy three disjoint strips. A strip contains nine different square positions. A qualifying branch can select any of the nine within its strip. In each strip the certificate gives five disjoint footprints and five physical sites touching all nine. Thus exactly five losses can block a strip.

| Strip | Possible left square branches | One blocking list of physical selectors |
|---|---|---|
| Upper | 9, 13 | 289, 293, 297, 301, 305 |
| Middle | 17, 21 | 545, 549, 553, 557, 561 |
| Lower | 21, 25 | 673, 677, 681, 685, 689 |

First suppose at least one of the two lower strips is usable. The squares can use branch 21. Branches 17 and 25 each retain at least six singleton choices before taking out the squares. At least one of branches 9 and 13 has a surviving opportunity because exhausting both costs 20 losses. Neither is touched by a square on branch 21. Choose the first pair accordingly.

If both lower strips are blocked, they account for at least ten distinct losses. At most four losses remain for the upper strip. Some square pair on branch 9 survives. At least six singleton opportunities remain on 13 before placing the squares. The larger branches again have enough space. Taking all three blocking lists stops every square pair.

**Minimality.** A menu must cover all three strips. Otherwise ten or fewer withdrawals suffice. It must therefore include an upper-strip assignment. Every upper-strip square touches both 9 and 13. Each other assignment uses at least one of those two branches for a singleton pair, since it needs three different singleton branches in addition to its square branch. A single other assignment would let ten losses exhaust one of those branches and disable the entire menu. At least two non-upper assignments are needed, one avoiding 9, the other avoiding 13. Our three meet that lower bound. At least two roles must vary, since the square branch must change and the non-upper alternatives must differ on a singleton role.

## Independent enumeration

[The search](policies.py) scores a menu by its covered strips and the two possible omissions. Fewer than five losses per covered strip in total leave some strip. If only the upper strip remains, the other covered strips have each consumed five losses, leaving fewer than five for the upper strip. If a lower strip survives and neither small branch has been exhausted, use an assignment covering that strip. If one small branch is exhausted, that costs ten losses. Any lower assignment avoiding the exhausted branch can then use one of its five disjoint square pairs. It has at least six remaining singleton opportunities on the other small branch. This gives the exact threshold for every menu. The blocking sets supply the converse.

[The second calculation](independent.py) reads physical coordinates, joins overlapping footprints into strips and verifies the packing and blocking evidence. For budgets 4, 9 and 14 it considers every possible set of disabled strips and exhausted branches. It credits mandatory losses only on disjoint supports. For each remaining branch it bounds the number of singleton possibilities left after square placement. It checks every menu against those sufficient conditions and computes a matching upper bound from actual physical withdrawals. The first reader attempt stopped on a path type error. Passing the CSV filename as text resolved it without changing the grid or method.

| Prepared tuples | Menus tested | Tolerate 4 | Tolerate 9 | Tolerate 14 |
|---:|---:|---:|---:|---:|
| 1 | 120 | 96 | 24 | 0 |
| 2 | 7,140 | 1,680 | 5,460 | 0 |
| 3 | 280,840 | 21,344 | 247,400 | 12,096 |

Of the 12,096 winning triples, 864 retain the preferred branch assignment. Exactly one changes at most one pair of branches in each fallback. Local addresses can still change within all four pairs. Selector-bit changes break ties and do not estimate routing cost.

## Reproduce or test a withdrawal

```sh
p=characterization.shuttle27.expanded.branches.routes
python3 -B -m "$p.policies"
python3 -B -m "$p.independent"
python3 -B -m unittest -v "$p.test_routes"
python3 -B -m "$p.policies" --lost 545
python3 -B -m "$p.policies" --lost 289 293 297 301 305 545 549 553 557 561 673 677 681 685 689
```

Address 545 is inside the preferred square. Removing it disables that exact panel even though 545 is absent from its eight addresses. The solver changes the square addresses to 678 and 742. The last command removes a minimum blocking set. The output compares all policies and reports a null choice when no assignment remains.

Here all policies minimize branch changes, then address changes, selector-bit changes and the numeric address tuple, starting from the preferred panel. For the eleven ready panels this replaces the earlier [first-survivor order](../menu.py) within this comparison. Review found that removing 416, 418, 420, 422, 424, 428 and 430 made that earlier order change 20 bits when 18 sufficed. The revised comparison also breaks an equal-cost tie by first address 418 after removing 416, 420 and 422. All nine stored examples and the three frozen hardware cases are unchanged.
