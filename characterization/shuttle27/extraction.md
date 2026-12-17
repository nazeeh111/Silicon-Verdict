# Why the same extracted circuit can have a different intermediate file

Changing from the project PDK to the 27a carrier fork reproduced **all six SPICE exports exactly**. The tracked intermediate file differed on all six layouts. On the same machine, invoking the same revision again also changed intermediate entries in all 12 repeat pairs. The disagreement alone cannot identify a PDK effect.

[Source comparison](technology.json) · [First protocol](process.md) · [First outcomes](records/process.json) · [Repeat registration](contrast.md) · [All repeats](records/contrast.json)

## What was compared

The [original macro PDK](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/e73adb4045731ddec21634146d536380057f6a26) is A. The [carrier fork](https://github.com/TinyTapeout/IHP-Open-PDK/tree/04d45a1494e8f6d3337971e7105ee6b456ad9d38) is B. The CMOS5L directory increased from 1,125 to 1,136 tracked files or links with 23 new or changed paths. In both process trees the CMOS5L and SG13G2 DRC and LVS directories agree, as do the two standard-cell transistor library files. Selected Python support and Magic output-mapping files differ. The checkout test binds Git modes, object IDs, individual file bytes and symbolic link text under ten selected paths. All checks use the original streams locked by the review kits.

Each of [two](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49871843434) [builds](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49871938484) used the carrier PDK with KLayout 0.30.14. The two original macros still show M2.j, M3.j, M4.j and TM1.c. The selected edge-four and fine-exchange4 copies have no markers in these block checks. The complete device comparisons match their upstream results. All four reference comparisons passed, while substituting a flip-flop or changing a transistor width failed on all four. The drawing controls change the purpose of the added polygons. They test extraction sensitivity only.

For all six streams, the final SPICE text SHA-256, printed capacitor endpoints, values and multiplicities agree with the upstream records. The total counts differ across the bare, filled and drawing geometries. The upstream and fork agreement holds only **within each geometry**. The first comparison contained 1,494,054 capacitor entries across six exports, including zero entries. The discrepancy was in an earlier representation. Magic's top-level EXT capacitor row count changed by −5, −4 and +22 for the original assignment and −3, +4 and +13 for the exchange, in bare, filler, drawing order.

## A repeatability control

The [follow-up freeze](https://github.com/nazeeh111/Silicon-Verdict/commit/913521a1b232c0cb49a91411d686c818e39e622d) fixes one Magic build, one worker per assignment, four fresh processes per geometry and complementary orders. It covers [the original](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49963903658) and [the exchange](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49963913395). Each distance counts every removed or added capacitor line in the top-level EXT multiset. A changed value can contribute two edits. Zero and duplicate terms stay in the count. Across is the mean of all four cross-revision distances. The last column subtracts the mean of the two within-revision distances from Across.

| Assignment | Stream | Order | Within A | Within B | Across | Difference |
|---|---|---|---:|---:|---:|---:|
| Original | Bare | ABBA | 40 | 39 | 35.5 | −4 |
| Original | Filler | BAAB | 25 | 25 | 28 | +3 |
| Original | Drawing | ABBA | 364 | 350 | 329.5 | −27.5 |
| Exchange | Bare | BAAB | 25 | 33 | 28 | −1 |
| Exchange | Filler | ABBA | 30 | 32 | 26 | −5 |
| Exchange | Drawing | BAAB | 315 | 348 | 325.5 | −6 |

Every repeat of the original bare GDS under A gave 581,788 capacitor rows. Comparing the two multisets reveals 40 edits despite those identical totals. The same principle applies to rewritten endpoint pairs. Summing printed intermediate values with exact arithmetic by unordered endpoint leaves 14 to 280 changed sums per comparison across all 36 comparisons. All other tracked record types were unchanged. The counts compare programs, with overlapping comparisons within each block. There is no inference about independent device variation.

The [second reader](check_contrast.py) reconstructs all 24 intermediate inventories and recomputes the 36 differences independently from signed changes relative to the first record. It verifies the raw SPICE files again. All 24 exports match the respective prior full-text and term digests. The checks do not establish equivalence of the full PDKs, waived density, final timing, model accuracy or a submission-ready design.

## Check the result

From a full clone use Python 3.12 or newer. The first four commands use the checkout alone. The last two fetch archived raw evidence for both comparisons, including the earlier upstream networks.

~~~sh
python3 -B -m characterization.shuttle27.technology
python3 -B -m characterization.shuttle27.check_process
python3 -B -m characterization.shuttle27.check_contrast
python3 -B -m unittest characterization.shuttle27.test_process characterization.shuttle27.test_contrast
python3 -B -m characterization.shuttle27.check_process --fetch
python3 -B -m characterization.shuttle27.check_contrast --fetch
~~~

Replace `--fetch` with `--raw` if the evidence commits are available in the local Git database. The [manual build](../../.github/workflows/reproduce.yml) accepts stages `process-carrier27` and `process-extraction` for panels `four` and `exchange4`. It installs the exact layout toolchain, checks both PDK revisions and starts from the authenticated GDS. Expect a new intermediate fingerprint when running Magic again. Keep the new measurements of software behavior separate from these archived runs.
