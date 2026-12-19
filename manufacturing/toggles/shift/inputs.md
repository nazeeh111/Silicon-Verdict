# Input checks on the two mixed circuits

[Forecast](plan.md) · [Pre-extraction commit](https://github.com/nazeeh111/Silicon-Verdict/commit/f9489bbb8d22273570083430847632a6287f3f14) · [Geometry register](layouts.json) · [Pin census](../records/gate-replay.json)

Each test pair comes from the same submitted-format design with separately generated filler at two offsets. Move every Metal2 filler rectangle five nanometres west or east, preserve all other geometry and hold the logic fixed. Removing the added records must recover the original GDS bytes. A second rectangle sweep checks the 420 nm spacing and the KLayout reader compares positions and union areas. The drawn and filled area of each layer was identical across a pair.

| Assignment | M2 rectangles | M2 union (µm²) | Mapped device nodes | MOS fingers | Printed capacitors west / east |
|---|---:|---:|---:|---:|---:|
| [Mixed](mixed/report.json) | 1,642 | 23,461.723800 | 11,581 | 29,672 | 283,323 / 283,386 |
| [Swapped](swapped/report.json) | 1,531 | 23,459.351250 | 11,573 | 30,330 | 286,045 / 286,058 |

All four copies satisfy the registered isolated check. Each full block deck gave zero markers, each reference LVS matched, and all eight intentional faults failed the comparison. These outcomes address only the isolated test, with a **1 µm Metal2 minimum** and no actual neighbors. The carrier owner has not accepted this fill policy. The rule checks, placement constraints and local fixed boundary differ from those of an assembled die. The original design remains **HOLD**.

## Verification and failed attempts

The [primary](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50515091977) and [swapped](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50515098017) public Linux jobs ran the pinned 27a KLayout 0.30.14 decks, the independent coordinate reader, and Magic 8.3.715. [Primary SPICE](https://github.com/nazeeh111/Silicon-Verdict/tree/f53d709d98c4689c1e6fceb1f7d19d8db1e0067a/audit/carrier27/shift/reports) and [swapped SPICE](https://github.com/nazeeh111/Silicon-Verdict/tree/a03652e5b20938e755eda28fa0cf270efeb92dd4/audit/carrier27/shift/reports) are archived as compressed text. The checks retain diagnostics, including the database-unit rescaling warning, the decap import warnings and the Tcl file-descriptor warning. The exported networks are conditional model inputs. A graph match cannot validate absolute capacitances, energy, timing or carrier suitability.

A local KLayout import stalled and the package index was unavailable. The complete deck results come from the above clean Linux jobs. The local binary stream parser checked every coordinate change. During development, the first loader incorrectly expected the GDS inside a signoff report archive. It now obtains the logical netlist and GDS from the original submission ZIP, the placed netlist from the signoff object, and checks all three against the same manifest. The subdirectory name in that ZIP is an archive convention. No project has been sent for fabrication.

The [four gate jobs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50516015448) simulated all 65,536 words in each layout, using two settled snapshots and rejecting a planted bad bit. The mixed and swapped panels exercised 2,277 and 2,261 changing signals. The eight data lanes have 96 data bits in each state. The separate one-tile experiments monitored 909 and 885 changing signals. Across all four, 829,947,904 simulated pin bits and 9,568,256 bus reads were checked. A second local reconstruction transposed the Boolean truth columns and reproduced each complete simulator output digest. No data were read from a physical board. An additional Mac gate attempt on the one-tile exchange hit its 90-minute time limit. The partial output was discarded from the evidence. A fresh uninterrupted Mac replay of the exchange completed all 65,536 inputs on December 19. Its 115,998,720 simulated pin states gave SHA-256 `9a7607137b2611287cbe6789d844a1358a98cc75893c807d72d69be452ddd049` on the ordered bit stream. The primary Mac replay checked 119,144,448 pin states. Both records matched the corresponding [Linux controls](../records/gate-replay.json), including the planted read error.

## Replay

Use Python 3.12 or newer. Run these commands at the project root. The geometry step also supports a new directory via --out for writing the actual diagnostic GDS streams. Rebuilding from raw SPICE fetches two published data commits and the hash-checked Liberty and transistor libraries when missing. All comparisons are offline once those are available.

~~~sh
python3 -B -m manufacturing.toggles.shift.geometry
python3 -B -m manufacturing.toggles.shift.gateproof --fetch
for mode in mixed swapped; do
  python3 -B -m manufacturing.toggles.shift.receipt "$mode"
  python3 -Bu -m manufacturing.toggles.shift.receipt "$mode" --fetch --build "build/review/$mode.json.gz"
done
~~~

The actual gate replay additionally needs the pinned OSS CAD Suite. It writes about 300 MB per mixed design. For the isolated rule checks, the repository's existing manual clean build takes stage process-shift and panel mixed or swapped. It installs the pinned open tools and PDKs and writes engineering reports only.
