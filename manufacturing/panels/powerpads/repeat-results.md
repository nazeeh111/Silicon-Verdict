# Distinguishing a via enclosure change from extraction variability

**All eight exports matched the earlier SPICE text for their respective geometries. All four pairs of repeats changed intermediate records.** With or without separate fillers the smallest between-design edit count exceeded the largest within-design edit count by more than 20,000. The earlier prediction that the unchanged block would give identical intermediate records [remains false](README.md#retained-failure).

[Registered comparisons](https://github.com/nazeeh111/Silicon-Verdict/blob/ab252270128cc80a9618acc9051ad8cc1f50945b/manufacturing/panels/powerpads/repeat.md) · [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52095109061) · [Complete archive](https://github.com/nazeeh111/Silicon-Verdict/tree/a1ba1aaebcc2b916afa206c68a785b5832009ed0/audit/carrier27/contrast/reports) · [Orders, fingerprints and records](records/repeat/study.json) · [All decisions](records/repeat/analysis.json)

## Which changes repeat?

A is the original power landing geometry. B enlarges 91 enclosures. Each column below gives the number of capacitor rows in the top-level EXT file from one new Magic process on the same runner. Positions start at zero to match the archive. The counts include duplicates and zero values.

| Separate fill | Order | 0 | 1 | 2 | 3 |
|---|---|---:|---:|---:|---:|
| No | ABBA | 643,925 | 645,139 | 645,140 | 643,924 |
| Yes | BAAB | 637,708 | 636,543 | 636,540 | 637,714 |

Count a removal and an addition as two edits. For example the two bare A files differ in length by only one capacitor record. Their multisets differ by **45**. The independent reader replays all eight inventories from the two sorted anchors and the signed changes. It also checks each printed sum after grouping capacitor entries by unordered node pair. The other column includes every retained EXT record type apart from capacitor rows.

| Fill | Positions | Designs | EXT capacitor edits | Other edits | Changed endpoint sums | SPICE term edits |
|---|---|---|---:|---:|---:|---:|
| No | 03 | AA | 45 | 0 | 34 | 0 |
| No | 12 | BB | 29 | 0 | 22 | 0 |
| No | 01 | AB | 21,042 | 1,710 | 12,506 | 4,464 |
| No | 02 | AB | 21,035 | 1,710 | 12,501 | 4,464 |
| No | 13 | BA | 21,043 | 1,710 | 12,506 | 4,464 |
| No | 23 | BA | 21,046 | 1,710 | 12,508 | 4,464 |
| Yes | 03 | BB | 36 | 0 | 28 | 0 |
| Yes | 12 | AA | 29 | 0 | 24 | 0 |
| Yes | 01 | BA | 20,889 | 1,702 | 12,400 | 4,456 |
| Yes | 02 | BA | 20,884 | 1,702 | 12,397 | 4,456 |
| Yes | 13 | AB | 20,893 | 1,702 | 12,405 | 4,456 |
| Yes | 23 | AB | 20,890 | 1,702 | 12,403 | 4,456 |

The bare group gives a separation of 21,035 − 45 = **20,990 edits**. With fill the separation is 20,884 − 36 = **20,848 edits**. In every cross-design comparison the SPICE text and capacitor terms changed. The signed differences in sums of the exported entries (B minus A) reproduce **+2.19985 fF** without fill and **+2.02548 fF** with fill. Both predictions used earlier exports of these same geometries. They were repeat checks. Subtracting the sums alone would miss many changes.

The comparisons share files. Two repeats per geometry and balanced mean positions cannot establish a noise distribution, a cause of the variation or performance of a physical device. These file-level sums have no direct clock, energy or switched-load interpretation. Both designs remain on hold.

## Check all twelve comparisons

Use Python 3.12 from the repository root. The first two commands verify local records and challenge the checker with altered measurements. The last command reads all nine raw archive objects and checks each multiset, reported sum and fingerprint. Substitute `--raw` if the public Git object is already present.

~~~sh
python3 -B -m manufacturing.panels.powerpads.check_repeat
python3 -B -m unittest -v manufacturing.panels.powerpads.test_repeat
python3 -Bu -m manufacturing.panels.powerpads.check_repeat --fetch
~~~

The [clean replay](../../../.github/workflows/reproduce.yml) uses `process-power-replay`. A fresh experiment uses `process-extraction` and panel `power-carryflipbase`. Any new run gets its own record. Recreating an intermediate digest is a stricter requirement than reproducing the exported text.
