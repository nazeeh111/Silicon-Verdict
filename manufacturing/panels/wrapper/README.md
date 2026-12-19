# A chip can clear the Metal2 reference while many footprints fall below it

**In the December 18 public 27a assembly, every fully contained 800 µm square stays between 25.349% and 69.700% coverage if the Metal2 mask changes over at most two one-tile areas.** The bound rounds outward. It covers arbitrary positions between samples. Six of 37 existing one-tile boxes were below 35%. They belong to a much larger layout.

This is a conditional result about one **external, in-progress layout**. Neither upstream chip contains Silicon Verdict. The positions below are occupied examples. These calculations grant no reservations, signoff, timing guarantees or permission to submit. Our [own standalone markers](../carrier/) remain open.

[Whole-die inputs](plan.md) · [First test](continuous.md) · [Replacement for the withheld calculation](enclosure.md) · [Local experiment](local.md) · [Results](records/) · [Standalone reader](reader.py)

## Three different scales

Use the nominal die rectangle, full 800 µm windows at a 400 µm pitch and all top-level user boxes exactly 202.08 × 154.98 µm. Both OAS files have one matching seal boundary and the same full extent. The material is the union of drawing and filler less slits. The measured slit area and overlap are zero on this layer.

| External geometry | Drawing | Added fill | Whole die | Sampled windows | Smallest window | Boxes below 35% |
|---|---:|---:|---:|---:|---:|---:|
| 26b release, SG13G2 | 9.703% | 32.913% | 42.615% | 88 | 25.343% | 50 / 84 |
| 27a example, CMOS5L | 2.417% | 42.126% | 44.542% | 130 | 38.826% | 6 / 37 |

All columns use the unrounded totals in [the census](records/totals.json). The first three are percentages of die area. The boxes are a separate spatial census. All 218 directly measured windows equal their four component areas. For 27a all 37 boxes match locations in the synthetic grid. The two processes and occupancy levels differ. These ratios cannot be used to infer a process improvement.

