# Do the exported loads belong to the claimed nets?

**All 9,389 transistor-connected nets match uniquely across the schematic and three extracted networks.** On 36 selected data and clock nets the nominal metal-fill export lowers the summed capacitance of 24, raises eight and preserves four. The drawing control raises all 36. Four of the nets also have different printed diffusion parameters. These numbers describe a model response. Signoff remains on hold.

[Plan](../dsp/connectivity.md) · [Full 36-row table](signals.csv) · [Study and exceptions](study.json) · [Correspondence certificate](witness.json) · [First extraction](https://github.com/nazeeh111/Silicon-Verdict/tree/e586db876ac89e5524516f74848eeb73cf3242f7/audit/pex/dsp/reports) · [Repeat](https://github.com/nazeeh111/Silicon-Verdict/tree/3379f9a87350ebf3347207cd4776c7db03ea3472/audit/pex/dsp/reports)

## Count and connect

The earlier [hierarchical comparison](../../asic/recurrence/silicon-checks/two/) had a schematic inventory of 22,662 MOS calls, counting placed cell instances. The [IHP model](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moslv_mod.lib#L47-L84) assigns a width of `w/ng` per finger. Here `m=1` throughout. Expanding each call into `ng` fingers gives 28,398, exactly 14,199 per polarity. There are 23 distinct model, length and width combinations. We compare electrical topology at this resolution. Partition into fingers can affect parasitics and transistor behavior.

For each of the 45 top-level nets assign a unique shared identity. Give the other nets one initial class. Repeatedly split classes according to the neighboring transistor signatures. Gate and body occupy distinct roles. Source and drain are exchangeable here. Include model, lengths and finger widths in integer nanometers and the multiplicity of identical parallel connections. Reject differing class populations. After 13 iterations all classes are singletons. We then rename the entire schematic and require exact equality of all 18,170 distinct rows **with multiplicity**. No guessed internal correspondence, capacitance or timing result enters the match. Changing D on `_3643_` to ground or increasing the first channel width in that cell by 5 nm breaks the correspondence. The same bijection works for every stream.

## What changes with fill?

The [review package](../recurrence.py) retains both original hardening archives and excludes both diagnostic streams. The separate diagnostic adds 2,729 rectangles on datatype 22. The drawing control changes those shapes to datatype 0. It is intentionally unsuitable for submission. The table uses exact sums of the printed capacitors, once per term, with the other endpoints treated as quiet. It does not include device diffusion terms. Do not add these values to a routed SPEF.

| Quantity | Original | Filler | Drawing |
|---|---:|---:|---:|
| SPICE capacitor rows | 239,758 | 238,703 | 324,618 |
| Printed zeros | 108,705 | 108,358 | 139,295 |
| Rows marked floating | 6,097 | 6,085 | 6,057 |
| Nets found only in capacitor records | 1,041 | 1,041 | 3,770 |
| Sum of printed terms (fF) | 23,596.09639 | 23,545.67307 | 31,453.88820 |
| Ordered terms equal to original | 239,758 | 212,922 | 195,047 |
| Terms equal after endpoint sorting and numeric conversion | 239,758 | 223,937 | 204,777 |

The [first metric](../dsp/response.json) preserves printed terminal order and annotations. The second keeps the full numeric multiset and sorts the two terminals of each capacitor. Across the original and filler exports, 238,475 endpoint pairs are common and 14,538 have different totals. The original and filler export have 1,041 capacitor-only nets named after filler cells. The new 2,729 metal shapes have zero self terms in intermediate EXT. Neither fact validates how the physical floating shapes interact.

The [conditional case](../../asic/recurrence/extension.md) compares 21A + 25Q on an update from 2 to 3 with A = 205. The next bit-1 value is zero. Its four routed paths have 28 signal nets plus eight local clocks. We check both pin names against the powered netlist before looking up capacitance. With filler the largest decrease occurs at lane 11's capture clock (−0.24150 fF), and the largest increase at lane 13's bit-0 Q (+0.41635 fF). Both also have different diffusion terms.

[Magic's exporter](https://opencircuitdesign.com/magic/commandref/ext2spice.html) can concentrate diffusion area and perimeter on one device at a node. We therefore sum both ends by net as well. Each intervention changes the parameter records of 126 device calls. There are 179 changes of area or perimeter after summing by node. The resulting change vectors are identical for the two interventions. None of these observations implies a physical change to a diffusion polygon. We retain the printed differences and withhold timing attribution.

## Reproduce

From the root use Python 3.12 or later. The first three commands are offline. The final command fetches both published SPICE trees and checks the full library and powered netlist. Use `--raw` with all Git objects and the library already present.

```sh
python3 -m manufacturing.flat
python3 -m manufacturing.flat --search
python3 -m unittest manufacturing.flat.test_graph manufacturing.test_recurrence
python3 -m manufacturing.flat --fetch
```

Two independent workflow executions on the same public service used the same inputs. Under the [repeat protocol](repeat.md), the complete three SPICE texts are byte-identical, including the flags, indexed device records, size parameters and 803,079 capacitor entries. This also establishes identity of the computed 36-net input tables. The three intermediate EXT digests all differ. The second counts of EXT capacitor records change by −4, +4 and +6 in the order above. We withhold a claim of bit-exact intermediate reproducibility. Neither run constitutes external laboratory replication.
