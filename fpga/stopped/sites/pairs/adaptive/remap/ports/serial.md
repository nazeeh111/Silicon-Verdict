# A site translation tested at the serial pins

Each probe here covers **one** arithmetic edge. The [subsequent comparison](../edges/) used one, two and three edges per input and caught the exchange single at the second edge of input 79.

The [two predicted maps](https://github.com/nazeeh111/Silicon-Verdict/commit/ecb270b3d413dbf940dbff93b643fd58837a2cae) moved the three historical challenges to the Linux layouts. The [fresh reroute and serial runs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51629276652) used [dbcc141e](https://github.com/nazeeh111/Silicon-Verdict/commit/dbcc141e4f4900d52287a25412fbc338d7438933). Each reroute had to match its first Linux bitstream. The tests then used the pinned decoded Linux networks. Only the two simulation-only inversion selectors changed between a case and its healthy reference.

| Layout | Original IDs | Translated IDs | Addresses 79, 57, 107, 28 | Address 266 |
|---|---|---|---|---|
| First | 9 + 11 | 17 + 28 | All bytes matched healthy | Rejected |
| Exchange | 22 | 30 | All bytes matched healthy | Rejected |
| Exchange | 26 + 30 | 22 + 27 | All bytes matched healthy | Rejected |

Each engine ran five separate processes across the two images, including a healthy control per image. Each process covered five probes of eight ARM or SEAL request/reply pairs each. In total each simulator returned 7,400 wire bytes including the requests. These bytes match the corresponding historical serial streams, with the same trial order, in both engines. This is the consequence predicted by the discrete model. Agreement between simulators does not validate a physical clock edge, an injected physical defect or a device.

| Linux mapping | Icarus | Verilator | Original job |
|---|---|---|---|
| First | [processes and wire](serial/four/iverilog/) | [processes and wire](serial/four/verilator/) | [159584269490](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51629276652/job/159584269490) |
| Exchange | [processes and wire](serial/exchange4/iverilog/) | [processes and wire](serial/exchange4/verilator/) | [159584270030](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51629276652/job/159584270030) |

## Replay

Run from the repository root. The first two invocations use the included records. Use the optional last two for fresh processes with the [pinned toolchain](../../../../../../../scripts/ci-toolchain.sh), a C++ compiler and empty destinations.

```sh
p=fpga.stopped.sites.pairs.adaptive.remap.ports
python3 -Bu -m "$p.serial" four
python3 -Bu -m "$p.serial" exchange4
python3 -Bu -m "$p.serial" four --run build/new-translated/four
python3 -Bu -m "$p.serial" exchange4 --run build/new-translated/exchange4
```

The [reader](serial.py) checks process controls, independently rebuilds the instrumented source and replay schedule, parses all frames, invokes the firmware checks, and requires agreement with both the other simulator and the same case on the earlier route. The committed traces were reconstructed locally from complete public job logs with the transport digest checked before reading the payload. Each invocation checks stored traces or a newly produced result. It never programs an FPGA.
