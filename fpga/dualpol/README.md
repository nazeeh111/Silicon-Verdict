# Identify a bypass by what it writes

A version E status byte identifies two different controls. This
functional rehearsal distinguishes them with actual requests at the pins.
**Hardware status is HOLD.** The FPGA has logical aliases for the delay
cells. None of the following commands opens a port, programs a device or
measures an ASIC.

| Layout key | ID | Physical lanes 0, 1 | Meaning of setting bits 4, 5 |
|---|---|---|---|
| carrytile-tagged | E8 | Direct, Neural | ignored by the data path |
| carrytile-matched | E9 | Direct, Neural | invert each lane's bypass |
| carryfliptile-tagged | EA | Neural, Direct | ignored by the data path |
| carryfliptile-matched | EB | Neural, Direct | invert each lane's bypass |

All four cores must match [the issued Verilog digests](../../asic/carrytile/bypass/projects.json).
With A and both Q words zero, carry one and setting 9F, lane 0 must read
FFFFFFFF on the matched image and 00000000 on the tagged one. Lane 1
must read zero in both cases. Both end in E4. Then try a single enabled
method with unequal words to distinguish the orders. Neither the CRC nor
this behavioral diagnostic authenticates a device.

[Download the 62-file lab kit](../../output/replication/silicon-verdict-e-series.zip) · [Offline steps and supervised acquisition](kit.md) · [Timing and sampling results](launch.md)

## Build from a clean checkout

Use Python 3.12 and the [pinned OSS CAD Suite](../../scripts/ci-toolchain.sh)
on Linux x86-64. Use fresh build directories on a repeat run.

~~~sh
bash scripts/ci-toolchain.sh
export PATH="$PWD/build/eda/oss-cad-suite/bin:$PATH"
python3 -Bu -m unittest -v fpga.dualpol.test_protocol
python3 -Bu -m fpga.dualpol.mutate
python3 -Bu -m fpga.dualpol.build all
~~~

The manual `dualpol-board` stage runs this suite. For a smaller replay,
use `python3 -Bu -m fpga.dualpol.build carrytile-matched --session-only --base build/quick`.
[Mutation checks](mutate.py) substitute the earlier core, the other
polarity implementation and the other lane order behind each fixed ID.
Each must fail at the predicted first frame with the exact incorrect reply.

Each image has 2,409 session trials. Seven diagnostic frames precede
30 probes of [E-series endpoints](endpoints.py), 529 unique quartets from
[4,536 historical target pairs](../../asic/carrytile/bypass/corpus.py)
and 256 asymmetric cases covering every setting. Shared quartets have
multiple labels. They do not represent independent measurements.
The ten UART replies in each pin simulation cover the first seven probes,
two typical falling-carry cases and a reset retry. The full session suite
separately checks every parallel command, handshake and reply. Decoding
the packed image and replaying the pins checks the implemented logic.
Pin simulation has no timing annotations.

## What changes inside the gates?

[Read the first-launch study](launch.md). In simulation, every returned
byte could be correct even when a selected internal pin stayed fixed.
A separate timing argument bounds how late controls can settle.
Its stricter sampling test leaves 170 fast-corner register checks open.

## Replay the archived images

[Linux build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52143540591) · [Raw replies](https://github.com/nazeeh111/Silicon-Verdict/tree/51f8a830db599ddb686039383e23c9f23466573c/audit/offset-reports) · [Bench protocol](bench.py) · [Internal gate test](internal.md)

All four images completed the RTL, implementation and decoded-pin tests.
On the historical set, each tagged controller reproduced both requested
writes for 174 of 4,536 positions. Each matched controller reproduced
4,536. Simulated FPGA logic does not establish a manufacturing result.

| ID | Logic cells of 5,280 | Routed clock estimate, MHz | Packed image |
|---|---:|---:|---|
| E8 | 1,169 | 15.674 | [tagged](records/carrytile-tagged/controller.bin) |
| E9 | 1,171 | 15.674 | [matched](records/carrytile-matched/controller.bin) |
| EA | 1,169 | 15.652 | [exchanged tagged](records/carryfliptile-tagged/controller.bin) |
| EB | 1,170 | 15.678 | [exchanged matched](records/carryfliptile-matched/controller.bin) |

~~~sh
python3 -Bu -m fpga.dualpol.replay --full
python3 -Bu -m fpga.dualpol.bench demo carrytile-matched
python3 -Bu -m unittest -v fpga.dualpol.test_bench
~~~

The first command binds the archived files, regenerates the RTL and
serial inputs, and checks the internal register predictions against the
separate ASIC scan model. Add `--local build/offset-reports` after a
rebuild to require identical bytes in all 16 files. Use
`--recover --fetch` in a full Git checkout to verify the public archive
itself. No existing records are replaced. The tests use local virtual
serial ports to replay all 9,636 simulated sessions and exercise stale,
partial, incorrect, mislabelled and extra input. All log readers retain
the distinction between an operator's declaration and authenticated
physical evidence.

## Clock and transport contract

The target is the [iCEBreaker v1.0e schematic](https://github.com/icebreaker-fpga/icebreaker/blob/7ac3d6c14d49333f3d588c4c2785ff4d2ee8614a/hardware/v1.0e/icebreaker-sch.pdf),
ICE40UP5K-SG48, board 3.3 V I/O and on-board USB UART. The six
[pin assignments](../offset/offset.pcf) agree with
[IceStorm's board file](https://github.com/YosysHQ/icestorm/blob/3e2956fe3bb7d216d3e796a3ad5e8e122b7ae1a7/examples/icebreaker/icebreaker.pcf).
Use no external timing source or direct serial wiring for this rehearsal.
The only clock is the 12 MHz oscillator on pin 35. RX and the active-low
button each cross two registers. Power-up holds reset for four edges.
The netlist check requires a single positive-edge clock and verifies
that the asynchronous inputs and first synchronizer outputs each have
one load. Nextpnr seed 17 targets 12 MHz. Pad timing, synchronizer
reliability, oscillator tolerance, switch bounce and electrical margins
remain unmeasured.

Keep the [20-byte request and 39-byte reply format](../carrytile/board.md)
with the IDs above. Use 115200 baud, 8N1, one complete request at a time.
One UART bit takes 104 clocks on transmit. The pin tests drive 102, 104
and 106 clock periods per incoming bit. After a valid packet the core
executes 37 to 41 bus cycles. A coalesced byte saves one cycle. After
two launch edges, two extra edges are counted at address 19, so the
expected byte there is 02. The [stopped ASIC scan](../../asic/carrytile/bypass/corpus.py)
instead stops after the second edge and returns 00. Compare only
corresponding addresses after accounting for these edges. There is no
FPGA observation of the stopped pre-launch scan.

Send the next request only after the entire reply. A partial request
times out after 131,072 idle clocks. An overlapping byte, bad frame, bad
request, wrong ID or timeout latches a fault. Stop, retain partial bytes
and start a separate run after supervised reset. Do not silently retry.
Do not use the image until target identity, authorization, electrical
compatibility, baseline capture and rollback have been checked.
