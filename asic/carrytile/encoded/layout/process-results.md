# Four of six fill candidates clear the standalone checks

The six original layouts passed their [macro prechecks](README.md). All six had four density markers under the separately specified [27a procedure](process.md). Changing the deck and the scope of a check can change its answer.

With the first detached fill selection, **four** layouts cleared the standalone rule and device checks. The two remaining layouts each had one Metal2 marker. A complete width-eight or width-32 pair cannot be cleared by this evidence. No integrated layout, timing after fill, manufactured chip or authorization follows.

## First outcomes

All margins are total Metal2 area minus 10,961.425440 µm², exactly 35% of a 202.080 by 154.980 µm tile. The marker column concerns the fill candidate. The last three numeric columns are signed sums of the individual capacitors in the three separate Magic SPICE extractions. A femtofarad (fF) is one quadrillionth of a farad.

| First lane | Bits | M2 islands | Margin (µm²) | Markers | Bare (fF) | Fill (fF) | Drawing (fF) | Run |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 0 | 1198 | +74.909610 | 0 | 17888.28844 | 17819.20465 | 22089.77889 | [52409688721](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52409688721) |
| Direct | 8 | 1154 | +1.103260 | 0 | 19192.77345 | 19118.08476 | 23256.27710 | [52408872335](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52408872335) |
| Direct | 32 | 1187 | +96.486135 | 0 | 18611.67339 | 18544.31848 | 22721.95386 | [52409886382](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52409886382) |
| Neural | 0 | 1122 | +251.681610 | 0 | 18136.91288 | 18056.57980 | 22321.64097 | [52409763454](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52409763454) |
| Neural | 8 | 1063 | -217.085265 | 1 | 19365.76718 | 19280.94464 | 23359.32217 | [52409566145](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52409566145) |
| Neural | 32 | 1162 | -1.909515 | 1 | 18986.99640 | 18919.28229 | 23021.18834 | [52410009229](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52410009229) |

The four markers in every original were M2.j, M3.j, M4.j and TM1.c. The residual marker for both failed candidates was M2.j. The perimeter was 420 nm on all sides. The rectangles follow the [manual interpretation](../../../../manufacturing/density/placement.md) of the size and spacing rules. A manual-rule candidate still requires resolution of the technology-file discrepancy and acceptance by the integrator. A zero here covers the dated KLayout main, antenna, density and maximal checks on the detached stream only.

KLayout compared the devices in each of the twelve original and filled layouts against the powered source and two deliberately altered schematics. The twelve references matched. All twelve flip-flop substitutions and all twelve device-width changes failed the match, as expected. Keep these 36 outcomes separate from Netgen's earlier match with standard cells treated as black boxes.

The drawing control changes the added polygons from fill purpose to drawing purpose. Its larger capacitor sum, and the smaller sum with fill purpose, were consistent across the six cases. Neither difference estimates switched load, supply energy or path delay. Extracted networks contain coupled elements and floating annotations. The [timing analysis](decisions.md) belongs to the original stream only.

The [first attempt on Neural-first zero](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52409763454/attempts/1) stopped while retrieving a pinned dependency with HTTP 503. The second attempt used the same [job revision](https://github.com/nazeeh111/Silicon-Verdict/commit/595c4da6278e5d1974448e20364501c85b9019ea). The other five jobs completed on the first attempt. A successful job records the observed checks, including the two geometry failures.

## What to reproduce

The six [packets](devices/) total 44,034,930 bytes including receipts. Each receipt binds a run, an attempt, an artifact digest, original member hashes, recovered content hashes and a new archive digest. Each XZ stream stores seven length-prefixed members. The first four are the original comparison, selection and two check JSON files. The last three are the exact uncompressed SPICE texts for bare, fill and drawing. The [reader](device.py) checks the original GDS and netlist identities. The full check reconstructs the two altered streams in memory, verifies their digests and recomputes the capacitor counts and distinct numeric values, including multiplicity and signs. No network access is needed for any command below.

```sh
mod=asic.carrytile.encoded.layout
python3 -B -m "$mod.survey"
python3 -B -m unittest "$mod.test_device" manufacturing.panels.test_femto
python3 -B -m "$mod.device" --full
```

To inspect a row in Python, use `doc, selection = device.headers("carryfliptile-f8")` after importing `device` from the module above. To obtain the three GDS byte strings without writing any large copies, use the following.

```python
from asic.carrytile.density78 import carrier
from asic.carrytile.encoded.layout import device, process

mode = "carryfliptile-f8"
doc, selection = device.headers(mode)
_, source = process.project(mode)
streams = carrier.restore(selection, source[process.GDS])
assert set(streams) == {"bare", "filler", "drawing"}
```

For a fresh deck execution the existing manual workflow uses stage `process-tile-carrier` and the exact layout name for `panel`. Use the [recorded flow revision](https://github.com/nazeeh111/Silicon-Verdict/blob/595c4da6278e5d1974448e20364501c85b9019ea/.github/workflows/reproduce.yml) to identify the tool and process versions. Preserve the results of any rerun separately. Physical use remains on **HOLD**.
