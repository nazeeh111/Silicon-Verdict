# A reversal that survives device models still misses the best choice

**The predicted pair reversed on all 49 primary comparisons. Picking its winner on each layout would have lost at least 194.999 ps in total against the best of four.** This is a calculation on isolated paths in transistor simulation. It says nothing about a chip's measured clock limit.

[Plan at the public freeze](https://github.com/nazeeh111/Silicon-Verdict/tree/4a1737dfc15efa4273e4877fd9e874e9150fe6e0/characterization/variation) · [Path model](paths.md) · [Variation controls](README.md) · [Lane intervals](records/paths/lanes.csv) · [Decisions](records/paths/decisions.csv) · [Scored results](records/paths/results.json)

## What survived

The static screen compared Binary with Skew on both placements of the same arithmetic unit. Of 818 input and bit pairs meeting the path criteria, 248 reversed consistently across three timing corners. We simulated three different selections on bit 4. The reference uses the first hash draw over all 818 rows. The other two deliberately target the largest and smallest strictly positive setup margins among eligible remaining reversals. Report them separately. They cannot estimate the frequency of this effect.

For each input compare the later arrival of two copies per method. The table gives the smallest forced time lead across all settings of the device models, after allowing for the saved crossing intervals. In the original layout Skew is earlier. In the exchanged layout Binary is earlier. One comparison includes both layouts.

| Selection | Probe | Static minimum setup lead (ps) | Original Skew lead (ps) | Exchanged Binary lead (ps) | Jointly supported, nominal / global / local |
|---|---|---:|---:|---:|---|
| Reference | w47102-4 | 63.931 | 320.000 | 157.658 | 1/1 · 24/24 · 24/24 |
| Largest, primary | w12610-4 | 86.140 | 534.784 | 193.750 | 1/1 · 24/24 · 24/24 |
| Closest | w57794-4 | 0.183 | 439.784 | 45.000 | 1/1 · 24/24 · 24/24 |

The expected fragility of the closest contrast did not appear on these draws. Its tiny setup lead concerns launch, propagation, capture and clock terms together. Our simulated intervals cover only propagation from a driven Q pin to a D input. The two quantities can differ greatly.

Across all six method pairs on the primary probe there were **160 strict reversals, 25 overlaps and 109 preserved orders** out of 294 comparisons across assignments. The 49 Binary versus Skew comparisons form part of that total. The [full result](records/paths/results.json) preserves every pair and its comparisons against both static rules.

## Which candidate would we choose?

The registered decision uses a method per layout and subtracts the smallest delay of any method on that layout. Add the two excess delays for each matched draw. The units are a sum over two design decisions. The sum has no interpretation as a path through both blocks. A cost is forced positive when its lower bound exceeds zero.

On the primary probe, Skew is the strict fastest of four on the original layout in every case. On the exchanged layout, Direct is strictly fastest in 13, Signed in 11, and the other 25 cannot separate those two. Binary and Skew are each ruled out in all 49 exchanged cases. The static setup rule picks Skew and Signed. The static propagation rule picks Skew and Direct.

| Primary choice on original / exchanged | Forced loss out of 49 | Possible total excess per draw (ps) |
|---|---:|---:|
| Direct / Direct | 49 | 208.750 to 290.792 |
| Signed / Signed | 49 | 43.750 to 111.251 |
| Binary / Binary | 49 | 729.783 to 895.355 |
| Skew / Skew | 49 | 404.104 to 525.355 |
| Static setup | 13 | 0 to 35.001 |
| Static propagation | 11 | 0 to 30.001 |
| Pair winner, diagnostic | 49 | 194.999 to 260.355 |

**After seeing the results**, we also asked what it would cost to consider only the featured pair, always taking Skew then Binary. This extra rule was absent from the registration. It lost at least 189.999 ps relative to the setup choice and at least 194.999 ps relative to the propagation choice on each primary draw. Those differences use the same delay realization for both decisions. Independent extrema of separately computed costs would discard that dependence.

The [second reader](corners.py) takes the committed lane table, checks it against the pinned input and output records, and constructs the full set of 16 endpoint vectors for each layout. It pairs them in all 256 ways per draw. A chosen delay minus the minimum is monotone increasing in its own coordinate and decreasing in rival coordinates. In a paired policy difference the minimum cancels. Thus endpoints suffice for the extrema over these interval boxes. The 37,632 evaluations verify 882 registered decisions and retain the diagnostic in [a separate record](records/paths/corners.json). These boxes contain numerical uncertainty only.

## How to reproduce the counts

We replayed six archives containing 612 ngspice simulations and 819,978 time samples. For each of six path circuits there is one nominal draw, 24 global and 24 local draws, plus the first seed repeated in each varying group. Each of those 51 inputs per circuit ran at both numerical settings. All controls passed, and all required repeats reproduced. The largest difference in interpolated crossing time between resolutions was 304 fs. The decision uses the enclosing solver samples, with each interval taken over both settings.

```sh
# From the project root. The first command needs just Python and the committed files.
python3 -B characterization/variation/corners.py
python3 -B -m unittest -v characterization.variation.test_slices characterization.variation.test_comparison
python3 -B -m characterization.variation.slices --data-only
python3 -B -m characterization.variation.verify
python3 -B -m characterization.variation.comparison
# Full waveform replay with a complete main history and public evidence access
python3 -B -m characterization.variation.verify --raw --fetch
```

The [index](records/paths/index.json) binds each run to a Git object. The [workflow](../../.github/workflows/waveform-replay.yml) splits `path-draws` by assignment. The scope is a model at 1.20 V and 25 °C with fixed extracted interconnect, ideal Q ramps and stable side inputs. The global and local cards run separately. Identical seed numbers are bookkeeping, with no claim of shared physical mismatch between layouts. The test excludes capture, simultaneous unrelated switching, package effects and supply variation. The [stored-bit test](../monitor/) uses a different endpoint and different probes. Neither produces a manufacturing yield, a physical timing label or a verdict on all model-assisted designs.
