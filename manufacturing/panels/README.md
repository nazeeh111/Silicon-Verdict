# Can all five two-tile circuits clear the standalone density checks?

**Yes, with separate diagnostic geometries and different assumptions. All originals remain on hold.** Each of the five original streams has four violations under the complete standalone IHP deck. The following results describe five other GDS files reconstructed from the unmodified streams and additional datatype-22 rectangles. The chip assembler's accepted fill policy and the complete die are unknown.

[Geometric test plan](plan.md) · [Upper bounds](bounds.json) · [Placement procedure](../density/placement.md) · [Extraction plan](extraction.md)

| Separate copy | Added rectangles | Metal2 | Metal3 | Metal4 | TopMetal1 | Remaining markers |
|---|---:|---:|---:|---:|---:|---:|
| [DSP base](base/density.json) | 2,794 | 37.006% | 37.011% | 37.016% | 32.015% | 0 |
| [DSP exchange](exchange/density.json) | 2,792 | 37.004% | 37.003% | 37.008% | 32.015% | 0 |
| [Masked products](mask/density.json) | 4,028 | 36.657% | 35.672% | 37.002% | 32.015% | 0 |
| [Mixed](mixed/density.json) | 3,603 | 37.006% | 37.005% | 37.010% | 32.015% | 0 |
| [Swapped](swapped/density.json) | 3,474 | 37.002% | 37.010% | 37.005% | 32.015% | 0 |

The [matched extension](matched.md) preserves the first three results. The two mixed copies use the product's smaller Metal2 policy and the stricter Metal3 and Metal4 policy. Both assignments have a separately authenticated [charge calculation](../loading/) for the scheduled paths.

The Metal2, Metal3 and Metal4 placements for both DSP variants and Metal3 and Metal4 for the product use a 2 µm minimum dimension and a 600 nm mutual exclusion distance. The product's Metal2 trial uses 1 µm and 425 nm. All use 425 nm clearance from drawing shapes on those levels. The product's original Metal2 coverage was 15.137%. Under the 2 µm, 600 nm geometry and 420 nm conductor clearance, its independently computed upper bound was 32.877%, short of the required 35%. Using smaller rectangles changes that constraint. The bound concerns this model of isolated, axis-aligned rectangles and this exact routed layout. The change in assumptions matters to any assembler.

The same KLayout 0.30.14 run on each copy used the maximal CMOS5L deck with antenna and density checks. The per-pair transistor comparison reports are identical to the corresponding original reports. The reference matches and both deliberate changes, a connection fault and a width fault, are rejected. The [base](base/manifest.json), [exchange](exchange/manifest.json) [product](mask/manifest.json), [mixed](mixed/manifest.json) and [swapped](swapped/manifest.json) manifests pin the five public workflow runs. No test here measures delay, qualifies process spread or grants permission to alter an original submission.

## Reconstruct a separate stream

Use Python 3.12+, Git and a clean checkout. Dropping `--fetch` uses already cached evidence. The GDS outputs below are diagnostic copies. Each check removes the inserted byte range and demands an exact reconstruction of its source. The script refuses to overwrite a file.

```sh
mkdir -p build/isolated-metal
for key in base exchange mask mixed swapped
do
    python3 -m manufacturing.panels.diagnostic "$key" --fetch --diagnostic "build/isolated-metal/$key.gds"
done
python3 -m unittest manufacturing.panels.test_extract
```

To repeat the tool checks, the workflow [fill-demo.yml](../../.github/workflows/fill-demo.yml) takes `panel_base`, `panel_exchange`, `panel_mask`, `panel_mixed` and `panel_swapped`. Rerun against the original source geometries. Keep all five edited streams out of the TT submission files. A project precheck, equivalent schematic, clean isolated block deck and integrated-die signoff answer different questions.

## Recover complete review packages

