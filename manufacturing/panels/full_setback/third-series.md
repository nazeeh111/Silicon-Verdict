# Process control for the third search

The [third search](https://github.com/nazeeh111/Silicon-Verdict/tree/50e6f2ffde4947cbb620a685cc2647b71b01d8c8/manufacturing/panels/full_setback) failed the 35% Metal2 coverage test. Its [exact stream identities](records/third-stream.json) and [reconstruction code](selection.py) fix one **negative control** before running the foundry-rule and device tools. This is the last state of this series, with 1,109 islands and 10,951.141200 µm² of total Metal2. The independent [junction search](junction/plan.md) may produce other geometries. No electrical comparison will be used to select among them.

The earlier [protocol](plan.md) still governs the trial. The block boundary and all drawn shapes are the originals. Retain the previous Metal3, Metal4 and TopMetal1 proposals byte for byte. Validate all insertions, use purpose 22 for fill, and flip only the layer-purpose fields to zero for the extraction control. Recover the source exactly by removing the inserted bytes. Check every side at 420 nm, test the complete neighbor census including reflected self-pairs and independently read the resulting GDS. The clearance statement applies to conductors wholly beyond the boundary. It does not predict an eventual carrier layout.

Predict one remaining minimum-density marker on the detached proposal and four on the original block. Require a matching schematic and rejection of both planted changes on each geometry. Preserve contrary evidence and all markers. Recheck the three extraction streams and compare the exact text of the bare network to the earlier result. No timing number transfers to an altered stream. None of these files may replace a build artifact for submission.

The [Linux replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51928965208) independently repeated the cut search from the archived wires and produced the same coordinate and move hashes. To reconstruct the diagnostic identities in a normal checkout, run

~~~sh
python3 -Bu -m manufacturing.panels.full_setback.selection --fetch
~~~

This does not write manufacturing files. The mask decision remains **HOLD**.

## Foundry-deck results

The [fresh process run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51931349691) recovered the frozen streams. The detached layout still fails. Independent KLayout readback found no interference in 1,152 neighbor settings and verified the 420 nm setback. Four density markers on the bare macro became one remaining **M2.j** marker on the altered macro. Neither count qualifies the final carrier. The [raw reports](https://github.com/nazeeh111/Silicon-Verdict/tree/fa24b175820f0628cf30da474ec06444bb236838/audit/carrier27/tile-edge/reports) are pinned by a [receipt](records/control/receipt.json).

Both layout comparisons matched 7,500 pMOS, 7,500 nMOS and two diodes. Both rejected a changed flip-flop and a device-width change. The bare extracted SPICE text reproduced the earlier network exactly. Intermediate files can differ.

| Magic extraction | Capacitance entries | Sum of reported values (fF) |
| --- | ---: | ---: |
| As delivered | 233,013 | 18,778.36737 |
| Fill purpose | 229,647 | 18,707.41909 |
| Drawing-purpose control | 332,658 | 22,899.46196 |

These are inventories of terms in three extracted networks. A smaller sum does not establish lower switched energy or faster operation. The purpose control tests sensitivity to the extractor's interpretation of the inserted rectangles.

~~~sh
python3 -Bu -m unittest -v manufacturing.panels.full_setback.test_receipt
python3 -Bu -m manufacturing.panels.full_setback.verify_control --raw --fetch
~~~
