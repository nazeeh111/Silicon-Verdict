# Can the three two-tile circuits clear the standalone density checks?

**Yes, with separate diagnostic geometries and different assumptions. All originals remain on hold.** Each of the three original streams has four violations under the complete standalone IHP deck. The following results describe three other GDS files reconstructed from the unmodified streams and additional datatype-22 rectangles. The chip assembler's accepted fill policy and the complete die are unknown.

[Geometric test plan](plan.md) · [Upper bounds](bounds.json) · [Placement procedure](../density/placement.md) · [Extraction plan](extraction.md)

| Separate copy | Added rectangles | Metal2 | Metal3 | Metal4 | TopMetal1 | Remaining markers |
|---|---:|---:|---:|---:|---:|---:|
| [DSP base](base/density.json) | 2,794 | 37.006% | 37.011% | 37.016% | 32.015% | 0 |
| [DSP exchange](exchange/density.json) | 2,792 | 37.004% | 37.003% | 37.008% | 32.015% | 0 |
| [Masked products](mask/density.json) | 4,028 | 36.657% | 35.672% | 37.002% | 32.015% | 0 |

The Metal2, Metal3 and Metal4 placements for both DSP variants and Metal3 and Metal4 for the product use a 2 µm minimum dimension and a 600 nm mutual exclusion distance. The product's Metal2 trial uses 1 µm and 425 nm. All use 425 nm clearance from drawing shapes on those levels. The product's original Metal2 coverage was 15.137%. Under the 2 µm, 600 nm geometry and 420 nm conductor clearance, its independently computed upper bound was 32.877%, short of the required 35%. Using smaller rectangles changes that constraint. The bound concerns this model of isolated, axis-aligned rectangles and this exact routed layout. The change in assumptions matters to any assembler.

The same KLayout 0.30.14 run on each copy used the maximal CMOS5L deck with antenna and density checks. The per-pair transistor comparison reports are identical to the corresponding original reports. The reference matches and both deliberate changes, a connection fault and a width fault, are rejected. The [base](base/manifest.json), [exchange](exchange/manifest.json) and [product](mask/manifest.json) manifests pin the three public workflow runs. No test here measures delay, qualifies process spread or grants permission to alter an original submission.

## Reconstruct a separate stream

Use Python 3.12+, Git and a clean checkout. Dropping `--fetch` uses already cached evidence. The GDS outputs below are diagnostic copies. Each check removes the inserted byte range and demands an exact reconstruction of its source. The script refuses to overwrite a file.

```sh
mkdir -p build/isolated-metal
for key in base exchange mask
do
    python3 -m manufacturing.panels.diagnostic "$key" --fetch --diagnostic "build/isolated-metal/$key.gds"
done
python3 -m unittest manufacturing.panels.test_extract
```

To repeat the tool checks, the workflow [fill-demo.yml](../../.github/workflows/fill-demo.yml) takes `panel_base`, `panel_exchange` and `panel_mask`. Rerun against the original source geometries. Keep the three edited streams out of the TT submission files. A project precheck, equivalent schematic, clean isolated block deck and integrated-die signoff answer different questions.

## Recover complete review packages

The original submissions, their repeat builds, the matching Verilog test models and a deduplicated copy of every selected report are retained in each design's `inputs.zip`. Each [review package](package.py) adds a standalone verifier, source, forecast, unedited rule results, device controls, a separate diagnostic recipe, firmware, raw pin traces and a replayable data collector. All three packages default to a fabrication hold.

```sh
python3 -m manufacturing.panels.package --out build/panel-review
python3 -m unittest manufacturing.panels.test_package
python3 -m manufacturing.panels.package --fetch
```

The first command is offline. The last also compares every recovered object with the corresponding public evidence and original build input. It requires Git history and public network access. With the objects cached you can use `--raw`. To test one package in isolation, verify its public digest, unpack it to a new directory, and use its enclosed instructions. Example for the exchanged assignment follows.

```sh
python3 -m zipfile -e build/panel-review/silicon-verdict-panel-exchange-review.zip build/only-exchange
cd build/only-exchange
python3 verify.py --recover reports --diagnostic separate-diagnostic.gds
make -C source/test LIB=../../models
cd operator
python3 -m bench.panels exercise exchange example
python3 -m bench.panels.wires exchange test/exchange
python3 -m bench.panels.readback --layout exchange --directory test
```

The `--gate` option to `verify.py` checks the package, prints the held status and exits 2 on this revision. A successful offline reconstruction has no authority to clear this gate. The original archive byte identities and dated builds stay independent of the optional diagnostic GDS.
