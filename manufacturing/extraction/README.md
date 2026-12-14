# Does the public capacitor extractor respond to fill?

**The answer depends on geometry.** The extractor gives the filler nodes zero self terms in our fixtures. On a single plane their addition leaves the capacitor list unchanged. Between overlapping conductors on different planes the direct term falls, and all three routed capacitor lists change with fill. These responses cannot determine the influence of floating metal on a manufactured chip.

[Study design](plan.md) · [Macro plan](macro.md) · [Fixture data](probe.json) · [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49036807657) · [Reproduction job](../../.github/workflows/metal-pex.yml)

## Fixed setup

The [IHP input mapping](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.tech/magic/ihp-sg13cmos5l-cifin.tech#L1168-L1174) recognizes filler. Its [metal aliases](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.tech/magic/ihp-sg13cmos5l.tech#L315-L319) and [capacitance equations](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.tech/magic/ihp-sg13cmos5l-extract.tech#L218-L224) distinguish drawing types. We ran [Magic 8.3.715](https://github.com/RTimothyEdwards/magic/tree/2d29aa6a8c54efd5b146f0a47826a9c10341e43c) with the original PDK and [one script](probe.tcl). The [extractor](https://opencircuitdesign.com/magic/commandref/extract.html) used the ngspice style, coupling enabled and a zero capacitor threshold for [SPICE export](https://opencircuitdesign.com/magic/commandref/ext2spice.html).

For each layer, two parallel conductors flank an empty channel. The two interventions put the same twenty rectangles into the channel on GDS datatype 22 or 0. The first three columns count nonempty capacitor entries. The last two columns are per-fixture values with and without datatype 22. No direct TM1 trace-to-trace capacitor was reported in either case.

| Layer | Bare | Filler | Drawing control | Mutual (fF) | Per trace to substrate (fF) |
|---|---:|---:|---:|---:|---:|
| M2 | 3 | 3 | 82 | 1.19240 | 7.08038 |
| M3 | 3 | 3 | 82 | 1.26552 | 5.56190 |
| M4 | 3 | 3 | 82 | 1.27204 | 4.91065 |
| TM1 | 2 | 2 | 81 | absent | 17.46480 |

The first [run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49036488044) failed our version check. Magic prints its patch number as a revision. We corrected the banner check and required explicit process, extraction-style and completion messages. The rerun retained two diagnostic lines per fixture.

## Separating direct coupling from other paths

The [vertical control](stack.md) places the named 4 by 100 µm traces above one another. One 4 µm square covers 4% of their overlap. Sixteen squares cover 64%. With a 100 µm lateral offset there is no overlap with the filler. The [direct entries](stack.json) in fF agree with the bare term times the uncovered fraction within 0.000005 fF. This is consistent with [the extractor's treatment of intervening planes](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.tech/magic/ihp-sg13cmos5l-extract.tech#L149-L157). This test followed our first look at the two larger routed designs.

| Conductors | Middle | Bare | One | Sixteen | Offset | Drawing, direct | Drawing, reduced |
|---|---|---:|---:|---:|---:|---:|---:|
| M1/M3 | M2 | 9.24880 | 8.87885 | 3.32957 | 9.24880 | 3.32957 | 13.01955 |
| M2/M4 | M3 | 9.24880 | 8.87885 | 3.32957 | 9.24880 | 3.32957 | 13.22292 |
| M3/TM1 | M4 | 7.72360 | 7.41466 | 2.78050 | 7.72360 | 2.78050 | 10.49206 |

**A direct entry can give a different answer from the entire exported network.** On all three layers the direct term is identical for centered filler and drawing. Filler generates three capacitor rows. The drawing control generates 66, including paths through the islands. To quantify the distinction we made an exploratory reduction after seeing the entries.

For this control only, treat each printed capacitor as a linear element. Keep LOW, HIGH and substrate as terminals. At zero incremental island charge, eliminating an island k adds C(i,k) C(k,j) divided by the sum of its incident capacitances to the edge between each pair of remaining neighbors i and j. [Kron reduction](https://arxiv.org/abs/1102.2950) applies this Schur complement to a weighted graph. The [solver](network.py) uses exact fractions in two elimination orders. It reconstructs every node potential, checks zero internal charge and verifies terminal charge at all three unit excitations against the unreduced circuit. We also compare the EXT and SPICE entries by node pair. This analysis uses the precision of the printed values. A missing pair term is represented as zero in [the CSV](networks.csv). It cannot exclude an unreported physical coupling. The drawing result is neither a correction for datatype 22 nor a measurement. See [Kurokawa et al.](https://globals.ieice.org/en_transactions/fundamentals/10.1093/ietfec/e88-a.11.3180/_p) for earlier work on extracting circuits with floating fills.

## What changed on the routed designs?

The [plan](macro.md) selected three GDS pairs. Removing every added rectangle recovered the original stream byte for byte. The positive control changes only the added datatype to drawing. Each cell below gives **positive / printed zero** entries in the exported SPICE capacitor multiset. No negatives or unparsed values occurred. X is the subcircuit invocation count, constant across each row. It is not a transistor count.

| Design | Added nodes | X | Bare | Filler | Drawing control |
|---|---:|---:|---:|---:|---:|
| SV1 | 4,247 | 35,464 | 272,838 / 237,310 | 268,039 / 235,839 | 378,707 / 332,509 |
| Area toggle | 4,472 | 33,138 | 198,718 / 163,392 | 195,255 / 161,922 | 307,000 / 249,729 |
| AREA 0 accumulator | 2,403 | 16,804 | 108,100 / 93,097 | 106,178 / 92,133 | 163,209 / 139,336 |

In each layout the increase in top-level nodes equaled the number of added datatype 22 rectangles. The counts also agreed by fill layer, and all identified filler nodes had a printed zero substrate term. We did not resolve an individual rectangle to a specific node. The number of SPICE entries fell by 6,270, 4,933 and 2,886 respectively. The [full artifact audit](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49227983146/job/151444863975) checked all 3,703,311 entries. For SV1 the intersection of the bare and filler lists contained 428,453 identical normalized rows. After removing net names and keeping only value tokens, the intersection reached 482,569 of 510,148 bare and 503,878 filler rows. The difference persists under renaming. The [intersection records](counts.json) preserve multiplicity and give counts unique to bare, common, and unique to the modified list, in that order. They do not identify equivalent nets or infer a direction of delay change.

The [first](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49037678978) and [second](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49218282131) attempts ended at the original time limit after six views. Those six exported capacitor digests agreed with the [first complete run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49222091259). Top-level intermediate EXT digests varied. For example the three raw SV1 bare cap counts were 1,292,555, 1,292,562 and 1,292,565. The SPICE total was always 510,148. We retain the [separate reproducibility questions](repeat.md). Every macro log had six warning-related lines, including resource and unit messages and warnings on two decoupling cells. These do not constitute signoff.

## Did every file reproduce?

The [strict retry](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49227983146/job/151444864393) failed. All nine SPICE capacitor digests and value digests matched the first complete run. All nine tracked top-level EXT digests differed. Counts of cap records changed by −1, +3, −1 on SV1, +7, −12, −12 on area toggle and +6, −7, −24 on AREA 0, each ordered bare, filler, drawing. The [retry rows](retry.json) reconstructed from the printed JSON match the run's full macro SHA-256 beginning `286055f735695495`. Replaying them checks that these failures were preserved. It does not turn the failed comparison into a success.

## Same inputs, two fresh processes

The [registered comparison](repeat.md) used separate Magic processes for each view. Each of the nine layout and intervention combinations was extracted twice in [one job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49228616991). Both passes reproduced the full normalized SPICE capacitor lists from the first complete run. The first pass also recounted all 3,703,311 exported entries. The second pass required direct byte equality between each pair of lists. Every strict comparison of the tracked top-level EXT records failed.

The [pair records](duplicate/repeat.json) distinguish the first and second cap counts from their multiset intersection. The final column counts distinct unordered endpoint pairs whose sums of **printed** EXT values changed after coalescing parallel entries. A pair is counted separately in each view.

| Block | Intervention | First only | Common | Second only | Changed sums |
|---|---|---:|---:|---:|---:|
| SV1 | Bare | 44 | 1,292,528 | 37 | 57 |
| SV1 | Filler | 37 | 1,280,705 | 36 | 55 |
| SV1 | Drawing | 339 | 1,650,650 | 330 | 515 |
| Area toggle | Bare | 16 | 845,011 | 16 | 24 |
| Area toggle | Filler | 18 | 836,379 | 14 | 26 |
| Area toggle | Drawing | 221 | 1,209,393 | 214 | 336 |
| AREA 0 | Bare | 16 | 537,198 | 15 | 23 |
| AREA 0 | Filler | 24 | 533,742 | 22 | 29 |
| AREA 0 | Drawing | 141 | 726,226 | 157 | 227 |

All 725,186 tracked non-cap records in the first extraction had a counterpart in the second, with no extras on either side. Even in the area-toggle bare case, the same total record count concealed changes. The largest absolute value on an unmatched cap row was 2.76446 × 10⁻¹³ in the printed EXT scale. This is a diagnostic about the intermediate representation. No tolerance, numerical cause, physical error or circuit delay follows from it. The [retained evidence](https://github.com/nazeeh111/Silicon-Verdict/tree/d0d6c96260070d9b88f8cb2cfa58fdc79fb927bc/audit) contains the pair summaries. Full intermediate files can be regenerated, and the exact unmatched rows may change.

## Checks

```sh
python3 -m manufacturing.extraction.audit
python3 -m manufacturing.extraction.network
python3 -m unittest manufacturing.extraction.test_scope -v
```

The offline audit regenerates all 27 fixture GDS byte strings, verifies the printed node and capacitor lists, reproduces the reduced table and checks the nine [routed summaries](macro.json) against the [public manifest](https://github.com/nazeeh111/Silicon-Verdict/tree/72328c2418e773479ed16c508e69f9fd09a9df87). These summaries commit to the full routed lists by digest. For all entries run [the workflow](../../.github/workflows/metal-pex.yml) with `check=true`. The optional `duplicate` performs a second extraction, and `strict_ext` additionally requires the exact intermediate receipt. Use `original` only while GitHub retains the original full ZIP. With that ZIP locally, run `python3 -m manufacturing.extraction.full --archive path/to/archive.zip`. No raw logs or equipment files are needed.

[OpenRCX](https://openroad.readthedocs.io/en/latest/main/openroad/rcx/README.html) works on a routed database. Extra boundaries added only in GDS cannot change an existing SPEF. The drawing experiment is a sensitivity control. Treating it as an approved way to model floating fill would require separate validation. Before release, get an integrated fill treatment, run qualified extraction and timing on the same design and re-evaluate the frozen comparisons.

## Read all original capacitors after artifact expiry

The [retained public ZIP](https://github.com/nazeeh111/Silicon-Verdict/blob/a67dd5505889710031ef9237d9e568c9f4cd523f/audit/capacitors.zip) is the original 23,963,086-byte GitHub Actions export with SHA-256 `2b69d5e1d00214430b86a12923ed8ce34be86abdc1d4c2ed587d6ee5e4815c6b`. The [preservation run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49242480160) checked the pinned first manifest, all twelve ZIP members, every capacitor row, the nine value lists and both intersections per intervention. The three summaries and nine normalized lists contain no physical test observations.

On a new clone use `python3 -m manufacturing.extraction.archive --fetch`. In a clone from the public release bundle use `python3 -m manufacturing.extraction.archive` without network access. Both commands verify the same evidence object and recompute [counts.json](counts.json). Use `--save capacitors.zip` to retain a local copy under a new name. The original temporary artifact is no longer needed for these checks.
