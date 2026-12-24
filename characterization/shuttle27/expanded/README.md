# Eight carry blocks on the expanded IHP 27a grid

**The larger drawing makes the paired 2×2 experiment geometrically possible. Fabrication remains on hold.** We tested one synthetic arrangement of six single-tile blocks and two square blocks. All three functional models returned the same 23,808 bytes each. This result says which circuits the selector can address and what they return after settling. It gives no wafer measurement, assignment, electrical signoff or approval.

[Explore the placements and read the simulated pins](https://nazeeh111.github.io/Silicon-Verdict/shuttle/) · [Offline HTML](../../../docs/shuttle/index.html) · [Grid data](screen.json) · [Eight-block plan](panel-plan.md) · [Netlist identities](evidence/assembly.json) · [Raw responses](evidence/) · [Linux runs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50680051133) · [Independent checker](independent.py)

**What the scans can miss.** The 48 trials check the final state after capture. A [separate registered experiment](writes/) reproduced a silent private-address swap at 355 in all three representations. A minimum of 192 additional reads closes the specified destination-set gap for the fixed program. The original receipts bind a shared inventory and declared model to each job. The [new receipts](writes/records/) also identify the ordered inputs, compile flags and executable used by each run.

**Can we avoid extra reads?** [Changing 20 private addresses](ordering/) closes the same modeled gaps, with new arithmetic inputs. Two separate 1×2 blocks also ran behind the expanded selector. Both the old and new orders provided complete destination coverage on that smaller purchase option.

**Placement update, December 24.** The [new map and site-loss certificates](relocation/) show that selector 417 is no longer available. The historical simulation below and its raw data stay pinned to the December 20 configuration. For planning, use the current candidate pair 420 and 484, then repeat the checks on the latest map and assigned netlists.

## What fits

At 18:58 UTC on December 20, 2026, the [public display](https://app.tinytapeout.com/shuttles/ttihp27a) showed 186 of 560 free, 374 allocated, 85 subsidized boards available and 11 analog positions available. The [earlier drawing](../space/) had just fourteen free tiles on one row. The [carrier change](https://github.com/TinyTapeout/tinytapeout-ihp-27a/commit/73ee85b216df5b258818d6c47f979b5ff3204c77) replaced the old configuration. Its ordinary block pitch is still 217.44 μm. The 20 × 28 drawn positions contain 480 digital addresses and other positions with no digital branch. Availability and addressability are separate tests.

We preserved only the [outlines and availability marks](map.csv) and the two public control locations. The markers determine the row direction. All reserved cells remain unavailable. We compared 11,200 decisions with the pinned placer and four outline dimensions with the published sizes. See the [rule](question.md), [61 source hashes](inputs.json), [anchor list](anchors.csv) and [upstream checks](native.py).

| Size | Selectable anchors | Distinct free footprints | Disjoint pairs on different branches | Reflected footprint pairs |
|---|---:|---:|---:|---:|
| 1 × 1 | 186 | 186 | 15,525 | 86 |
| 1 × 2 | 150 | 75 | 2,775 | 35 |
| 2 × 2 | 134 | 67 | 2,152 | 31 |
| 2 × 1 (geometry only, missing digital template) | 166 | 166 | 12,357 | 76 |

A tall footprint can be anchored at opposite ends. Count it once when asking how much physical space is free. A reflected pair uses the same block index on opposite sides. Requiring all six single-tile blocks to have distinct branches gives 49,100 choices of three reflected pairs. With two more branches and disjoint area for a reflected pair of square blocks, there are 1,083,640 choices of anchors. These are counts of options in a dated drawing. The configurations have no assigned probabilities.

## What the money could buy

The [calculator observations](page.json) use the academic or industry rate and three kits with €45 shipping. Each displayed project area uses €80 per tile. The estimates assume that all experiment blocks share a purchase and are accessible on the same chips. Those assumptions need organizer confirmation. One kit per board does not establish the number of independent dies or lots.

| Experiment | Total tiles | Conditional cost | What it can test |
|---|---:|---:|---|
| One pair of single-tile designs | 2 | €1,105 | One chosen two-method contrast in both orders |
| Two [four-lane strips](../../../asic/carryspan/) | 4 | €1,265 | Four methods under two assignments without within-block repeats |
| [Six small blocks](../../../asic/carrytile/) | 6 | €1,425 | Every pair among Direct, Neural and Skip 8 in both orders |
| Two [repeated-lane blocks](../../../asic/carryjoint/) | 8 | €1,585 | Four methods, two copies of each, both assignments |
| All eight blocks in this mock-up | 14 | €2,065 extrapolated | Compare three methods across both contexts and retain the fourth on the squares |

For a four-method ranking across two assignments, first check the two strips. They save €320 against two repeated-lane blocks at the displayed rates. For a question about duplicates within a block, only the square pair in the table has both repeats and a reversed assignment. The 14-tile total is an extrapolation. None is a quote. The [two-strip simulation](ordering/strips.json) checked the carrier at selectors 289 and 353. Both the strip and the eight-block experiment still need physical integration and signoff. Consult the [procurement and equipment checks](../../access-and-cost.md) before a decision.

## What ran

We selected the first combined example from the deterministic search. The paired addresses were 417 and 481 for Direct versus Neural, 544 and 608 for Neural versus Skip 8, 672 and 736 for Direct versus Skip 8, and 291 and 355 for all four methods with repeats. Every assignment uses the opposite order in its partner. The full [assembly record](evidence/assembly.json) identifies the exact gate revision and lane order. The fixture contains the system ROM with a test pattern, the factory loopback and the eight blocks. All unrelated slots are vacant in simulation.

The [frozen challenge](https://github.com/nazeeh111/Silicon-Verdict/commit/641ab7ade2906e8820ee72bf6f074591a7012f5e) follows earlier geometry and standalone tests. The [integration source](https://github.com/nazeeh111/Silicon-Verdict/commit/7cab036ff0701165963489bdd0b5c1b16947a5cf) checks a collapsed delay line, functional library cells and routed gate models, each behind the digital carrier. The Linux jobs reproduced both upstream generator outputs token for token with ordered lines. This is one shared stimulus and the same simulator version across representations.

| Per model | Result |
|---|---:|
| Selector settings including wrap | 1,024 tested, 480 active and 544 inactive |
| ROM and loopback | 256 reads each |
| Independent reset trials | 48 per block, 384 total |
| External clock pulses during trials | 5,376 |
| Status guard reads | 1,152 |
| Stopped byte reads | 23,808 in two scans per trial |
| Planted failures | 4 of 4 rejected at the intended point |

The checker reads every lane as a 32-bit word and uses a separate bit-by-bit carry recurrence. Per model there are 224 arithmetic updates, 224 bypasses and 896 holds. These are correlated checks across 28 lanes. Treating the three implementations as independent chips would be invalid. The wrong selector landed on 418 instead of 417. The short capture returned D2 instead of D4. The extra pulse changed the count to one. The first expected byte changed from CB to CA in the one-bit control. Read the [complete control logs](evidence/routed/) and [indexed hashes](evidence/index.json).

## Reproduce

Use Python 3.12 from the repository root. The standalone reader imports only the standard library and takes an optional path to a fresh readout.

```sh
d=characterization/shuttle27/expanded
p=characterization.shuttle27.expanded
python3 -B "$d/independent.py" "$d/evidence/routed/observed.bin"
python3 -B -m "$p.layout"
python3 -B -m "$p.checker"
python3 -B -m "$p.export"
node test/shuttle.cjs
python3 -B -m unittest -v "$p.test_expanded"
# Optional public job comparison with an authenticated GitHub CLI
python3 -B -m "$p.checker" --fetch
```

For a full run use Git, curl, Icarus from the [pinned CI toolchain](../../../scripts/ci-toolchain.sh) and a clean Python environment. The first download checks the public files. The simulation retrieves each pinned netlist from the repository's evidence commits. It verifies its original build manifest, reversibly renames modules and keeps all restored dependencies under the ignored build directory. Choose a new result folder on each run.

```sh
p=characterization.shuttle27.expanded
python3 -B -m "$p.sources" --fetch
python3 -m pip install -r build/tt560/sources/mux/py/requirements.txt
python3 -B -m "$p.native"
for model in ideal cells routed; do
  out="build/tt560/test/$model"
  python3 -Bu -m "$p.simulation" "$model" "$out" --fetch --native
  python3 -B -m "$p.checker" --compare "$model" "$out"
done
```

A local simulation can omit `--native` to use the locked template expansion. The checker requires the archived jobs to have run both native generators. The existing [manual workflow](../../../.github/workflows/carrier27.yml) accepts `plan=expanded`. A new simulator, map, carrier or design revision needs a separate comparison. Preserve failures and inconclusive runs.

## What still blocks a chip

Functional waits have no timing interpretation. No macro in this exercise has been assigned to the carrier. Obtain organizer confirmation of actual locations, tile support, billing and common-die access. Use the actual power networks, neighbor geometry, clock path, process kit, fill and final extraction. Resolve density and other signoff findings on each exact drawing, rerun DRC, LVS, minimum and maximum timing and confirm calibration and board access. Freeze the predictions for the final files before measurement. Human approval remains required before any spending or submission.
