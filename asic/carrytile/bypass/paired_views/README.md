# Can the two routed projects keep their own names?

Use these **review copies** to check the two version E builds side by side. They are still separate, unfilled macros. The library has two roots and no die placement. **HOLD for hardware and fabrication.**

* [Plan before recombination](https://github.com/nazeeh111/Silicon-Verdict/commit/66b1308bde161a74eced552c9f1902cf8c65a040) and [immutable input manifests](../pins.json)
* [File identities](identity.json), [zero-delay results](scans.json), [raw replies and edge counts](scans.bin.z)
* [Selector RTL and programs](../pair/), [issued timing inputs](../records/directions/), [outstanding physical checks](../release_check/)

## Why the internal names matter

Both original Verilog modules are named `tt_um_silicon_verdict`. In **each** flattened design, one tie-low instance has exactly the same name and 15 more use it as a prefix. The extracted net names, delay annotations and instance lists have to keep referring to those internal cells. Global replacement would change the experiment.

The two top names match the [earlier RTL rehearsal](../pair/). The slot numbers are logical choices in a testbench. They are not assigned addresses.

| Slot | Staged top | Lane 0 | Lane 1 | References in top GDS |
|---:|---|---|---|---:|
| 0 | `tt_um_sv_e_dn` | Direct | Neural | 15,254 |
| 1 | `tt_um_sv_e_nd` | Neural | Direct | 15,139 |

The reference counts include via structures. They are not counts of gates. In the [combined GDS writer](gds.py), a common name is allowed only for a matching structure. Discard the 24 bytes of structure timestamps when comparing the underlying records. All 40 shared definitions agree. The second layout also uses `sg13cmos5l_or4_1`. With two distinct roots that gives **43 structures**. Both orderings stay at their individual origins. Never flatten these two roots as if they had physical coordinates on one die.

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
