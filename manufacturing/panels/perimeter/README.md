# How much space can we leave at the edge of the original tile?

**285 nm was the largest setback in this search that reached 35% Metal2 coverage.** It left a surplus of just 2.167410 µm². The next tested position missed by 0.463590 µm². These are properties of particular rectangular fills on a fixed drawing. The search does not rule out another placement.

[Compare the two fills on 366 signals](loads.md) · [Search plan](plan.md) · [All 43 positions](records/summary.json) · [Endpoint rectangles](records/sweeps.json) · [Rule and device checks](records/checks.json) · [Linux build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49981897716) · [Raw extractions](https://github.com/nazeeh111/Silicon-Verdict/tree/83ce149a168951d29baa045891053e5a694c6f8c)

## Area

The layout is the original one-tile assignment, 202.080 by 154.980 µm. Its existing Metal2 covers 5,026.017600 µm². The threshold for the combined area is 10,961.425440 µm². We retained 1 to 5 µm sides, a 5 nm grid and at least 420 nm Euclidean separation from other islands and conductors in the tile. This interpretation of the minimum side remains conditional on foundry review. The setback is the distance to the tile boundary. It cannot describe the clearance to an unknown neighbor.

| Setback (nm) | Islands | Metal2 (µm²) | Coverage | Margin (µm²) |
|---:|---:|---:|---:|---:|
| 210 | 1,202 | 11,005.101225 | 35.139457% | +43.675785 |
| 280 | 1,200 | 10,966.224050 | 35.015322% | +4.798610 |
| **285** | **1,200** | **10,963.592850** | **35.006921%** | **+2.167410** |
| 290 | 1,200 | 10,960.961850 | 34.998520% | −0.463590 |
| 420 | 1,191 | 10,865.027925 | 34.692201% | −96.397515 |

Sixteen of 43 placements passed the area threshold. Two row sweeps produced the endpoint pools. Each individual update solves a row exactly with all other islands fixed. Exhaustive small cases checked the row update against 44,803 candidate rectangles over 200 layouts. The sequence of updates is heuristic. The final merge selects a maximum-weight independent set from two restricted pools at each setback. At 420 nm the sweep alone reached 10,864.906500 µm² and the merge added 0.121425 µm². The [earlier attempt](../pairing.md) reached 10,857.022200 µm². The merge improved the clipped pool at 25 of 43 positions. At the selected 285 nm position the clipped pool already attained the reported area.

## Physical design checks

Only the chosen diagnostic copy went through a new standalone KLayout 0.30.14 rule check with the [pinned 27a carrier PDK](../../../characterization/shuttle27/extraction.md). The comparison includes the main deck, antenna, density and CMOS5L maximal checks. The inventory contains 575 category instances and zero markers. The zero-marker report matches the previous clean control in every retained field except the layout hash. The bare reference has 579 category instances and four markers. The XML export includes the failing categories too, so comparing the count in the bare report as if it were a constant would reject the control. Tests change the rule inventory, runner, marker set, GDS identity and device outcomes independently.

The extracted device comparison matched the reference and rejected both a flip-flop substitution and a transistor-width error. The GDS copy has 1,200 added M2 rectangles, 775 M3, 389 M4 and 104 TM1. Removing the inserted records recovers the original GDS byte for byte. The stored layout hash is `cd5b0247e40b8abb733a128202b573366d5e0c83516e6ebf588837c0f8518aba`.

| Extraction | Capacitor rows | Positive | Zero |
|---|---:|---:|---:|
| Original | 213,302 | 114,909 | 98,393 |
| Selected filler purpose | 210,643 | 113,128 | 97,515 |
| Drawing-purpose control | 318,563 | 172,132 | 146,431 |

All three have 17,234 device calls. Counts and sums of printed capacitor rows are insufficient to infer a change in speed or energy. The drawing-purpose control only tests layer interpretation. No file replaces a submitted layout or a routed timing estimate.

## Reproduce

Use Python 3.12 or later and a C++17 compiler at the repository root. The first two commands check retained data. The last two independently repeat the small oracle, both endpoint sweeps, every merge and the SPICE census.

```sh
python3 -B -m unittest -v manufacturing.panels.perimeter.test_perimeter
python3 -B -m manufacturing.panels.perimeter.check
python3 -B -m manufacturing.panels.perimeter.tiny
python3 -B -m manufacturing.panels.perimeter.check --solve --fetch
```

Use `--raw` instead of `--fetch` with a local evidence checkout. Add `--out build/diagnostic.gds` to the check in a checkout with an existing `build` directory. The writer refuses to overwrite a file. To repeat KLayout and Magic from source, use the manual `process-perimeter` stage of [reproduce.yml](../../../.github/workflows/reproduce.yml) at the [recorded revision](https://github.com/nazeeh111/Silicon-Verdict/commit/c8e274aff29836f167793a9f80fe96da96e940f9). Preserve new results separately. [Intermediate records can vary](../../../characterization/shuttle27/extraction.md).

**Hold for integration.** This placement has neither a 420 nm border nor demonstrated compatibility with an actual assigned neighbor. Resolve minimum dimensions, density windows, integrated fill responsibility, post-fill extraction and timing with the shuttle before deciding whether any copy should be used. The original files, including their four density findings, are unchanged.
