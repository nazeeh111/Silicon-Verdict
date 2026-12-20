# What changed at the selected wires?

The two equivalent-function layouts have lower *total* listed capacitance after the diagnostic metal fill. Individual loads move in both directions. Under the floating model, adding fill increased the calculated loads on **23 of 111** targeted data wires in Mixed and **16 of 107** in Swapped. These are distinct wires on the planned test paths, with substantial reuse across inputs. They cannot establish a faster or slower manufactured circuit.

[Plan before per-wire calculation](https://github.com/nazeeh111/Silicon-Verdict/commit/46d03d354a2a488cb74aff57ded148eb4558ca6e) · [Geometry experiment](../panels/matched.md) · [Mixed inputs](../panels/mixed/response.json) · [Swapped inputs](../panels/swapped/response.json)

For the six two-adder layouts, see [two fill policies on the same 2,801 data wires](tile-results.md). That study includes a magnitude sweep and a replay of two fixed operands.

## Registered calculation

For each selected wire, raise only that terminal's incremental voltage by one. Hold every other transistor-connected net at zero. Impose zero incremental charge on the remaining capacitor-only nodes. This gives the effective load of a passive network with those particular boundary conditions. Compare filler minus bare on each layout. The separate drawing control is unsuitable for manufacturing.

| Layout and wires | Distinct | Lower | Higher | Equal | Interval touches zero | Max absolute change (fF) |
|---|---:|---:|---:|---:|---:|---:|
| [Mixed](records/mixed-summary.json) targeted data | 111 | 82 | 23 | 3 | 3 | 0.451120 to 0.451140 |
| Mixed reference data | 463 | 372 | 76 | 6 | 9 | 1.932783 to 1.932787 |
| Mixed targeted clock | 11 | 10 | 1 | 0 | 0 | 0.260960 to 0.260966 |
| Mixed reference clock | 29 | 25 | 4 | 0 | 0 | 0.394577 to 0.394580 |
| [Swapped](records/swapped-summary.json) targeted data | 107 | 84 | 16 | 2 | 5 | 0.280998 to 0.281014 |
| Swapped reference data | 461 | 356 | 78 | 11 | 16 | 1.295359 to 1.295362 |
| Swapped targeted clock | 9 | 9 | 0 | 0 | 0 | 0.382058 to 0.382059 |
| Swapped reference clock | 23 | 22 | 1 | 0 | 0 | 0.382058 to 0.382059 |

“Equal” requires both endpoints zero. The adjacent column counts only remaining ambiguous signs. Display intervals round outwards. The data-wire populations share 79 nets in Mixed and 74 in Swapped. All target clock nets also occur in the reference sets. Each assignment contributes 69 of 72 possible lane paths. The three missing reference paths in Mixed are draw 0 lane 0, draw 5 lane 6 and draw 7 lane 5. In Swapped they are draw 0 lane 2 and draw 5 lanes 6 and 7. No clock wire is counted as a data wire here.

The grounded calculation clamps every capacitor-only node. It exceeds the floating calculation on 84 Mixed and 83 Swapped targeted data nets after fill. The largest overestimates are bounded by 0.020993 and 0.031804 fF. The cut calculation discards edges incident on those nodes. On `bank0.z131` in Mixed, cut suggests **+0.002420 fF** while both grounded and floating predict a decrease. The floating interval is [−0.002790966, −0.002787002] fF. Grounded and floating give no strictly opposite changes on targeted data wires in either layout. In the unsuitable drawing control all 111 and 107 targeted wire loads increase under floating, while cut gives opposite signs on 109 and 107. That sensitivity is specific to representing the extra rectangles as drawing metal.

## Recheck with exact fractions

After seeing ambiguous signs, we added an independent arithmetic check for both bare and filler variants, leaving the registered results above intact. The small floating components permit exact elimination. The largest connected components have 27 and 18 vertices, respectively, versus 4,827 and 4,722 in the drawing controls. We retain the numerical intervals for the drawing cases.

| Layout | Wires checked | Target lower / higher / equal | Reference lower / higher / equal | Largest target change (fF, rounded) |
|---|---:|---:|---:|---|
| [Mixed](records/mixed-exact.json) | 524 | 82 / 23 / 6 | 372 / 76 / 15 | `net245` −0.451130 |
| [Swapped](records/swapped-exact.json) | 517 | 85 / 16 / 6 | 357 / 79 / 25 | `net168` −0.281006 |

All computed values lie in **both** numerical enclosures. The eight unresolved targeted signs are seven exact ties and a decrease of about 6.42 × 10⁻⁸ fF on `net526` in Swapped. This small result illustrates the difference between exact arithmetic on printed numbers and physical accuracy. The zero-charge model changes strict reference signs in both layouts relative to cut. On `_0395_` in Mixed it also changes a strict reference sign relative to grounding. No frequency, rank or energy claim follows from a load sign.

Use Python 3.12+. The first command and its `records/` subdirectory suffice inside a standalone mixed kit. Each kit has only its own layout. For the repository, run all commands from its root.

```sh
python3 manufacturing/loading/rational.py --layout mixed
python3 manufacturing/loading/rational.py --layout swapped
python3 -m unittest manufacturing.loading.test_passive
python3 -m manufacturing.loading.recount --search
```

The first two commands check every selected net by exact rational elimination. The third compares with a separate Gaussian solver on 100 generated networks, including numerical residual checks, plus analytic cases, passivity and invalid-input tests. The fourth repeats graph matching and all three numerical solves from the compressed certificates. For a fresh reconstruction of the certificates from pinned standard cells, powered netlists and the six original extracted networks, use a full Git checkout and a new output directory.

```sh
python3 -m manufacturing.loading.recount --rebuild build/passive-recheck --fetch --search
```

With the library and public Git objects present, omit `--fetch`. Each uncompressed certificate must independently hash to the archived identity. All these commands work on data and source files only. The [Mixed](records/mixed-signals.csv) and [Swapped](records/swapped-signals.csv) tables include every method, status and wire membership. Divide the integer capacitances by 10⁹ to convert to fF. The exact [Mixed](records/mixed-exact.csv) and [Swapped](records/swapped-exact.csv) fractions use the same scale.

## What the certificate proves

Expanding the powered schematic gives 29,672 Mixed and 30,330 Swapped transistor fingers. Across all three variants of each layout a bijection preserves every channel, model, width, length, gate, bulk and all 45 named ports. The mapped graphs have 11,581 and 11,573 transistor-connected nodes. Mutating one gate, changing one channel width and swapping two net assignments each fails independently. Every selected path checks the driving pin and receiving pin against the same net. Nodes connected only through capacitors remain separate. A printed floating annotation alone does not define membership.

The energy for prescribed voltage one is `C − 2 bᵀx + xᵀMx`. Here `C` is grounded load, `b` is coupling from the selected wire and `M` is the internal capacitance matrix. Its diagonal includes all incident capacitances. Each interior edge contributes a negative off-diagonal. The passive minimum has voltages in [0,1]. Islands with no prescribed connection contribute zero. Truncating nonnegative updates on an integer voltage grid of 10¹² gives a feasible upper bound. Minimizing its tangent over the box gives a lower bound. A second calculation recomputes the charge residual and bounds the driven-terminal flux. All 3,123 solves meet the original 0.00001 fF numerical enclosure criterion within 32 sweeps. The rational check applies the exact star-mesh update to all capacitor-only nodes and retains the diagonal for every prescribed source.

This is an analysis of the printed extraction. It does not predict simultaneous switching, device nonlinearities, coupling waveforms, resistance or the actual carrier. The extractor's handling of fill must be qualified separately. The original GDS files still have four standalone density markers each. No prior SPEF is applied to a different geometry and neither diagnostic copy is approved for manufacture.

[One-tile extension](one-tile.md) covers the common-input study and all five diagnostic geometries.
