# A fixed-input comparison on two simulated iCEBreaker controllers

[Linux build and tests](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52393136247) · [Archived bytes](records/) · [Readback checker](readback.py) · [F register study](../../asic/carrytile/encoded/) · [Clock and equipment limits](../../docs/continuation.md)

These are **simulations only**. No board has been programmed or measured. The serial controller uses one 12 MHz clock on an iCE40UP5K SG48 model. Its purpose is to exercise a transaction, including errors and repeated reads. It cannot measure an ASIC clock period or infer a silicon failure rate.

## What to expect

| Saved image | Build host | First adder | Identifier | Logic cells | nextpnr clock estimate |
|---|---|---|---|---:|---:|
| [carrytile-8](records/carrytile-8/) | Linux x64 | Direct | F9 | 1,183 | 15.152 MHz |
| [carryfliptile-8](records/carryfliptile-8/) | Linux x64 | Neural | FC | 1,189 | 15.229 MHz |
| [host-check](records/host-check/) | macOS arm64 | Direct | F9 | 1,183 | 15.278 MHz |

Both orders invert up to eight low positions per lane. They share the same pin constraint file, two two-stage input synchronizers, 516 registers, one routing thread and seed 17. The two Direct-first bitstreams differ. They agree on the 2,074 controller transactions and ten RTL pin exchanges checked here. The reported clocks are router estimates from different builds. Treating their difference as device variation would be a mistake. The chosen seed does not establish that the host caused the difference.

The [Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52393136247) used commit `e6c1069bb6f2680db10296b8e1aed13950b11c5b`. The ten Linux files are the exact `ui/encoded/boards` members of artifact 18091028351, whose ZIP has SHA-256 `c52c237fc32ff6f98083905efbe4a94437064c34c166d228d4eda5d696a9e648`. Route reports retain the Yosys source suffix with the machine-specific directory removed. The raw controller bytes are unchanged. The Mac comparison keeps a separate image and timing report, and references the identical Linux serial vectors. An interrupted local decode left no complete saved pin log for the Mac image. A [clean rerun](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52399741401) reproduced both Linux images byte for byte. It independently decoded and simulated all three saved images. The two Direct-first images returned identical results on the ten pin exchanges.

## Run without equipment

From the checkout use Python 3.12 or newer. Only the last two commands require the pinned October 25, 2026 OSS CAD Suite. Each build directory must be new for an independent synthesis. Passing an existing folder to the builder verifies completed records there.

```sh
python3 -B -m fpga.encoded.readback
python3 -B -m unittest -v fpga.encoded.test_controller fpga.encoded.test_readback
python3 -B -m fpga.encoded.build both --out build/f-boards
python3 -B -m fpga.encoded.readback --simulate --compare build/f-boards
```

The last command unpacks and repacks every bitstream, checks exact byte identity, decodes the routed logic with IceStorm and runs the original UART pins through Icarus. It also compares the fresh build's session and pin frames against the saved bytes. A new image hash is reported independently of a functional match.

## Scope of the readout

Each Linux build exercises two diagnostic requests, 1,816 controlled transactions and one request for every setting byte. The session checker covers all 2,074. The slower pin-level checks use nine selected requests and one deliberate repeat on both the RTL and the decoded image. There are nine negative controls at session level and five at each pin level.

The serial controller holds C1 through four rising edges. The ASIC stopped reader uses two. Therefore both report status F4 after capture, but the extra-edge counter is two on the serial controller and zero for the stopped ASIC. The frame includes 19 selected bytes. It omits the two unused words and the full reverse scan. The independent [reader](test_readback.py) checks the command echoes and checksums, recomputes both results from the raw loads, compares every common post-capture byte with the gate archive and separately checks those counters. No timing or energy observation is created.
