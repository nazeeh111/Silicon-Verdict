# What survives if more IHP tiles are taken?

The [December 24 display](https://app.tinytapeout.com/shuttles/ttihp27a) removed eight sites from [our previous snapshot](../). One of the eight, selector 417, invalidates the earlier example. The new digital mock-up uses 420 and 484 for the first pair, keeping the same mux branches. The other six addresses stay fixed. No project has been moved, reserved or submitted. This analysis allows **our** addresses to change before submission.

[Registered question](https://github.com/nazeeh111/Silicon-Verdict/blob/3b40e303f1e993a2c9bae03401181f1e6b4d8c63/characterization/shuttle27/expanded/relocation/plan.md) · [Free sites](free.csv) · [Snapshot and prices](snapshot.json) · [Certificate](certificate.json) · [Independent verification](verify.py)

The [carrier comparison](https://github.com/TinyTapeout/tinytapeout-ihp-27a/compare/73ee85b216df5b258818d6c47f979b5ff3204c77...0fe4b89f402e328bfa6e96f3116ce06ccfb6ebec) showed ten new commits. All 78 changed paths were under `projects/`. The experiment retains the 61 input files pinned for the 560-position grid. It omits other projects. The controls occupy the two prior reference positions. Available sites are derived only from free full-tile rectangles and are not assigned to us.

## Cost and tolerance

Require each pair at the same local block index on opposite halves. Require a distinct selector branch for every block. The last two columns concern adverse removals of **physical sites** from this exact map. An arbitrary collection of losses up to the guaranteed number permits at least one new assignment. At the next number there exists a blocking set. Losing a single specific site can invalidate a fixed assignment.

| Scenario | Area in tiles | Three kits, EUR | Any losses tolerated | Fewest that can block |
|---|---:|---:|---:|---:|
| Two singletons | 2 | 1,105 | 79 | 80 |
| Two tall 1×2 blocks | 4 | 1,265 | 29 | 30 |
| Two 2×2 blocks | 8 | 1,585 | 14 | 15 |
| Six singletons | 6 | 1,425 | 39 | 40 |
| Six singletons plus two 2×2 blocks | 14 | 2,065 | 14 | 15 |

All totals are observed [IHP digital calculator](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=14&pcbs=3) scenarios at the academic/industry rate with three kits and economy shipping. The one-tile reference was €1,025. Confirm area grouping, access to all instances, the number of distinct packages, duties and taxes. These are planning figures. Qualifying one block for power, local density or timing does not qualify other positions.

## Proof

A symmetric singleton opportunity is two physical sites. Removing one site disables that opportunity. The 80 opportunities are disjoint. A placement that uses several such opportunities consumes one branch pair for each. The five branch pairs contain 10, 10, 20, 20 and 20 opportunities. To block a three-pair experiment at most two branch pairs can remain. Keeping the two largest and deleting one member of each opportunity elsewhere costs 40 sites. Any smaller loss leaves three branches with a choice on each.

For vertical and square footprints, the [certificate](certificate.json) lists a disjoint packing and a blocking set of the same cardinality. Every surviving pair in a packing is a legal fallback. One site loss touches at most one packed pair. For square blocks the 27 possible reflected footprint pairs include 15 mutually disjoint ones. The five odd columns in each of three two-row strips meet every possible two-column interval on the left side. Thus 15 losses suffice and 14 never do. Tall blocks have 30 disjoint reflected opportunities.

For the combined case, fewer than 15 removals leave some reflected square placement. Fix any one that survives. Remove its eight sites and its two selector branches from consideration for singletons. For each of the 54 possible square anchor pairs, count the remaining singleton opportunities grouped by branch pair. Keeping only the largest two groups would require losing at least 20 opportunities for 36 anchor pairs and 28 for the other 18. Because the square survived, deleting sites outside it counts exactly as in the singleton argument. Three other branch pairs therefore remain usable. The same 15-site blocking set for the squares rules out the combined case. This proves the original eight-loss prediction and gives a tight bound.

There are 38,000 choices of three reflected singleton anchors on distinct branches and 712,800 choices when adding the two square anchors. Orientations can share the same physical footprint. The figures count choices and carry no probability weight. The [standalone checker](verify.py) constructs placements from logical selector codes, recounts combinations, and rejects incorrect blocking sets, invalid shapes and overlapping packing witnesses. It needs Python 3.12 or later.

~~~sh
python3 -IB characterization/shuttle27/expanded/relocation/verify.py
python3 -Bm characterization.shuttle27.expanded.relocation.capacity
python3 -Bm unittest -v characterization.shuttle27.expanded.relocation.test_capacity
~~~

Re-evaluate on any later occupancy or carrier change. The argument counts site removals without inferring a probability of acceptance or a manufacturing yield.
