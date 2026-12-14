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
