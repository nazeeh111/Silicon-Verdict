# How often does the direction of a wire change depend on the fill geometry?

Changing the detached fill choice reversed the sign of the extracted load change on **321 of 6,259 result wires**. A further 362 moved into or out of an exact tie with bare. Both fills reduced the sum of printed capacitor values on every layout. This is an analysis of two sets of extracted models at fixed placements. No fabricated capacitance, energy or delay has been measured.

[Original hypotheses](../panels/strict-extraction.md) · [Geometry checks](../panels/repeated-results.md) · [Exact results](fill-comparison.json) · [Independent reconstruction](compare_fills.py)

## Matched comparison

The population is the union of arithmetic and bypass wires on all 3,264 directed timing paths per layout, with reference paths included in the path count. A wire in the union counts once per layout. The arithmetic and bypass subsets overlap. A clock net and a reference net are also reported in their own populations. The four placements are two density targets and two lane orders derived from the same eight-lane controller. These are dependent circuits. A wire count is not a chip sample size.

For each layout the first detached proposal was compared with the strict copy selected by the [scan protocol](../panels/strict-extraction.md). The 64% layouts use the merged two-scan positions. Both 60% layouts use the extra reflection passes. The first 60% exchange scan still has its failed density check. The 64% exchange still violates fanout. Its rows document a rejected implementation.

| Placement | Result wires | Opposite signs | To or from zero | Strict lower than first | Same | Strict higher |
|---|---:|---:|---:|---:|---:|---:|
| 64% original | 1,548 | 9 | 6 | 116 | 1,321 | 111 |
| 64% exchange, excluded | 1,577 | 122 | 174 | 391 | 467 | 719 |
| 60% original | 1,556 | 49 | 30 | 301 | 994 | 261 |
| 60% exchange | 1,578 | 141 | 152 | 404 | 409 | 765 |
| All placements | 6,259 | 321 | 362 | 1,212 | 3,191 | 1,856 |

Define a change as the isolated-fill effective capacitance minus the corresponding bare value, with the same floating-node charge constraints. Exact rational elimination uses the decimal exports. The last three columns compare the two effective capacitances directly. The first two count changes of category relative to bare. Excluding the 64% exchange gives 199 opposite signs on 4,682 result wires. The exclusion does not establish independence.

| First change relative to bare | Strict lower | Strict equal | Strict higher |
|---|---:|---:|---:|
| Lower | 3,575 | 252 | 196 |
| Equal | 54 | 963 | 9 |
| Higher | 125 | 47 | 1,038 |

Opposite signs also occur on 37 of 692 reference wires and 8 of 164 clock wires. They cannot be added to the result count. Neither the counts nor the exact passive reductions describe an input waveform, path delay, supply current or switching energy.

## Extraction controls

The next table uses the sum in fF of all listed SPICE capacitors. Each value is relative to the same bare GDS on that row. These totals are a diagnostic of the export. Summing coupling terms is a different operation from reducing the network at an individual conductor.

| Placement | First fill | Strict fill | Strict drawing control | Bare intermediate cap rows, first → strict |
|---|---:|---:|---:|---:|
| 64% original | −273.91747 | −275.69518 | +15,659.77815 | 1,677,602 → 1,677,597 |
| 64% exchange, excluded | −373.25402 | −320.97316 | +15,341.76727 | 1,687,366 → 1,687,358 |
| 60% original | −237.45693 | −245.90244 | +15,668.16297 | 1,643,159 → 1,643,172 |
| 60% exchange | −333.15517 | −287.48435 | +15,515.67799 | 1,663,685 → 1,663,674 |

All four sign predictions held, as did the prediction that the two isolated fills have different numeric capacitor multisets. The drawing control intentionally uses the wrong polygon purpose. Never substitute it in a design. The first and strict evaluations have matching process and extractor revisions, powered netlists, bare GDS, bare SPICE text, capacitor multisets, projected bare networks, transistor mappings and path memberships. **Intermediate files differ.** The counts above are from Magic before SPICE export. This comparison establishes reproduction at the final export. It does not explain the intermediate differences.

## Reproduce

The compact audit checks the interface between the two runs, receipt identities, signal order, group membership, exact fractions, both marginal distributions and every change of sign. Run it from the repository root.

~~~sh
python3 -B -m unittest manufacturing.loading.test_compare_fills
python3 -B -m manufacturing.loading.compare_fills
~~~

For the full comparison, open the archived graphs and re-solve all eight passive networks from the two cohorts. The commands fetch only missing Git evidence. Repeating them from an existing populated checkout uses the same pinned commits.

~~~sh
python3 -B -m manufacturing.loading.compare_fills --fetch
python3 -B -m manufacturing.loading.networks --joint --fetch --solve
python3 -B -m manufacturing.loading.networks --strict --fetch --solve
~~~

Each of the eight reports was also rebuilt from the original triplet of archived SPICE texts. The matching `network-receipt.json` in [each layout folder](carry/) identifies its public build. Electrical qualification still requires the organizer's integrated geometry and a supported post-fill extraction and timing flow. All material remains on hold.
