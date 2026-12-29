# Which fill copies passed the isolated checks?

Four of the six [original 420 nm proposals](process-results.md) passed. Both remaining proposals left a Metal2 density marker. The [separate perimeter study](edge-check.md) kept those two failures, selected two new geometries using area alone and fixed their digests before electrical evaluation.

**Both replacements passed the same standalone checks.** The new eight-bit stream uses a 210 nm setback. The full-width stream uses 410 nm. Every arm now has a detached candidate with zero reported markers in these checks. **Fabrication remains on HOLD.** An unknown neighbor could invalidate the manual clearance assumption. No timing result on the unfilled layouts carries over to the new geometry.

## Repeat controls

Both jobs used the [fixed geometry revision](https://github.com/nazeeh111/Silicon-Verdict/commit/b00afce4cd0db81f719b48edaaf0bb09b9ac38f0) and finished on their first attempt. In both jobs the unfilled control produced the same four density markers and exactly the original SPICE text. All four reference device comparisons matched and all eight deliberately altered schematics failed the comparison. The marker counts cover the dated KLayout main, antenna, density and maximal checks.

| Neural-first width | Original fill markers | Revised fill markers | Repeated bare (fF) | Original fill (fF) | Revised fill (fF) | Drawing control (fF) | Job |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 8 | 1 | 0 | 19365.76718 | 19280.94464 | 19283.86003 | 23401.77423 | [52427388249](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52427388249) |
| 32 | 1 | 0 | 18986.99640 | 18919.28229 | 18921.96930 | 23024.36084 | [52427435712](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52427435712) |

These are sums of the signed SPICE capacitor entries with multiplicity. The modified fill raises that sum relative to the first candidate in each case. The purpose-only drawing control has the same polygons at a different GDS datatype. None of the sums is a measurement of energy, load on a particular wire or operating speed.

The [two compressed packets](edges/checks/) keep the exact four new SPICE files and both sets of reports. Each repeated bare file uses a hash-checked reference to the first packet. The full check reconstructs the GDS, substitutes the original SPICE bytes, recounts every capacitor and reproduces the exact totals and control contrasts.

```sh
python3 -B -m unittest asic.carrytile.encoded.layout.test_boundary
python3 -B -m asic.carrytile.encoded.layout.edge_archive --full
```

## Which experiment would be worth the extra tile?

On December 29, 2026 at about 00:52 UTC, the [TTIHP27a allocation page](https://app.tinytapeout.com/shuttles/ttihp27a) showed 162 of 560 tiles, 76 of 100 subsidized boards and 10 of 16 analog slots available. The [Tiny Tapeout calendar](https://www.tinytapeout.com/chips/) listed March 8, 2027 as the close and August 23 as estimated shipping. The separate [direct IHP March offer](https://dk.ihp-microelectronics.com/OpenSourceRequest.php) listed a March 1 registration deadline, €1,500 per mm² at the time of review and a 90 mm² aggregate minimum that had not yet been reached. Capacity and prices can change.

| Nominal digital tiles | Scenario with three development boards | Calculator total |
| ---: | --- | ---: |
| 1 | Both adders on one layout | [€1,025](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=1&pcbs=3) |
| 2 | Both orders for one width | [€1,105](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=2&pcbs=3) |
| 4 | Both orders at two widths | [€1,265](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=4&pcbs=3) |
| 6 | Full width-by-order comparison | [€1,425](https://app.tinytapeout.com/calculator?shuttle=ihp&tiles=6&pcbs=3) |

These are calculator scenarios with €900 in boards and €45 shipping. They assume the nominal tiles can share the same boards. The calculator does not confirm packing, independent project slots, integration costs, taxes, lab costs or a binding quote. Distinct slots need stable identities, unique accepted tops, connected power and clocks and verified carrier placement. Three boards would not supply three independent fabrication lots.

The second nominal tile adds €80 in this scenario. It enables an order control that one tile cannot provide. That control mattered in [all nine modeled comparisons](decisions.md). The first experiment to review would use two orders on the same identified die, following three individually tracked dies through paired tests, with a randomized acquisition order. Further widths answer a different question about the measurement hardware.

**Recommended spending now is €0.** Resolve the [clock and facility conditions](../../../../docs/continuation.md#1-check-instrument-feasibility-first) before requesting money. The [Virginia Tech BRICCS list](https://bricc.ece.vt.edu/equipment_facilities.html) describes a 6 GHz, up-to-16 GSa/s oscilloscope. It establishes neither access nor the pulse source, clock transfer or uncertainty needed here. A verified integration needs repeated DRC and LVS, post-fill parasitics and timing, supply limits and independent test predictions before any physical comparison. Obtain separate approval before submission or spending.
