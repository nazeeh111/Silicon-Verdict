# Process control for the third search

The [third search](https://github.com/nazeeh111/Silicon-Verdict/tree/50e6f2ffde4947cbb620a685cc2647b71b01d8c8/manufacturing/panels/full_setback) failed the 35% Metal2 coverage test. Its [exact stream identities](records/third-stream.json) and [reconstruction code](selection.py) fix one **negative control** before running the foundry-rule and device tools. This is the last state of this series, with 1,109 islands and 10,951.141200 µm² of total Metal2. The independent [junction search](junction/plan.md) may produce other geometries. No electrical comparison will be used to select among them.

The earlier [protocol](plan.md) still governs the trial. The block boundary and all drawn shapes are the originals. Retain the previous Metal3, Metal4 and TopMetal1 proposals byte for byte. Validate all insertions, use purpose 22 for fill, and flip only the layer-purpose fields to zero for the extraction control. Recover the source exactly by removing the inserted bytes. Check every side at 420 nm, test the complete neighbor census including reflected self-pairs and independently read the resulting GDS. The clearance statement applies to conductors wholly beyond the boundary. It does not predict an eventual carrier layout.

Predict one remaining minimum-density marker on the detached proposal and four on the original block. Require a matching schematic and rejection of both planted changes on each geometry. Preserve contrary evidence and all markers. Recheck the three extraction streams and compare the exact text of the bare network to the earlier result. No timing number transfers to an altered stream. None of these files may replace a build artifact for submission.

The [Linux replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51928965208) independently repeated the cut search from the archived wires and produced the same coordinate and move hashes. To reconstruct the diagnostic identities in a normal checkout, run

~~~sh
python3 -Bu -m manufacturing.panels.full_setback.selection --fetch
~~~

This does not write manufacturing files. The mask decision remains **HOLD**.
