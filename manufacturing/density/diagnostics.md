# What changed when we actually added isolated metal?

**Every original is still on hold.** We made new GDS copies to answer a separate question. Could extra disconnected rectangles fix the four stand-alone density markers without altering the hierarchy, conductors or extracted devices? The first scan did so on six layouts. Combining alternate scans added a seventh. Moving and splitting rectangles added an eighth. The accepted rectangles and even the relevant minimum sizes depend on the integration policy.

[Placement conditions](placement.md) · [Code and readback checks](place.py) · [Adaptive refinement](refinement.md) · [Moving and splitting](local.md) · [IHP parameter discrepancy](conservative.md) · [Extraction experiment](../extraction/)

## Stand-alone M2 coverage

All numbers below are percentages of the full original block, rounded to four decimal places for display. The target is 35%. We compare integer areas. A dash means the design was outside that stage. The last column is the marker count after the last listed diagnostic. Each remaining marker is M2.j. The other three original markers disappear in all cases.

| Layout | Original | 25 nm scans | 5 nm mixture | Local moves | Remaining |
|---|---:|---:|---:|---:|---:|
| SV1 | 18.2040 | 31.1905 | — | — | 1 |
| Two-tile counter | 18.5956 | 30.1239 | — | — | 1 |
| Dual | 16.2374 | 33.0577 | 34.5268 | 34.7184 | 1 |
| Toggle, area | 14.7628 | 35.3093 | — | — | 0 |
| Toggle, delay | 18.9580 | 29.5173 | — | — | 1 |
| Practice | 14.4755 | 36.2310 | — | — | 0 |
| Plain | 14.3832 | 36.4859 | — | — | 0 |
| Ring | 14.6365 | 35.5298 | — | — | 0 |
| Two-tile phase | 15.9860 | 33.4352 | 34.9291 | 35.1266 | 0 |
| Four-tile phase, area | 7.0065 | 37.0048 | — | — | 0 |
| Four-tile phase, delay | 10.4231 | 37.0025 | — | — | 0 |
| One-tile AREA 0 | 14.9546 | 34.3086 | 35.8430 | — | 0 |

The [original bounds](README.md) rule out SV1, the two-tile counter and delay-optimized toggle under the stated rectangle model. A failed search alone proves no impossibility. The four-tile phase layout with a fanout failure retains that failure regardless of its density.

## Which assumptions change the outcome?

The alternate minimum of 2 µm and 600 nm inter-island spacing changes the geometric screen, even with just 420 nm wire clearance. The [parameter study](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49040133832) locked all three IHP parameter files and checked twelve small examples by independent enumeration. [Complete integer counters](conservative.json) give these upper bounds rounded upward, in percent.

| Fixed layout | Upper | Fixed layout | Upper |
|---|---:|---|---:|
| SV1 | 26.9402 | Counter | 25.4939 |
| Dual | 27.9637 | Toggle, area | 30.0345 |
| Toggle, delay | 25.9308 | Practice | 31.3706 |
| Plain | 30.8065 | Ring | 30.1757 |
| Two-tile phase | 28.1286 | One-tile AREA 0 | 30.8849 |
| Four-tile phase, area | 59.7799 | Four-tile phase, delay | 48.2797 |

Under this sensitivity assumption ten fixed blocks cannot reach the stand-alone 35% threshold by adding rectangles alone. Both four-tile layouts do reach it with the 25 nm strict scans. Only the area version also avoids the known electrical disqualifier. A larger shared die or a changed route would require fresh analysis. The evidence supports asking the integrator for the actual density boundary, the applicable rule interpretation and a qualified extraction route before spending on a larger tile allocation.

## Evidence chain

1. [The original copies](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49028116212) and [their independent build replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49034324164) agree on [all 12 receipts](diagnostics/manifest.json). Each additional shape is a 64-byte BOUNDARY on datatype 22. Removing one recorded interval must restore the complete original byte stream.
2. [The 26-candidate runs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49034316068) and [fresh replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49037685476) agree on [all three receipts](refined/manifest.json). The one-tile solution used 1,199 M2 rectangles and 2,403 islands across the four layers. Only M2 changed relative to the first diagnostic.
3. The [local optimization](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49039390596) started from the exact mixed result. The [receipts](local/manifest.json) retain all six update passes. The final M2 sets contained 2,439 islands for phase-two and 2,393 for dual. The latter still lacks 178.531645 µm².
4. Each trial re-read the layout, checked dimensions, layer areas and spacing, and ran the full stand-alone main, antenna, density and maximal decks on that copy. It repeated the hierarchical device comparison and two schematic fault controls. All three per-design comparison records matched the originals exactly. The 575 or 576 entries are category instances reported in this database, including repeated categories. They are not counts of independent rules.
5. The [offline checker](diagnostic_audit.py) verifies immutable manifests, identities, reference and negative comparisons, threshold arithmetic, control flags, marker classes and the absence of any release decision. The tool workflow is necessary to repeat computation on the geometry itself.

Run the first command on any offline checkout. The other commands need a fresh build directory, the pinned KLayout application plus Python database reader, and the IHP libraries named in the [workflow](../../.github/workflows/fill-demo.yml). An offline evidence bundle already has the Git objects, so omit the fetch option there.

```sh
python3 -m manufacturing.density.diagnostic_audit
python3 -m manufacturing.density.place --design all --fetch --check
python3 -m manufacturing.density.place --design all --fetch --check --refine
python3 -m manufacturing.density.local_tests
python3 -m manufacturing.density.place --design all --fetch --check --local
python3 -m manufacturing.density.conservative --fetch --check
```

The original and experimental designs have different metal. No result here qualifies a post-fill delay, rail voltage, fabrication submission, die-level window check or energy measurement. Freeze new forecasts if a qualified integration flow changes the circuit.
