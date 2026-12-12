# Does the public capacitor extractor respond to fill?

**On the two-wire fixtures, the filler nodes appear in the extracted layout with zero capacitance.** Adding them leaves the capacitor list unchanged. Reclassifying only the new shapes as conductors changes it on every layer. This is a test of an extractor view. It says nothing about the physical capacitance of floating metal.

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

## Checks

```sh
python3 -m manufacturing.extraction.audit
python3 -m unittest manufacturing.extraction.test_scope -v
```

The offline audit regenerates the twelve GDS byte strings, verifies all raw node and capacitor lists and their identities, checks the twenty additional nodes and rejects missing controls. A fresh [workflow](../../.github/workflows/metal-pex.yml) builds the extractor from the fixed upstream revision and compares its outputs. The workflow never programs hardware or submits layouts.

[OpenRCX](https://openroad.readthedocs.io/en/latest/main/openroad/rcx/README.html) works on a routed database. Extra boundaries added only in GDS cannot change an existing SPEF. The drawing experiment is a sensitivity control. Treating it as an approved way to model floating fill would require separate validation. Before release, get an integrated fill treatment, run qualified extraction and timing on the same design and re-evaluate the frozen comparisons.