**An off-grid witness.** The 26b grid of 88 complete windows misses the rectangle starting at (700, 3,140) µm. Direct clipping gives 143,655.808800 µm² of Metal2, or 22.446220125%. The [published 26b release](https://github.com/TinyTapeout/tinytapeout-ihp-26b-foundry-submission/blob/7051f47c67e9f31c6e9412aa0c93537aace6b71d/release/v.1.0.0/ReleaseNote.md) reports a passing density check. Our continuous-position question applies common numerical references to historical data. The actual deck, process and sampling convention govern that release.

## How much can change on this 27a example?

The [first 27a calculation](records/27a/27a-map.json) is **withheld**. Among 254,790 cells of side 10 µm, eight rounded raster areas differed from polygon clipping. The largest unrounded mismatch was 0.5 nm². The net change was −6 nm². Seventy-seven of the large partitions intersected nonrectilinear geometry. The [prespecified rule](continuous.md) required exact agreement and rectilinearity. The corresponding 26b calculation passed those numerical checks.

We kept the original outcome and [registered a separate calculation](https://github.com/nazeeh111/Silicon-Verdict/blob/eeebefb043b93f1c0d95df84ac37d8161ce4af26/manufacturing/panels/wrapper/enclosure.md). Return to the original OAS. Remove every polygon with a diagonal before union or clipping. The remaining integer areas agree in every cell. The 361 distinct omissions together contribute at most 68,699.111850 µm², counting every shape at full area. The lower bound counts none of them. The upper bound adds all of them to every window, even far from their locations.

For a window origin moving within one 10 µm cell, a fixed interior square of side 790 µm remains inside every possible window. A square of side 810 µm contains all of them. The [summed-area calculation](sweep.py) and [independent rolling sums](reader.py) give the same extrema across 179,830 closed position cells and 180,688 lattice points in 27a. This also covers exact placement on a die boundary.

The minimum known interior has 224,871.051300 µm² of retained metal. The maximum exterior has 314,739.893925 µm². Changing the occupied set on any region of area $B$ changes the amount of metal inside **any** window by at most $B$. With $B=62,636.716800$ µm², the bounds on the complete 640,000 µm² windows are

$$
224871.051300-B \le A \le 314739.893925+68699.111850+B.
$$

This leaves 162,234.334500 to 446,075.722575 µm². On the entire die the corresponding range is 44.026% to 44.789%, also rounded outward. Neither comparison exercises the rest of the rule deck.

**Two is sharp for this arbitrary-area question.** [Direct clipping](records/local.json) verifies the rectangle beginning at (3,030, 2,690) µm. Even adding every omitted polygon touching that rectangle gives at most 231,854.485350 µm². An arbitrary removal of 71,854.485351 µm² inside this rectangle can reduce coverage strictly below 25%. Such a subset exists by moving a vertical cut through the material. The removed area fits within three footprints. The counterexample does not say that three actual projects would fail. It permits an arbitrary set change, including one which is not a viable circuit.

## Do the project shapes fit the budget in a local replacement?

We excluded the two fixed locations, ROM and factory test. [The reader](spots.py) considers the other 35 one-tile boxes. Their minimum separation of 15.36 µm allows independent 5 µm collars. For each box remove the owner's Metal2 drawing and intersecting filler, keep the background wiring unchanged, and introduce the corresponding transformed Metal2 for this project. These are in-memory set operations on one layer. No full design is modified for delivery.

| Original and exchanged shapes | Largest symmetric difference (µm²) | Largest conservative charge (µm²) |
|---|---:|---:|
| Bare and bare | 28,440.436675 | 43,455.315475 |
| Bare and 420 nm | 29,782.147100 | 49,446.251850 |
| 325 nm and bare | 29,743.305725 | 49,390.891075 |
| 325 nm and 420 nm | 30,458.465000 | 55,381.827450 |
| 420 nm and bare | 29,709.585050 | 49,312.674500 |
| 420 nm and 420 nm | 30,424.744325 | 55,303.610875 |

Each row covers all 1,190 ordered pairs of distinct positions. The two maxima can occur at different pairs. The conservative charge counts all old material in the box, all inserted shapes, and the full 3,670.600000 µm² collar. Even this charge fits the two-footprint budget in all 7,140 cases. None of the 175 single-site checks reported a Metal2 contact or fill proximity flag. All these cases share a layout. They are not independent experiments.

The substitution keeps other layers and the rest of the layout fixed. A real insertion can change placement, port connections, power, fill and signal routes elsewhere. Require actual integration, routing and extraction on the accepted files and measure the real changed area before applying this bound. **The carrier can still fail other checks.**

## Replay

The following commands use Python and the committed files. Run them from the repository root. Append `--raw --fetch` to the three module checks to retrieve and verify the seven archived reports. A standalone check needs only `reader.py` and its sibling `records` directory.

```sh
python3 -B -m manufacturing.panels.wrapper.recount
python3 -B -m manufacturing.panels.wrapper.sweep
python3 -B -m manufacturing.panels.wrapper.local
python3 -B manufacturing/panels/wrapper/reader.py
python3 -B -m unittest -v manufacturing.panels.wrapper.test_window
```

| Direct measurements | Public run | Recovered record |
|---|---|---|
| 26b coarse | [50514817792](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50514817792) | [26b](records/26b/26b.json) |
| 27a coarse | [50514827578](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50514827578) | [27a](records/27a/27a.json) |
| 26b fine | [50515864476](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50515864476) | [180,000 cells](records/26b/26b-map.json) |
| 27a fine, withheld | [50515818930](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50515818930) | [254,790 cells](records/27a/27a-map.json) |
| 27a separate bound | [50516657922](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50516657922) | [Enclosure](records/27a/enclosure.json) |
| 26b witnesses | [50518401715](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50518401715) | [Direct](records/26b/26b-direct.json) |
| 27a witnesses and positions | [50518396158](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50518396158) | [Direct](records/27a/27a-direct.json) |

Each adjacent `process-layout-*.json` receipt supplies the exact stage name for the manual clean-build workflow. The original 26b OAS is a pinned Git input. Tiny Tapeout marks the two upstream 27a inputs for expiry on March 18, 2027. Rebuilding from polygons thereafter requires matching originals from a permitted source. All seven derived records, the positional comparisons and their public digests remain independently replayable without those archives. A different assembly must get a fresh analysis.
