# Can the two routed projects keep their own names?

Use these **review copies** to check the two version E builds side by side. They are still separate, unfilled macros. The library has two roots and no die placement. **HOLD for hardware and fabrication.**

* [Plan before recombination](https://github.com/nazeeh111/Silicon-Verdict/commit/66b1308bde161a74eced552c9f1902cf8c65a040) and [immutable input manifests](../pins.json)
* [File identities](identity.json), [zero-delay results](scans.json), [raw replies and edge counts](scans.bin.z)
* [Selector RTL and programs](../pair/), [issued timing inputs](../records/directions/), [outstanding physical checks](../release_check/)

## What passed

**[Standalone rerun](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52425161683)** · The [92-file download](../../../../docs/downloads.md#inspect-both-routed-designs-without-cloning) was rebuilt and checked member by member. A [native Windows extraction](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52425161683/job/162170736318) passed and rejected an extra directory. The [layout reader in a separate environment](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52425161683/job/162170736423) reproduced the complete geometry receipt and both controls. The [Linux timing and gate test](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52425161683/job/162170736041) ran the original and renamed files separately for every setting, including the four masked queries. All **30 fresh pairs** matched after clock-owner normalization. All six functional cases produced the concatenated SHA-256 `44a709fad957b9758bfc7f4b55ec32b89452a89548111c768c3e605e79cf656a`. These runs used the same physical designs as the earlier comparison.

The [Linux replay at 7bf1a422](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52403561338) ran the two named-view jobs. Its unrelated original paired experiment was disabled by the input selection. The [layout comparison](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52403561338/job/162097850024) found zero polygon difference on **17 layers per macro**. The checks of 10,851 and 10,601 text labels respectively cover strings, origins and multiplicities. A new shape and a new label in separate in-memory controls each caused rejection. Two executions produced the same report digest, `2fdf0fbb084509769ff323a385cfb3ee11ce85bdcfcfce0e00d1a13928e5f66d`.

In the [timing comparison](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52403561338/job/162097849781), **6,144** directed opportunities and all unsplit and tap reports reproduced. For each of the 360 changed JSON reports only the two input clock owner fields per check changed. Timing values and internal pin identities matched byte for byte. All 142 register endpoints in each condition had positive unrestricted setup and hold slack. The following table reports the minimum slack in each check for the original 125 ns constraint with 250 ps uncertainty. These are static timing results.

| Order | Corner | Setup (ns) | Hold (ps) |
|---|---|---:|---:|
| Direct first | Fast | 87.025853 | 126.594 |
| Direct first | Typical | 68.601914 | 320.564 |
| Direct first | Slow | 34.837143 | 670.564 |
| Neural first | Fast | 86.993872 | 131.382 |
| Neural first | Typical | 68.553042 | 326.665 |
| Neural first | Slow | 34.756411 | 676.376 |

There were 14 unannotated clock-load drivers per condition (`clkload0/Y` through `clkload13/Y`), unchanged from the originals. There were no partially annotated drivers. This does not establish that every physical conductor has a model. The results cannot qualify an internal clock, the shared supply, the selector or new fill.

**Recover the evidence without rerunning OpenSTA.** The [stored receipt](timing.json) has SHA-256 `86fc025b84ed3f3a8e03004c5563cf8b1c85497a1e612d836148c500fe4e91cc`, published in the timing job. The [separate reader](recover.py) uses only the archived pre-rename reports and the definition of the two new names. It identifies clock owners by parsing the old JSON, verifies the count and position of every original top name, and predicts the entire receipt. It agreed with the Linux digest exactly. This is a reproduction of the evidence for the same designs.

```sh
python3 -B -m asic.carrytile.bypass.paired_views.recover --fetch
```

## Why the internal names matter

Both original Verilog modules are named `tt_um_silicon_verdict`. In **each** flattened design, one tie-low instance has exactly the same name and 15 more use it as a prefix. The extracted net names, delay annotations and instance lists have to keep referring to those internal cells. Global replacement would change the experiment.

The two top names match the [earlier RTL rehearsal](../pair/). The slot numbers are logical choices in a testbench. They are not assigned addresses.

| Slot | Staged top | Lane 0 | Lane 1 | References in top GDS |
|---:|---|---|---|---:|
| 0 | `tt_um_sv_e_dn` | Direct | Neural | 15,254 |
| 1 | `tt_um_sv_e_nd` | Neural | Direct | 15,139 |

The reference counts include via structures. They are not counts of gates. In the [combined GDS writer](gds.py), a common name is allowed only for a matching structure. Discard the 24 bytes of structure timestamps when comparing the underlying records. All 40 shared definitions agree. The second layout also uses `sg13cmos5l_or4_1`. With two distinct roots that gives **43 structures**. Both orderings stay at their individual origins. Never flatten these two roots as if they had physical coordinates on one die.

## Take both layouts to a lab

[Download the complete comparison](../../../../docs/downloads.md#inspect-both-routed-designs-without-cloning) for a standalone offline replay. The [tool guide](portable/) describes the layout, selector and timing checks. The inventory includes the RTL kit, two original OASIS files, all 32 renamed views, the combined GDS, pinned cell models, ten Tcl programs and the raw selector evidence. This is a review copy of isolated macros.

From a shallow checkout, `python3 -B -m asic.carrytile.bypass.paired_views.portable.make` verifies the download and runs its reader in an empty temporary directory. To regenerate every member from the original inputs, populate the pinned library cache as described below and add `--rebuild --fetch`. Regeneration compares the expanded bytes so that a different zlib compressor cannot hide a change to the evidence. The [published file digest](portable/issued.json) also checks the exact distributed ZIP.

## Reproduce

From the repository root use Python 3.12 or later. Start with these offline checks. No simulator, PDK, Git history or hardware is needed.

```sh
p=asic.carrytile.bypass.paired_views
python3 -B -m "$p.gates"
python3 -B -m unittest -v "$p.test_views"
```

To rebuild the unplaced copies, the following commands read only the selected design files and published manifests from the two original Git commits. `--fetch` retrieves the two exact commits into a temporary bare repository. Omit it when both are local. Use a new output directory. Checking a saved copy compares both the file inventory and all bytes. Keep these outputs separate from any submission.

```sh
python3 -B -m "$p.stage" --fetch --out build/aliases
python3 -B -m "$p.stage" --fetch --verify build/aliases
```

Each root has **16 reversibly changed views**. These include the GDS, abstract LEF, routed Verilog, nominal SPEF, DEF, two other gate netlists (one powered), hierarchy JSON, SDC, SPICE and three pairs of Liberty and SDF files. The checker restores exact source bytes including timestamps. The original ODB database and OASIS stream stay pinned as original-only inputs. This is independent of the separate OASIS rebuild below. The new `both.gds` is 3,033,882 bytes with SHA-256 `70dcc4468e16e7273eaff949611a3c4451f64ef30207262f1ed67b12621e1b7a`.

### Test the renamed gate netlists

Install Icarus Verilog. The [CI toolchain](../../../../scripts/ci-toolchain.sh) pins the Linux x86-64 distribution. The [library checker](../../../../characterization/library.py) reads its own digest inventory. Use a checkout with those library files cached or run the first command to fetch them.

```sh
python3 -B -m scripts.prime_libraries
python3 -B -m "$p.gates" --simulate
```

The original stopped-clock testbench connects both issued gate netlists under their new names. It checks inactive outputs, bidirectional pads, clock isolation, and the selected result across the two read scans. Each of 2,400 alternating transactions contains 108 byte reads and 124 clock-monitor steps. The baseline yields **259,200 matching bytes** and 19,200 rising edges at each model input. The full response digest is `8f820a7902b873ea21d6b63eafa7cd43a01538e368d3dc2ad1b0ebc899dc81db`.

Each planted fault uses eight transactions. Offsets count from zero within that case.

| Fault | Wrong bytes of 864 | First wrong byte | First differing clock step |
|---|---:|---:|---:|
| Crossed selectors | 64 | 486 | None |
| Both requests sent to 0 | 32 | 594 | None |
| Both requests sent to 1 | 32 | 486 | None |
| Third firing edge | 2 | 79 | 69 |
| Pulse during a stopped read | **0** | None | 70 |

That last comparison explains why the operator needs a separate clock witness. A correct scan does not prove the absence of extra pulses. The archive is a zlib stream. Read the baseline then the five faults in table order. Within each case take all returned bytes first and all one-byte edge counts second. The fixed case lengths are independently set in [gates.py](gates.py). No physical delays, pad isolation, carrier routing or operating limits were measured.

### Independent checks

Use the [manual paired workflow](../../../../.github/workflows/paired.yml) with `named_views` selected, or run these commands in a fresh checkout with the specified tools. Write to new directories. The geometry command targets KLayout 0.30.14. The timing command uses the project build of OpenSTA 3.2.0 and the pinned IHP files above.

```sh
python3 -B -m "$p.geometry" --fetch --out build/independent
python3 -B -m "$p.sta" --sta build/timing-tools/bin/sta --report build/timing.json
```

KLayout reads the two original file formats, regenerates OASIS under each new name and reopens it. The test requires empty polygon differences and identical text strings, positions and multiplicities on each layer of each root. It introduces a polygon and a label separately as negative controls. This is a geometry comparison. It cannot clear the four original density markers. OpenSTA compares setup, hold, unconstrained paths, pulse checks, parasitic annotation and the original directed queries across all six conditions. The [first comparison](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52400901871) stopped at the unrestricted `echo.json` file. OpenSTA prints the owning module at the first source and destination clock pin on every path. The replacement check constructs the expected stream from the parent. It changes only the two top cell values with empty instance and input pin `clk` per check. All other report bytes, including internal cell names, ordering, time digits and the entire non-JSON reports, must match exactly. This predicts 24 changed unrestricted JSON reports and 336 arithmetic JSON reports. These checks concern the two issued, isolated designs. The combination still requires an assigned carrier, legal boundaries and fill, verified power and clock transfer, integrated extraction, timing and foundry checks, and explicit approval for fabrication.
