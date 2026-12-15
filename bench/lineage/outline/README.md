# A price and dimensions are insufficient to specify a digital layout

[Experiment before routing](plan.md) · [Exact assignments](probes.json) · [Full digital template directory](templates.json)

The [two-tile reference](../monitor/later/run.json) is the later Johnson vehicle. The [first alternative build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49291029595/job/151658227024) regenerated the practice circuit but stopped during configuration. LibreLane could not load `tt_block_2x1_pgvdd.def`. The five shapes in the experiment all have listed dimensions. Only **1×2 and 2×2** have the corresponding digital floorplan.

## The independent check

We fetched the exact [support tools](https://github.com/TinyTapeout/tt-support-tools/tree/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd). The pinned commit was also the repository's main tip at inspection on December 14, 2026. The [area and template settings](https://github.com/TinyTapeout/tt-support-tools/blob/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/librelane_utils.py#L18-L28) are separate. The [IHP CMOS5L class](https://github.com/TinyTapeout/tt-support-tools/blob/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech.py#L164-L238) inherits the `pgvdd` suffix. Unlike the generic size list, the [process directory](https://github.com/TinyTapeout/tt-support-tools/tree/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech/ihp-sg13cmos5l/def) identifies the required files. Proprietary alternatives, later template revisions and other integration routes remain outside this screen.

| Tiles | Width × height in µm | Academic budget for three kits | Required digital input |
|---|---|---:|---|
| 1×2 | 202.08 × 313.74 | €1,105 | Present, original reference |
| 2×1 | 419.52 × 154.98 | €1,105 | Missing |
| 3×1 | 636.96 × 154.98 | €1,185 | Missing |
| 2×2 | 419.52 × 313.74 | €1,265 | Present |
| 4×1 | 854.40 × 154.98 | €1,265 | Missing |

The [calculator snapshot](plan.md#calculator-snapshot) is a planning example. A missing template is an unavailable input under the locked flow. We preserve these attempts and give them zero usable comparisons while withholding any area, timing or yield inference about a circuit that never reached placement. Substituting a pin layout from another process would change the experiment. The separate measurement and device checks target the one new supported geometry. They cannot authorize fabrication.

## Reproduce

Run from the repository root. The offline commands verify the locked inputs, the complete directory tree object and the relation between the registered tests and archive coverage. The last command retrieves the pinned tools into a disposable project directory. It reads the files as data, recreates the tree identifier and verifies the two template extents, database units, pin counts and lookup rules.

```sh
python3 -m bench.lineage.outline.stage --verify
python3 -m bench.lineage.outline.templates
python3 -m unittest bench.lineage.outline.test_stage -v
python3 -m bench.lineage.outline.templates --fetch
```

## What transferred to four tiles?

The [new layout](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49291039758) implements the same two functions. Both [3×1](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49291035080) and [4×1](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49291044606) stopped during the macro build. The template check is independent of the exact error printed in each workflow. We tested both supported shapes with [24 fixed choices](https://github.com/nazeeh111/Silicon-Verdict/commit/ae01dcae76ed78c7f6b458b002535cdb3ce79b61) covering four design comparisons. Charge each method one trial per comparison, including repeated stimuli. Use a joint open interval in both timing models at all three corners. The figures below use the stored-value criterion, a ±25 ps perturbation and zero extra data reserve.

| Choice | 1×2 out of four | 2×2 out of four |
|---|---:|---:|
| Original common | 0 | 0 |
| Matched copies | 0 | 0 |
| Ignore controls in selection | 1 | 0 |
| Uniform | 0 | 0 |
| Active controls, guarded | 0 | 1 |
| Stored value | 2 | 1 |

The primary rate falls from two eligible inputs per €1,105 to one per €1,265. The 1×2 fails the conservative M2 bound. Only the 2×2 supplies both a pre-fill candidate and a separate construction at the conservative spacing. At 250 ps reserve on each side neither layout has a candidate. Every rate is conditional on software tests. No device yield is known.

Both 2×2 successes test **the same subtraction contrast against Prefix**. With A = 128 and B changing from 0 to 4, the stored-value choice predicts new bit 7 in Prefix only. The open ranges in ps are (1082, 1086), (1622, 1653) and (2548, 2649) from fast to slow. At the fast midpoint an additional 2 ps error is already too large. The other choice, with A = 0 and B changing from 0 to 2, gives widths of 59.487, 123.658 and 210.363 ps. The [full table](result.json) retains every alternative, control, price and failure.

The [timing job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49388904805) covers the 400-register state, 4,800 endpoint checks and 816 observed byte values. A separate pass verified ordered pins and transitions for all 537 paired requests with 690 distinct signed queries. The [device comparison](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49388910402) reconciled 41,706 placed calls and localized both schematic faults. The bare stream had four density markers. Inserting 5,974 shapes on a diagnostic copy cleared those markers while preserving the device comparison. M2, M3, M4 and TM1 coverage reached 37.00229%, 37.00084%, 37.00836% and 32.04364%.

## Does the filler change extraction?

[Protocol](capacitance.md) · [First extraction](https://github.com/nazeeh111/Silicon-Verdict/tree/f6726d0e67f243a115afdf748662456601681dab/audit) · [Second extraction](https://github.com/nazeeh111/Silicon-Verdict/tree/2322d61630b60b4dd8af2ad463a3c10955324a95/audit) · [First report](capacitance/first-response.json) · [Repeat](capacitance/repeat-response.json)

Both fresh jobs emitted identical capacitor rows, including multiplicities, suffixes and instance names. The counts of intermediate EXT capacitor entries differed by −5, −8 and +15 in the order below. Both runs reported the same diagnostics, including decoupling-cell warnings and a CIF unit rescaling. Each SPICE output has 54,278 subcircuit calls. This count uses a different hierarchy from the device comparison. The filler view has 5,974 zero self terms on filler nodes. That fact alone does not imply that coupling is unchanged.

| View | Printed rows | Printed zeros | Sum of printed values (fF) | Bare rows lost | Rows gained |
|---|---:|---:|---:|---:|---:|
| Bare | 349,084 | 160,103 | 35,957.05812 | 0 | 0 |
| Filler datatype 22 | 347,663 | 159,415 | 35,852.77437 | 33,382 | 31,961 |
| Drawing control 0 | 510,689 | 214,528 | 53,078.54909 | 58,480 | 220,085 |

The last two columns compare ordered terminal rows after removing only the instance name. Comparing just value tokens with multiplicities drops 13,259 and gains 11,838 with filler. Thus relabeling alone cannot explain this difference. The printed sums change by −0.2900% and +47.6165%. They depend on intermediate nodes and series or parallel representation. They supply no timing, power or even loaded terminal estimate. Full extraction on the intended geometry, integrated rule checks and held-command timing are still required. **HOLD** applies to every shape.

## Comparing the resistance options

The [four-setting OpenRCX comparison](response/) recovers the original network using the LEF resistance option. It retains all 5,974 new fill rectangles but cannot distinguish the bare and filled networks. The discrepancy with Magic remains unresolved.

## Reconstruct the four-tile evidence

The first two commands use local records. Replace each with its --fetch form for a full replay from the pinned public evidence. After retrieval, --raw repeats the full check without a network. The kit retains the original workflow ZIP, the 96 layout files, 30 timing files and seven device reports, the frozen probes, the source, the checker and the test firmware. It recomputes the diagnostic stream in memory. The original remains unchanged.

~~~sh
python3 -m bench.lineage.outline.check
python3 -m bench.lineage.outline.audit
python3 -m bench.lineage.outline.check --fetch
python3 -m bench.lineage.outline.audit --fetch
python3 -m bench.lineage.outline.package --out build/outline-review
python3 -m bench.lineage.outline.package --check build/outline-review/silicon-verdict-outline-review.zip
unzip -q build/outline-review/silicon-verdict-outline-review.zip -d build/outline-rehearsal
cd build/outline-rehearsal
python3 verify.py --recover reports
make -C source/test
cd source
python3 -m bench.rtl
python3 trials.py
~~~

A successful simulation produces 16,717 RTL checks, then 272 firmware trials with 14,688 byte reads. The last command tests all 24 frozen selections with a further 1,296 reads and 504 decoder checks. The deliberate readout changes are software controls. No hardware was attached. Run verify.py with --gate to require a nonzero exit (2) while release is held.

## What a second build reproduced

The [repeat plan](rebuild.md) preceded a fresh [2×2 build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49406581952) of the [original experiment](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49291039758). Both builds passed the ten scoped prechecks and 16,717 gate checks each. The [file-by-file audit](records/2x2/rebuild.json) found **80 of 96 files byte-identical**. The remaining sixteen agreed after the existing metadata comparison. All 14 generated project file checks match. The OASIS, DEF, LEF, gate netlist and timing reports agree byte for byte. The nominal SPEF differs only by its date. The GDS comparison disregards 42 date records, without sorting cells, shapes or wires.

The workflow ZIPs differ. In addition to the four metadata changes under `tt_submission/`, the later ZIP includes ten new documentation files and five changed ones. Both unmodified archives are pinned. Repeating the same 5,974-rectangle insertion on the two original streams in memory gives the same date-normalized output. Removing the insertion restores each input exactly. Neither archive contains this proposed change. The repeat supplies no new timing after fill, carrier checks, independent laboratory measurements or manufacturing permission.

Use a full Git checkout with the original and repeat revisions. The first two commands work offline using the audit. The third fetches all four archive commits and repeats the byte comparison, project reconstruction and reversible insertion. Use `--raw` instead of `--fetch` if those objects are present.

```sh
python3 -m bench.lineage.outline.rebuild
python3 -m unittest bench.lineage.outline.test_rebuild -v
python3 -m bench.lineage.outline.rebuild --fetch
```

## At the signal pins

[The terminal analysis](ports/) holds the other ports and rails at zero and lets each internal node have zero incremental charge. Compared with the bare capacitor model the diagnostic filler lowers the clock value by 0.160 fF. One data input moves in the opposite direction. A second calculation fixes all internal voltages. Integer certificates bound numerical error for the exported capacitances. No manufacturing clearance or post-fill timing is implied.
