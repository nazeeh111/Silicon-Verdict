# Can a separate fill copy help either mixed layout?

Apply the existing two-tile [density experiment](plan.md) and [extraction test](extraction.md) to both fixed [assignments](../../asic/mixed/plan.md). The new input hashes and bounds are in [matched.json](matched.json). Keep the original table for the three earlier panels unchanged. In both new source streams the standalone run reported one marker on each of M2, M3, M4 and TM1.

The two chip assignments have the same size and protocol. Compare each to its own schematic and extraction. Use the same search, order, targets, full deck options, control mutations and extraction settings on both copies. Report shortfalls and any use of the less restrictive dimensions. A tight bound can disprove feasibility under a stated rule. A loose bound cannot establish feasibility.

Run the two independent geometry readers from the repository root.

```sh
python3 -m manufacturing.panels.bounds --matched --fetch
python3 -m manufacturing.panels.check --matched --raw
```

The GitHub fill-demo workflow takes `panel_mixed` and `panel_swapped`. Verify each diagnostic receipt before running the `dsp-extract` stage with the corresponding panel name (`mixed` or `swapped`). Verify the changed-datatype control separately. A zero-marker copy still needs qualified fill and extraction and a new timing run on the integrated layout. Only the original streams belong in the manufacturing inventory. None of these commands submits a design.
