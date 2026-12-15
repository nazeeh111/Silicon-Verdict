# Two comparisons in one 1×2 layout

**Simulation and implementation evidence. Fabrication on hold.** Two of eight lanes use each implementation. One stopped-clock protocol tests a byte multiplier with a programmable feedback mask and a linear filter with a stationary input. Both assignments fit the same 202.08 × 313.74 µm project outline. Replicating the assignment swap in hardware would require a second block. The trade is two implementation pairs with replicated controls per block, at the expense of a larger method panel.

[Question and predictions](plan.md) · [Inputs](inputs.json) · [All 120 comparisons](records/contrasts.csv) · [Independent count](records/replication.json) · [Pin guide](protocol.md) · [Density and extraction](../../manufacturing/panels/matched.md)

## What changed after integration?

The [prediction](https://github.com/nazeeh111/Silicon-Verdict/commit/8759e4541c54a701397d47515bc1e5d1b4c7ba6d) preceded the [locked implementation](https://github.com/nazeeh111/Silicon-Verdict/commit/58fcd076bcd1d8fc9c134e2aa707707d537f4837) and both new routes. It deliberately selected two examples from earlier designs. Each had one predicted winner for its slowest data endpoint and a different winner for an activatable, specified transition. We asked if **both orders would transfer** to another chip design.

| Family and placement | Methods in subtraction order | Worst endpoint Δ | Selected path Δ | Minimum selected margin | Both predicted signs retained |
|---|---|---:|---:|---:|---|
| Product, primary | Prefix − Wallace | −100.954 | +671.422 | 406.583 | Yes |
| Product, swapped | Prefix − Wallace | +62.230 | +522.523 | 305.130 | **No** |
| Filter, primary | Learned − Signed | +106.912 | −68.169 | 50.150 | Yes |
| Filter, swapped | Learned − Signed | +149.001 | −189.997 | 68.058 | Yes |

All columns of time are picoseconds. A negative Δ favors the first method. The first two differences subtract the periods of the slower copy of each method at the typical library point. For each lane the worst endpoint maximizes the requirement across its own data feedback, holding the sampling instruction. The specific path uses a matched transition, pin sequence and direction. The minimum selected margin looks across all three libraries and both local pairings, taking the smaller of the predicted lead and clearance over the control ceiling. The control ceiling includes the stationary-mask registers. The pass condition is strictly above 50 ps, a sensitivity test for opposing 25 ps perturbations.

* **One failed worst-endpoint forecast.** Prefix was expected to lead on both layouts. In the swapped layout the slower copies required 4,994.663 ps for Prefix and 4,932.433 ps for Wallace. Choosing Prefix there adds 62.230 ps under this endpoint objective. A single worst endpoint may not be reachable by one common stimulus. The product path on bit 9 instead favors Wallace throughout.
* **Two fragile filter successes.** The local pairing compares the first two lane indices with each other and the last two with each other. Under the fast library the primary filter exceeds 50 ps by just 150 fs. At typical conditions its slowest Learned copy needs 1,911.790 ps on the selected path, while the fastest Signed copy needs 1,905.619 ps. Changing the pairing reverses that comparison. Neither assignment clears the all-copy selected test for the filter. Both pass that stricter test for the product. None of the four worst-endpoint predictions meets the stricter all-copy criterion across libraries.
* **Reference draws.** Seven of eight product draws transferred all four chains in each assignment. Six filter draws did so in the primary assignment and seven in the swap. Of the eight draws in each group, 1, 5, 1 and 1 respectively cleared the paired threshold in a common direction across libraries, in table order. There are five incomplete assignment-by-family draws and 15 unresolved library rows. The same draws run on both layouts. They do not estimate a success rate for generated designs.

### Pairing and dependency checks

The [post-study calculation](records/windows.json) separates directional agreement from the 50 ps screens. The table's final column tests the typical worst sign and all three selected signs. Requiring the paired screen on **both** comparisons leaves the two primary-layout results. For example, on the swapped filter at typical conditions, the worst endpoint favors Signed by 149.001 ps across the slower copies, while the second local pair favors Learned by 180.668 ps. Requiring all copy combinations on both comparisons leaves zero successes.

The minimum selected margins across all combinations are 399.179 and 305.130 ps for the products, then −6.171 and 15.645 ps for the filters. At an independent perturbation radius of 25.075 ps the primary filter would already fail the strict paired test. This is sensitivity to the assumed radius. The timing tools do not establish the numerical accuracy of a 0.150 ps excess.

The reference indices in the records start at zero. Only `draw4` passed for the primary product. The swapped product passed `draw1`, `draw3`, `draw5`, `draw6` and `draw7`. No product reference passed both. The only filter pass in each is `draw0`, which shares the target's launch and capture bit and the ordered pins of both Learned lanes in each layout. The Signed sequences differ. A repeated chain is weak evidence for transfer to new paths.

The registered ceiling includes held endpoints 96–123 with a timed path. Mask self-feedback sets the maximum in all six conditions. Counting just endpoints 112–123 instead leaves the four selected results unchanged and increases the reference counts to 1, 6, 2 and 2 in table order. We keep the original ceiling.

The three corners use cell libraries with nominal extracted wires. The assignment swap changes synthesis, placement, wiring and clock paths jointly. It cannot isolate location effects. There is no independent die, power or process observation here. Prefix was proposed in a model-assisted design session. Wallace comes from a published generator. Learned uses a previously trained compiler. Signed is conventional. Neither the pair selection nor the number of independent circuits supports a model-family comparison.

## A reproducible electrical question

Preload product word 44,474, XOR mask 53,257, filter state 110 and input 248. With all four methods enabled, the first edge produces 44,475 and 46. The next produces 44,630 and 238. The product launch changes only bit 0 and the filter launch only bit 6. Check bit 9 of every product result and bit 6 of every filter result, plus **all** remaining state, mask, count and reference bytes. The control byte toggles its high bit even with all methods disabled. The two differential questions share one launch sequence, clock and power environment. Two observations from one burst are dependent.

**Use separate period sweeps for the two questions.** In every assignment and library the shortest selected product requirement exceeds the longest selected filter requirement by 139.607–383.684 ps. For a given pair, a separator in the setup model must exceed the faster requirement and the control ceiling, each plus 25 ps, and be below the slower requirement minus 25 ps. None of the four possible combinations of one local pair per function overlaps in any of the six conditions. Even the unperturbed windows are disjoint. An empty window supplies no suitable joint setting. A nonempty interval cannot guarantee an observed error. Other bits and the actual pulse delivery may fail first. Record all bytes for both families, including failures in the other family.

The table uses the [primary simulation](records/mixed/result.json) and [swapped simulation](records/swapped/result.json). At each assignment 69 of 72 candidate lane transitions have one stable-side chain. All 207 corresponding library queries returned the exact requested sequence. The gate simulations checked 5,246 and 5,204 internal pin observations. A single corrupted pin had to fail. Pin checks use settled logic and exclude glitches, electrical aperture and clock delivery. Interpret [carrier experiments](../../characterization/carrier/) only for their own designs.

## What passed, and what blocks release?

| Check | Primary | Swapped |
|---|---:|---:|
| Logic cells | 3,061 | 3,067 |
| Signal routing length, µm | 88,146 | 88,077 |
| Utilization | 60.43% | 61.97% |
| Reported setup slack at 20 ns, ns | 8.849911 | 8.524184 |
| Reported hold slack, ns | 0.132864 | 0.139753 |
| Transistors including multiplicity | 26,064 | 25,854 |
| Standalone original density markers | 4 | 4 |
| Separate diagnostic stream markers | 0 | 0 |

[Original build](records/launch/mixed-report.json) · [Swapped build](records/launch/swapped-report.json) · [Repeated build](records/launch/mixed-comparison.json) · [Original checks](silicon-checks/mixed/) · [Swapped checks](silicon-checks/swapped/)

The repeat reproduced 80 of 96 files byte for byte. The GDS and SPEF match under the recorded normalization. The [repeat ledger](records/launch/mixed-comparison.json) lists the other differences. The production workflow's block precheck and abstract standard-cell LVS passed for these inputs. Independent hierarchical device comparisons also matched, rejecting both altered schematics per layout. Standalone density checks flag M2, M3, M4 and TM1 on both originals. The diagnostic copies clear this standalone deck using the less restrictive M2 policy. The [extraction experiment](../../manufacturing/panels/extraction.md) shows a response to the changed metal. No modified stream inherits a source forecast or a release decision.

Submission requires integrator agreement on fill, the final carrier and die, matched extraction and timing, pulse delivery, independent electrical and readiness checks, and explicit approval. The cost and access assumptions in the [shuttle survey](../../characterization/access-and-cost.md) need a live quote before any expenditure.

## What was actually placed?

[Primary map](../../paper/mixed-cells.png) · [Swapped map](../../paper/swapped-cells.png) · [Explore individual paths](https://nazeeh111.github.io/Silicon-Verdict/lab/#view=layout&case=target)

Each map uses the original placement coordinates over the same 202.08 by 313.74 µm region. Blue marks Prefix, orange Wallace, teal Learned and purple Signed. Gray covers the remaining logic, including shared controls. Dark edges mark registers. Decoupling cells and fillers enter the bounds and overlap tests and are hidden in the drawing. Cell colors follow the netlist, independent of physical position. The cell maps omit conductors and power geometry.

Run `python3 -m asic.mixed.floorplan` to rebuild both maps from the checked-in DEF, netlist, functional Verilog port definitions and pinned standard-cell widths. Add `--raw` with a local project library or `--fetch` to compare against the original LEF and three Liberty views. The [primary](records/mixed/placement.json) and [swapped](records/swapped/placement.json) records contain rows of `[x, y, width, method, lane, register]` in nanometres, with row height 3,780 nm. Paths index these rows in traversal order, including a repeated endpoint on a self-loop. Null paths remain unresolved. Each panel is a separate layout of the test macro.

## Reproduce

From the repository root, use Python 3.12. The first four commands verify the records locally. The recount uses only the standard library and starts from the per-endpoint slacks and the individual conditioned replies.

```sh
python3 -m asic.mixed.recount
python3 -m asic.mixed.windows
python3 -m asic.mixed.checks
python3 -m unittest asic.mixed.test_design asic.mixed.test_recount asic.mixed.test_local -v
python3 -m unittest firmware.test_mixed -v
```

The proof packets include gates, query scripts and logs. Each mapped and each routed layout has 70 successful SAT obligations and 11 counterexamples to intentional faults. For each multiplier, 16 mutually exclusive values of four previous-state bits exhaust the domain. Inputs, reset and all other state bits remain arbitrary. A supplemental local proof without partitioning timed out on the fourth multiplier. The [primary](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49446689541) and [swapped](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49446764553) Linux repeats each proved all ten unrestricted claims and rejected all 11 faults on the mapped netlist. Each also exercised the source with all 65,536 starting words in a deterministic sweep and 592 directed trials. The sweep varies several operands together. SAT provides the separate all-state guarantee under the binary functional model.

Fetch the exact published evidence trees for a fresh audit. Retain the generated paths and run from a clean checkout. For an existing cache, use `--raw` in the checks command. A full replay needs substantially more disk and computation than the local transcript check.

```sh
python3 -m asic.mixed.checks --fetch
python3 -m asic.mixed.delivery mixed --compare --fetch
python3 -m manufacturing.panels.check --matched --fetch
```

To rerun the unrestricted SAT and bus sweep from source with the project toolchain, run `python3 -m asic.mixed.whole mixed --fetch` or substitute `swapped` in a separate clean checkout. The output directory is created exclusively. For gate-level probes use the `feedback-mixed` and `feedback-swapped` stages of the [clean build workflow](../../.github/workflows/reproduce.yml). These stages simulate the exact delivered netlists. They have no submission step.
