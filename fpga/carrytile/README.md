# Replay the one-tile experiment over a serial port

The six UP5K images let a lab rehearse the [two-adder experiment](../../asic/carrytile/) with the same operand loads, launch tokens and read addresses. The host checks the 19 returned bytes against an arithmetic model. Both the image and the prediction are identified by SHA-256. See the [wire format and build procedure](board.md).

**Evidence so far** comes from simulation, static FPGA routing reports and software loopback. No board was programmed. Timing on the iCEBreaker controller cannot rank the ASIC adders. The FPGA version uses functional aliases for the ASIC delay cells.

The [paired schedule guide](joint.md) maps 13,648 requests per controller to the stopped-clock experiment. It includes an independent reader, simulations at two interface levels and a separate plan for a future board run.

## Look at the returned state

From the repository root, run these offline checks with Python 3.12 or later. The demo prints ten serial replies from logic decoded from a packed image. Compare trial 261, where the carry falls on two all-ones inputs, with the corresponding [common-input study](../../asic/carrytile/common-results.md).

~~~sh
python3 -B -m fpga.carrytile.acquire demo carrytile
python3 -B -m firmware.tile_link carrytile --trial 261
python3 -B -m fpga.carrytile.check
python3 -B -m unittest -v fpga.carrytile.test_link fpga.carrytile.test_acquire
~~~

The last command uses POSIX pseudoterminals and sockets. It replays every request with a split reply and exercises stale input, timeouts, extra bytes, a broken checksum, a wrong echo and a modified bank with a correct checksum. No device file needs to be selected. For comparison against the three original public archives, run `python3 -B -m fpga.carrytile.check --fetch`.

## Independent offline reader

The `fpga.carrytile.published` entry point accepts the same commands as `fpga.carrytile.acquire`. It reads the six published Linux builds without importing synthesis or layout modules. It verifies pinned manifests, image and route bytes, UART replies and two earlier sets of routed ASIC simulation banks. The full repository checker also regenerates the build inputs. Test both paths with `python3 -B -m unittest -v fpga.carrytile.test_published`. The tests require identical serialized predictions and decoded examples for every image.

The controller holds C1 for four rising edges. Its expected extra count is two. The separate [stopped-clock study](../../bench/carrytile/) uses two edges for a complete capture, reads all 27 addresses in both directions and requires an extra count of zero. Never use a four-edge transcript as evidence for that protocol.

## What was exercised

| Image and build | Lanes 0 and 1 | Sessions | Matched to routed ASIC simulation | Bus cycles | Estimated MHz |
|---|---|---:|---:|---:|---:|
| [carrytile](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50684775064) | Direct, Neural | 962 | 898 | 35,876 | 15.97 |
| [carryfliptile](records/carryfliptile/) | Neural, Direct | 916 | 852 | 34,120 | 15.97 |
| [carryrace](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50684781700) | Neural, Skip 8 | 1,082 | 1,018 | 40,456 | 15.97 |
| [carryfliprace](records/carryfliprace/) | Skip 8, Neural | 1,046 | 982 | 39,066 | 15.97 |
| [carrybase](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50684787010) | Direct, Skip 8 | 1,110 | 1,046 | 41,500 | 24.05 |
| [carryflipbase](records/carryflipbase/) | Skip 8, Direct | 1,030 | 966 | 38,460 | 24.36 |
| **Total** | | **6,146** | **5,762** | **229,478** | |

The session test checks each parallel bus cycle against a separate host implementation. The 5,762 common requests consist of 792 direct trials per layout and 1,010 entries from the [frozen schedules](../../asic/carrytile/packet-plan.md). Across them, 109,478 read bytes agree with the earlier routed ASIC **simulation**. Another 64 control patterns per image exercise settings and masks. At the serial pins, a smaller sample of ten valid replies and five fault cases per layout was simulated both before synthesis and after decoding the packed image. The complete session count does not describe serial pin coverage. Frequencies are nextpnr estimates against a nominal 12 MHz clock.

The [summary](records/summary.json) lists image digests and cell counts. The `records/<layout>` directories contain `controller.bin`, a source manifest, compressed route reports and the frame corpus. After a fresh build of both permutations use `python3 -B -m fpga.carrytile.check --pair carrytile --local build/offset-reports`. This reports byte identity of the packed images separately from functional agreement.

## Rebuilding on a different host

A [local Darwin arm64 rebuild](records/macos-arm64/) used the same seven source inputs, seed 17 and control counts for `carrytile`. Its route used the same FPGA resources, including 1,169 logic cells and 516 registers. All 962 session replies and both ten-reply serial records matched the Linux file byte for byte. The packed images differed in **13,809 of 104,090 bytes**. The routing estimates were 15.387 MHz on macOS and 15.973 MHz on Linux. One comparison cannot isolate the cause of the difference.

The local tools reported Yosys 0.70+219 at 5053d0e26, nextpnr 0.11.1-79 at 22c5adf4 and Icarus s20260301-670 at 2b8d42dc0. The original summary binds the full frame file shared with the Linux build. Its private route report hash is retained. The separately checked public route report replaces 25 instances of the absolute Yosys installation prefix with `OSS_CAD_SUITE`. The host compares cell use, clock estimates, image bytes and digests. Acquisition plans always name the Linux image. The alternate image cannot be substituted under the same plan.

## Freeze, capture and audit a future lab run

Use a short board pseudonym. Generate the plan before collecting replies. Retain the plan and publish its printed digest in a dated GitHub record before the run. Set `PLAN_SHA256` to that recorded digest. The plan binds one exact image, board ID, order and expected reply for every request. Regenerating an edited plan and its checksum cannot change the reference responses accepted by the reader.

~~~sh
python3 -B -m fpga.carrytile.acquire plan carrytile plan.json --board labA01
~~~

Only proceed after the lab has independently confirmed the board revision, pinout, selected image hash, clock and serial port. Have the operator program and reset the intended board. Set `PORT` to its UART. The following acquisition step opens that port at 115200 baud, 8N1. It never programs a device. Use new filenames for every attempt.

~~~sh
python3 -B -m fpga.carrytile.acquire capture plan.json exchange.jsonl \
  --sha256 "${PLAN_SHA256:?use the published digest}" --port "${PORT:?select the board UART}"
python3 -B -m fpga.carrytile.acquire replay plan.json exchange.jsonl \
  --sha256 "${PLAN_SHA256:?use the published digest}"
~~~

Each JSON line retains the intended command, observed bytes and link status. A stale input stops that trial before transmission. An invalid exchange preserves the failing bytes, stops the sequence and exits with status 2. Keep the original file even after a failed run. The reader rejects unmarked truncation, duplicate or reordered records and any exchange after a reported failure. A loopback transcript requires `--loopback` at replay. A matching file records agreement under a declared source. Authentication still requires independent review of the setup and chain of custody. No clock limit, energy, manufactured device or hardware provenance follows from the bytes alone.
