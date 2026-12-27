# Testing a small Metal2 change on the exchanged adder tile

**The detached filled version cleared the four selected rule checks. The extraction repeat failed at an intermediate file. Fabrication stays on hold.** The reference delivery files have not changed.

[Question and restrictions](plan.md) · [Minimum and frozen predictions](geometry.md) · [Layout hashes and coordinates](selection.json) · [Public run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52089470602) · [Raw outputs](https://github.com/nazeeh111/Silicon-Verdict/tree/ea8c9ec7b5e00b1a7c4e2006f4daf984089b2ab5/audit/carrier27/tile-edge/reports) · [Pinned inventory](records/receipt.json)

## What changed

The [previous detached control](../full_setback/third-series.md) fell 10.284240 µm² short of 35% Metal2 coverage. Its wires and the position of every filler are fixed. Here we enlarged 91 existing supply via enclosures by at most 35 nm per edge. The enclosing polygons add **11.332900 µm²** after removing overlaps. With the same separate fillers, the result is **35.003348%**, a surplus of 1.048660 µm². This is the fewest edits at the minimum peak displacement that attains the specified 1 µm² reserve in this family. Reaching the nominal threshold alone takes a peak of 30 nm.

KLayout 0.30.14 read back the streams independently. The added metal overlaps the intended enclosures and does not touch another conductor under the registered checks. The six-design edge test found zero spacing failures in 1,152 ordered configurations at the 420 nm minimum filler inset. These checks use the [carrier PDK](../../../characterization/shuttle27/) at `04d45a1494e8f6d3337971e7105ee6b456ad9d38` for rule checks, hierarchical device matching and extraction.

| Isolated input | Rule markers | Schematic comparison | SPICE capacitors | Sum of printed entries (fF) |
|---|---:|---|---:|---:|
| Original block | 4 | match | 233,013 | 18,778.36737 |
| Larger enclosures | 4 | match | 233,003 | 18,780.56722 |
| Larger enclosures and separate fill | 0 | match | 229,635 | 18,709.44457 |
| Larger enclosures and fill on drawing purpose | untested | untested | 332,606 | 22,900.20754 |

The four checks were main, antenna, density and SG13CMOS5L maximal. The two unfilled blocks failed M2.j, M3.j, M4.j and TM1.c. All three compared layouts had 7,500 NMOS, 7,500 PMOS and two antenna diodes each. Every comparison rejected both the width and flip-flop changes. The last row deliberately changes layer purposes to probe the extraction tool.

## Retained failure

We required an unchanged extraction on the original GDS. For the same input, the top-level Magic intermediate changed digest and capacitor count **643,927 → 643,922**. The exported SPICE text, capacitor values, typed counts and the other compared fields were identical. The strict prediction failed even though the export reproduced exactly. Prior [repeats on other designs](../../../characterization/shuttle27/extraction.md) also changed intermediate inventories. Each of the [eight new exports](repeat-results.md) matched the earlier SPICE text for that geometry. The four within-design pairs differed by 29 to 45 intermediate capacitor edits.

The previous filled control had 229,647 capacitors and 18,707.41909 fF in printed entries. The edited filled layout has twelve fewer and a sum higher by 2.02548 fF. These sums are bookkeeping for the extractor. They do not give switched energy, a pin load, timing or any physical performance estimate.

## Reproduce from the repository root

Use Python 3.12 and C++17. The first two commands need only the checkout. The third pulls public evidence, checks input hashes and reruns both geometric optimizers. It also decodes all 1,028,257 exported capacitor entries. Use a fresh destination. Omit `--fetch` with all evidence commits already present.

~~~sh
p=manufacturing.panels.powerpads
python3 -B -m unittest -v "$p.test_enclosure" "$p.test_carrier" "$p.test_evidence"
python3 -B -m "$p.verify"
python3 -Bu -m "$p.verify" --raw --fetch --export build/check-power
python3 -B -m "$p.export" --verify build/check-power
(cd build/check-power && sha256sum -c SHA256SUMS)
~~~

The folder checker works offline. It verifies the hold notice, the registered selection, four complete GDS digests and both layer purposes. It strips the inserted boundaries to recover the unchanged input byte for byte. Use `python3 -Bu -m "$p.export" --fetch build/other-copy` to regenerate just the four files and their supporting records.

The [manual workflow](../../../.github/workflows/reproduce.yml) has a `process-power-replay` stage for the archived records. Use `process-tile-carrier` with `power-carryflipbase` to rebuild the physical checks. Keep new outputs separate. Re-running the extractor can change intermediate records.

**HOLD.** These are isolated working copies. The carrier team still needs to approve conductor and fill changes. Integrated placement, routing, density, other rule decks, package ports, power integrity, extraction and timing on an accepted revision require separate checks. No timing, measurement calibration, user authorization or foundry acceptance carries over to edited streams.
