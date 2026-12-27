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
