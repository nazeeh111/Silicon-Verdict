# Input perturbation review package

**Engineering hold.** This is the AREA 0 implementation from the [one-bit study](../../characterization/toggle/). Its GDSII SHA-256 is `8c736d78654948580fbca71d943110939e1a15148bb8c2c9b765ee2841ffa3be`. No submission, payment or physical testing is authorized.

[Primary workflow ZIP](area.zip) · [Repeat workflow ZIP](repeat_area.zip) · [Both-run comparison](reproduction.json) · [Content-addressed reports](reports.zip)

## Verify

```sh
python3 -m manufacturing.probe
python3 -m manufacturing.probe --out build/probe-review
python3 -m manufacturing.probe --fetch --restore build/probe-restored
```

The first two commands use committed data. The third reconstructs both workflow archives and all 96 evidence files per implementation from four pinned public Git objects into a new directory. Each pair of archives can have different website snapshots. The exact hardening inputs and controller instructions are checked separately. The comparator found 80 of 96 archived outputs identical, with only timestamps, runtime and build identifiers accounting for the other 16. It preserved all GDS records and their order while zeroing the dates in 42 records. Raw GDS hashes remain distinct.

Extract the outer review ZIP, verify the published hash and its internal SHA256SUMS, then run `make` in `source/test`. The expected result is 29,005 checks. A public fork of that source directory has a manual digital hardening workflow. Keep the original action archive intact. A fresh build needs its own identity and review. The published pin names identify a shuttle macro and do not define a complete packaged chip.

The primary workflow reported minimum hold slack of about 82 ps under the 20 ns constraints. The tests checked 400 state elements against independent integer arithmetic and the two-ring step function. Four fault controls changed data, clock, clear or output. The effect of the actual input perturbation was also checked on the uncut gate netlist. The same raw RTL feeds [the FPGA demonstration](../../fpga/probe.md).

The [baseline manufacturing caveats](../README.md) apply. In particular, Netgen treated standard-cell internals as black boxes, and a separate Tiny Tapeout KLayout precheck supplemented the flow's enabled checks. The router ignored seven LEF58 definitions under DRT-0349. The PDN warning PDN-1051 also remains in the record. Seek integrator review of power, pads, signoff decks, package and clock path. Do not infer an approved waiver. The more conservative SDF envelope failed the four matched tests even though conditional timing looked favorable.
