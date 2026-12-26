# Which branches can lose sites and still fit?

On the [26 December 2026 drawing](snapshot.json), a choice of four branch pairs lets all eight blocks fit after **any nine** of the 178 free physical sites are withdrawn. The earlier branch choices guarantee four. With ten losses the preferred branches can be blocked. This is a planning calculation. Nothing is assigned, purchased or submitted.

[Design question](plan.md) · [Public coordinates](free.csv) · [120 assignments](result.json) · [Second protocol](bench-plan.md) · [Selector menu](menu.json) · [Simulation records](receipts.json)

If the branch assignment can also change, [three alternatives](routes/) cover any fourteen withdrawals on this map. [Try a loss list](https://nazeeh111.github.io/Silicon-Verdict/fallback/) or [check the nine digital runs](routes/#digital-trials). The guarantee concerns available tile space. It requires fresh verification for each final address list.

## What is fixed before a withdrawal?

Each block and its reverse partner need reflected positions on opposite halves. Three pairs use one tile per block and one pair uses four tiles per block. Altogether this costs 14 tiles. A withdrawal removes a physical tile, even when it is only part of a larger footprint.

| Decision before the loss list arrives | All losses tolerated | First possible failure |
|---|---:|---:|
| All eight addresses fixed | 0 | 1 |
| [December 24](../relocation/) branches fixed, slots movable | 4 | 5 |
| Best four branch pairs fixed, slots movable | 9 | 10 |
| Ten specific disjoint panels to choose from | 9 | 10 |
| Branches and slots movable | 14 | 15 |

The old and new maps both show 178 tiles free, but 481 closed and 354 opened. Neither change affects a reflected opportunity. The [carrier comparison](snapshot.json) found one more upstream commit affecting project files only. We kept the design and tool versions of the [expanded panel](../inputs.json) fixed. These are conditional guarantees on the recorded map. They do not describe shuttle policy or the likelihood of a withdrawal.

## Why nine is sharp

Among the 120 assignments to distinct branch pairs, 96 have a blocking set of five sites and 24 need ten. In each assignment the square block pair is the limiting resource. The [independent checker](verify.py) compares a packing of disjoint opportunities with an equally sized blocking set for the square pair. It verifies that every singleton pair on the other branches can survive at least as many withdrawals. It counts 4,276,800 ordered panels from the free coordinates.

The preferred assignment is **420, 484, 544, 608, 800, 864, 674, 738**, listed in block order. It changes two branch pairs and four addresses, with twelve address-bit changes. These tie-breakers minimize edits. They have no calibrated timing or power interpretation.

A list of nine ready-made panels could lose one site on each. To survive nine arbitrary losses, a list of ten must have pairwise disjoint footprints. Otherwise one withdrawal can spoil two panels. The [ten examples](menu.json) occupy 140 distinct sites. Their square pairs use all 80 possible square sites on the selected branches. This rules out using 800 and 864 for the preferred singleton pair in a list of ten. The closest first entry swaps those two addresses to 801 and 865. **Eleven** is the minimum list size when retaining the preferred panel. The extra entry preserves the nine-loss guarantee.

## Replay the decision

Run from the repository root. The first two readers validate the proofs independently. The next two show the difference between finding a new assignment and choosing only from the prepared list. Pass the withdrawn tile addresses after `--lost`. Duplicates and sites outside the original free set are errors. A null choice means the specified policy has no survivor.

```sh
m=characterization.shuttle27.expanded.branches
python3 -B -m "$m.verify"
python3 -B -m "$m.menu_check"
python3 -B -m "$m.place" --branches best --lost 420
python3 -B -m "$m.menu" --include-preferred --lost 420
python3 -B -m "$m.records" --export build/branch-observations
python3 -B -m unittest "$m.test_records" "$m.test_menu" "$m.test_place"
```

Use a new export directory. On the pinned inputs the [official placement tool](assemble.py) generated all eleven configurations. The preferred one alone received the complete workload. A changed source revision, address, map or block requires checking the affected assignment, wiring and tests again before use.

## What the digital experiments establish

The [frozen prediction](https://github.com/nazeeh111/Silicon-Verdict/commit/333687fddea7c7e057eba1acd5a783f61c74c6ae) preceded the [Icarus runs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51909787936). The functional RTL, cell model and routed module netlists all passed the 1,024-selector census and seven negative controls per model. These included a request for 420 with a response from 421. Each of the three returned the same data as the earlier placement.

| Workload, per model | Trials | Returned bytes |
|---|---:|---:|
| Eight blocks, 48 cases per block | 384 | 23,808 |
| Six preload blocks, three protocols | 14,256 | 1,539,648 |

The first cell run stopped on a source download error. A retry on the same revision passed. The [transport change](https://github.com/nazeeh111/Silicon-Verdict/commit/6897bba9af815567cc1939e750dabefc09609b28) separately tests recovery via exact Git objects. The first [clean archive check](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51913873930) exposed a dependency on cached source templates. The [corrected check](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51914208796) compared all four ZIP digests and every placement file, observed byte, simulation log and test receipt. It also confirmed three empty compiler logs. The reader reconstructs the identical response streams from [bytes retained for earlier tests](../relocation/records.py), checks the new hashes and lengths, and decodes both workloads with separate [reference](../independent.py) and [preload](../relocation/scan.py) readers. It does not require GitHub to retain the original ZIPs.

To rebuild the official templates or run the simulations, use the pinned simulator from [the toolchain script](../../../../scripts/ci-toolchain.sh) and install the upstream Python requirements in a fresh environment. These commands read public sources and generate local files only.

```sh
python3 -B -m characterization.shuttle27.expanded.sources --fetch
python3 -m pip install -r build/tt560/sources/mux/py/requirements.txt
m=characterization.shuttle27.expanded.branches
python3 -B -m "$m.records" --native --rebuild --fetch
for model in ideal cells routed
do
    python3 -Bu -m "$m.trial" "$model" "build/branch-$model" --native --fetch
done
```

The [calculator scenario](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=14&pcbs=3) showed €1,120 for 14 tiles, €900 for three kits and €45 shipping. The €2,065 total is conditional on grouping and eligibility. See [costs and access](../../../access-and-cost.md). No physical performance, routing delay or fab clearance follows. Check the fresh map, vendor grouping, electrical and physical sign-off, actual quote and equipment access. Obtain authorization before ordering or submitting.
