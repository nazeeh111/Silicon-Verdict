# Single-bit tests shared across both one-tile assignments

The [preregistered comparison](support.md) used the already known layouts, held controls and support counts. The roster and interval predictions were [frozen](https://github.com/nazeeh111/Silicon-Verdict/commit/a452b09359d60c5b914a22c88b8fd2549275e50c) before either new timing job. No previous directed command recurred. We find many intervals in which the two methods could differ. **None cleanly exposes the faster method's own boundary under the control requirement.**

Start with 65,536 input words. Exactly 2,048 launch just one arithmetic bit. Across all 16 arithmetic copies in two assignments, 626 words support at least one qualifying bit. The 818 word and bit combinations use bits 1, 2, 3, 4 and 7. On both designs, every returned pin, transition and net matched. The [primary](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49761004212) and [exchanged](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49761116773) jobs checked 1,572 and 1,710 unique Tcl requests. Across both layouts the independent gate exercise used 140,928 bus byte comparisons and 1,272,816 settled pin checks, including repeated guard transactions in each batch. Each batch rejected a wrong pin and an extra edge.

## What can an observer distinguish?

All counts below use the same 818 combinations per row. A local win requires more than 50 ps in the same direction in the two local comparisons, in both assignments and at each of three library points. A common interval additionally needs one pulse separation per corner that exceeds every faster check and every active control requirement, yet precedes every slower check, with over 50 ps between those bounds. The last column also requires the **fastest** member of the winning pair to require over 50 ps more than its own control at every corner. This extra criterion is relevant to measuring both boundaries. The weaker interval only addresses a possible pass versus fail demonstration. Neither predicts a voltage transition by itself.

| Comparison | Local wins | Common interval | Distinct passing time vectors | Also clears controls |
|---|---:|---:|---:|---:|
| Signed before Direct | 216 | 192 | 6 | 0 |
| Direct before Signed | 5 | 0 | 0 | 0 |
| Binary before Skew | 423 | 256 | 8 | 0 |
| Skew before Binary | 0 | 0 | 0 | 0 |

The 192 Signed cases all use bit 3. The 256 Binary cases include 64 on bit 2 and 192 on bit 3. Controls set the lower bound at all corners for 144 of 192 and 224 of 256 respectively. Raising the interval criterion to 100 ps leaves 48 Signed and 256 Binary cases. At 200 ps there are zero and 144. Counting duplicated vectors as independent trials would overstate the evidence. Even different vectors share a design.

Within each method compare the slower of its two copies. At typical the winner changes on exchange for 237 of 818 Signed/Direct cases and 248 of 818 Binary/Skew cases. Of these, 96 and 192 have a gap over 50 ps on both assignments. None tie. See [the complete counts](records/queries/summary.json) for all corners, local flips and selection loss.

## Predictions, selection and a new ambiguity

The forecast of no strict Binary/Skew passes survived this test. Both SDF policies abstain from declaring a strict pass. Their forced nominations matter too. For Binary/Skew the midpoint choice found the best strict margin of −52.207 ps, ahead of the endpoint and fixed hash draw choices by 75.691 and 133.694 ps in margin. For Signed/Direct the midpoint nomination missed the best margin by 41.431 ps. Eight cases tie for that best Binary/Skew score. The frozen ordering selects word 450 and bit 4. These observations concern one function whose control costs dominate. They do not establish transfer.

A [separate reader](independent.py) enumerates the cross-inequalities for all four faster checks, all four slower checks and both control ceilings at each corner. Its [retrospective choice](records/queries/independent.json) for the widest common interval is the same word and bit for both comparisons. At `A=61, Q=0 → 1 → 26`, bit 3, the typical joint intersection is 1,654.700 to 1,908.552 ps. All 16 path descriptions, including the settled side values, are identical for 48 input words. Those words include the earlier `A=205, Q=2` transaction and an eight-bit output change at `A=77, Q=114`. Other signals can still change differently. Only the original bit 1 was the confirmatory target for the earlier transaction.

## When delay endpoints miss

SDF endpoints are forecast inputs. The [same-command replay](records/queries/containment.json) found 422 of 1,572 primary and 334 of 1,710 exchanged setup requirements **above the upper SDF endpoint**. None fell below the lower endpoint. On slow lane 9 of the primary, the upper endpoint was 3,290 ps and OpenSTA returned 3,427.900 ps. Both constructions account for setup and 250 ps uncertainty. This is a comparison between timing estimates. Their clock, arc and interconnect calculations can differ. Across 3,272 directional tests the endpoint policy never exceeded the corresponding common or strict margin in this sample. That aggregate result provides no containment guarantee for an individual path.

All 192 Signed common passes occur among the 256 Binary passes. The best minimum control clearance in the respective passing sets is −756.168 ps and −542.727 ps. Even a zero-clearance requirement would veto every one of those cases. The distinct command counts measure the size of this search and the degree of repetition.

## Reproduce

The independent check needs only Python, [the locked table](records/support.json.gz), the earlier [outcome](records/outcome.json) and the [query records](records/queries). Files are selected by hash. For the complete computation, use Python 3.12 or newer in a full clone.

```sh
python3 asic/fourway/independent.py
python3 -m asic.fourway.support
python3 -m asic.fourway.findings
python3 -m unittest asic.fourway.test_findings
python3 -m asic.fourway.support --fetch
python3 -m asic.fourway.findings --fetch
python3 -m asic.fourway.containment --fetch
```

The compact reader accepts the archived exact-path labels. The final three commands reconstruct all support from the delivered circuits and recount the full raw timing reports and generated tests in the linked archives. With the public evidence objects available offline, replace `--fetch` with `--raw`. The last command directly reads the wire, pin, transition and period of every returned path, checks all 54 fault-control batches, compares the 21 and 24 earlier commands, and recomputes the SDF endpoints. The simulation and timing jobs are `feedback-set-primary` and `feedback-set-exchange`. An observed matching STA path is conditional on settled inputs. The setup equations include uncertainty and margin. They are not observed failure times.