The original submissions, their repeat builds, the matching Verilog test models and a deduplicated copy of every selected report are retained in each design's `inputs.zip`. Each [review package](package.py) adds a standalone verifier, source, forecast, unedited rule results, device controls, a separate diagnostic recipe, firmware, raw pin traces and a replayable data collector. All five packages default to a fabrication hold. The original three studies are joined by the [two mixed layouts](matched.md). Use `--layout mixed` or `--layout swapped` to recover one. The repeat comparison preserves the unaltered source archives and identifies 80 identical files per pair out of 96. After excluding dates both builds of a given assignment agree on GDS, SPEF and SDF. The variants use different layouts. Rebuilding the same design does not add an independent placement.

Each mixed package includes the separate extraction response, the 120 layout-transfer comparisons, the 6,036 conditional queries, and the [stopped-clock reader](../../bench/mixed/). For these assignments the following commands run after unpacking.

```sh
python3 verify.py --recover reports --diagnostic separate-diagnostic.gds
make -C source/test LIB=../../models
python3 experiment/orders/recount.py
python3 diagnostic/loading/rational.py --layout mixed
cd operator
python3 -m unittest bench.mixed.test_mixed bench.crossover.test_crossover
python3 -m bench.crossover exercise trial
python3 -m bench.mixed exercise mixed filter example
python3 -m bench.mixed.wires mixed test/mixed
python3 -m bench.mixed.readback mixed --replay test/mixed
```

Use `swapped` in place of `mixed` for each layout argument and test directory of the second package. The Python module name stays `bench.mixed`. Each design has 306 registered comparisons and 1,268 distinct command and mask combinations. The original 848 trials check 54,272 bytes with 18 guards. The separate stopped-clock simulation checks 324,608 reads on each of the original and routed logic models. A delay-free pass establishes logic only.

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

## What did extraction change?

The [registered extraction procedure](extraction.md) produced nine Magic SPICE networks and 2,741,924 listed capacitor records for the three initial designs. The two newer designs bring the total to 15 networks and 4,727,064 records. For each design, we compared the original, the diagnostic fill on datatype 22 and an intentionally unsuitable drawing control using the same added shapes on datatype 0. Each cell below gives the number of listed capacitors and the signed sum of their values in fF. Zero and negative entries stay in the calculation.

| Output | Original | Fill copy | Drawing control |
|---|---:|---:|---:|
| [Base](base/response.json) | 245,922 · 23,800.59817 | 244,496 · 23,719.62071 | 341,847 · 31,829.57120 |
| [Exchange](exchange/response.json) | 252,178 · 24,540.11107 | 250,835 · 24,471.16917 | 344,807 · 32,431.69180 |
| [Multiplier](mask/response.json) | 303,554 · 28,000.24162 | 300,062 · 27,880.16953 | 458,223 · 36,676.00148 |
| [Mixed](mixed/response.json) | 286,056 · 26,373.29891 | 283,384 · 26,249.13998 | 421,906 · 35,023.92145 |
| [Swapped](swapped/response.json) | 288,363 · 26,647.96200 | 286,062 · 26,544.19447 | 419,369 · 35,130.06615 |

Every fill copy changes the multiset of numerical values. Even the least changed pair by listed sum, Exchange, loses 10,720 original entries and gains 9,377 when matching by decimal value with multiplicity. Term identities and value spelling are reported separately. We cannot tell which timing arcs changed from these counts. The signed sum can decrease after adding metal. It is not the capacitance seen by a switching gate. Do not substitute these SPICE entries for the original named SPEF loads or claim a change of speed or energy. Signoff needs a qualified extraction with a matched net map on the actual integrated geometry.

Each receipt points to a preserved public Git commit containing the exact compressed SPICE output, checker and input identities. The second command below retrieves and validates every member and counts every capacitor again. After the first run `--raw` uses the local objects.

```sh
python3 -m unittest manufacturing.panels.test_extract
for panel in base exchange mask mixed swapped
do
    python3 -m manufacturing.panels.extract "$panel" --fetch
done
```

The five original submissions and the five separate fill copies remain on hold. The drawing controls have no manufacturing use.
