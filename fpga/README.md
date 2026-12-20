# iCEBreaker bench

[Replay the six one-tile designs](carrytile/) with packed UP5K images, a serial demo and a host that preserves the first failing reply. The 6,146 simulated sessions include 5,762 exact comparisons with earlier ASIC simulation.

[Stop the test clock and read all sixteen bytes](stopped/operator.md). This separate-clock prototype has two new Linux bitstreams and requires an external pulse source for any future board test. Its pin and controller simulations cover an edge-counting failure missed by the first design.

[Four-way arithmetic on two build hosts](four-platforms.md) compares all four packed images, exercises the UART without hardware and describes how to preserve a future board log.

Additional functional prototypes cover [paired DSP assignments](matched.md), [programmable multipliers](product.md) and [burst capture with two scans](snapshot.md). Each has its own image, simulation evidence and host checks. No board run has been recorded.

The [VC709 rehearsal](vc709/) runs both snapshot designs through Virtex-7 logic mapping and checks the same serial protocol. Vendor timing verification and a physical board test remain open.

Send two operand pairs over the board's USB serial port, run the [chip RTL](../src/project.v) at 12 MHz, then read the raw captured bytes. This exercises the launch, capture, address selection and serial transport. The LED responds to accepted commands. The host checks arithmetic independently.

The [build record](evidence/summary.json), [packed image](evidence/silicon-verdict.bin), [timing paths](evidence/route.json), [IceTime report](evidence/icetime.rpt) and [UART transcript](evidence/frames.jsonl) cover FPGA implementation and digital simulation. No board run or fabricated ASIC measurement is represented by those files.

The [directed replay](workload.md) adds all 33 unique stimulus pairs selected by tracing the routed ASIC. It uses the same packed image and includes an offline checker for a future run on a programmed board.

| Implementation result | Value |
| --- | ---: |
| Logic cells | 1,239 / 5,280 |
| FPGA clock target | 12 MHz |
| nextpnr setup estimate | 43.34 MHz |
| IceTime internal estimate | 41.20 MHz |
| Packed image | 104,090 bytes |

The limiting synchronous path in nextpnr runs from the response index to the replay step in the UART controller. These frequency estimates cannot rank the test circuits. A second build from a separate source directory reproduced the timing JSON and packed image byte for byte.

## Try it offline

Run from the repository root with Python 3.10 or later on Linux or macOS. The first three commands need only Python.

```sh
python3 fpga/demo.py --plan --vector 0 0 255 1
python3 fpga/demo.py --check fpga/evidence/frames.jsonl
python3 fpga/build.py --verify
```

The first command gives the expected request and result, with no I/O. The second checks the saved requests, response checksums, echoed inputs, lane bytes, labels and ordering. The third verifies the source and artifact digests against the checked-in summary and re-parses both timing reports.

| Test | Request, hex | Expected response, hex |
| --- | --- | --- |
| All lanes, from (0, 0) to (255, 1) | `d300100000ff0198` | `5c00100000ff01fffe000000000000020202020202fe0804` |

A carry through the entire byte produces zero on all six adders. The six filter lanes wrap 770 to 2. The two XOR controls return 254, the echo returns 255, and the edge counter returns 8.

### Read a simulated transition

[This nine-edge pin trace](evidence/launch.csv) comes from the isolated lane 8 test, tag 16. The UART bridge drives (9, 254) followed by (211, 92). Inputs and output below are sampled immediately before each rising edge.

| Edge | Operation | Output byte before edge |
| --- | --- | ---: |
| 1–4 | Load four operand bytes | 0 |
| 5 | Launch first pair | 0 |
| 6 | Capture first result | 0 |
| 7 | Launch second pair | 17 |
| 8 | Capture second result | 17 |
| 9 | Read into the UART bridge | 69 |

The build checks both 17 and 69. A design that jumps straight to the final result could pass a static read and fail this check.

## Rebuild

Install [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) with its `bin` directory on PATH. The [manifest](evidence/summary.json) identifies the exact tool versions used here. The script uses Yosys, Icarus Verilog, nextpnr-ice40 and [Project IceStorm](https://prjicestorm.readthedocs.io/en/latest/overview.html). No board is needed. The host tests use a local pseudo-terminal.

```sh
python3 fpga/test_demo.py -v
python3 fpga/build.py --sim
python3 fpga/build.py
```

The full build already includes the first two checks. Logs, the raw route report, decoded netlist and `silicon-verdict.bin` stay in `build/fpga/`. Use `cmp build/fpga/silicon-verdict.bin fpga/evidence/silicon-verdict.bin` to test for an exact repeat. Tool or source changes may produce another placement and binary. After reviewing an intentional revision, maintainers can use `python3 fpga/build.py --snapshot` to replace the evidence from the verified build.

1. A self-checking RTL test sends four broadcast requests and one for each of 15 independently addressable lanes. It checks command and operand timing, receive drift of 102 and 106 clocks per bit around the nominal 104, a short glitch, a malformed stop bit, a truncated packet, an invalid CRC, a reserved mode, and reset during transmission.
2. Yosys maps the chip and bridge together. A structural check confirms one clock on mapped flip-flops and two dedicated receiving flops in series on each asynchronous pad. nextpnr uses all six pin constraints, seed 17 and a 12 MHz clock constraint.
3. IceStorm unpacks and repacks the binary. The build checks byte equality and runs IceTime on internal paths. It converts the unpacked configuration back to a Verilog netlist. To accommodate a duplicate declaration in IceStorm output, the script expresses the port list in Verilog-1995 style without changing the logic.
4. Icarus replays the same UART regression on that netlist. The script requires identical replies and compares all 304 returned bytes per simulation against the host's independent integer model. This functional replay has no annotated propagation delays. The published timing JSON uses `+/` in place of the local Yosys standard-library directory.

The recorded Yosys run reports two internal diagnostics. Its ABC9 mapping template names a Verilog generate block `bit`, a reserved word in SystemVerilog. ABC also reports a combinational network during LUT mapping. The mapped design still contains the UART and experiment registers. The Yosys structural check, two-stage synchronizer checks and end-to-end bitstream replay cover those boundaries. Review fresh warnings on a new toolchain.

### Challenge the result

Run `python3 fpga/fault_test.py` to flip the least significant bit of lane 8 after capture in a temporary RTL copy. The UART computes a valid CRC on the faulty result. The host must identify exactly lane 8 in every reply. This test is separate from the image build.

A second simulator can check the decoded configuration independently of Icarus. The following commands reproduced all 19 replies with Verilator 5.053 and a C++20 compiler. The warning flags cover the undelayed netlist's missing timescale and conversion of the bounded integer loop index to a byte in the bench. Run after a full build.

```sh
verilator --cc --main --exe --timing -j 1 --top-module tb_uart \
  --Mdir build/fpga/compiled -Wno-TIMESCALEMOD -Wno-WIDTHTRUNC \
  build/fpga/reconstructed.sim.v fpga/tb_uart.sv
make -C build/fpga/compiled -f Vtb_uart.mk -j 1 CURDIR=.
build/fpga/compiled/Vtb_uart > build/fpga/compiled.log
grep '^FRAME ' build/fpga/rtl-sim.log > build/fpga/rtl.frames
grep '^FRAME ' build/fpga/compiled.log > build/fpga/compiled.frames
grep '^PASS 19 UART requests' build/fpga/compiled.log
cmp build/fpga/rtl.frames build/fpga/compiled.frames
```

## Hardware contract

Target the original [iCEBreaker](https://github.com/icebreaker-fpga/icebreaker) v1.0e with a Lattice iCE40UP5K-SG48, onboard 12 MHz oscillator, normal FT2232H serial wiring and stock supplies. Check the board marking, 3.3 V I/O rails, 1.2 V core rail and jumpers against the [v1.0e schematic](https://github.com/icebreaker-fpga/icebreaker/blob/master/hardware/v1.0e/icebreaker-sch.pdf). The [six-pin PCF](icebreaker.pcf) uses the [IceStorm iCEBreaker pin assignments](https://github.com/YosysHQ/icestorm/blob/main/examples/icebreaker/icebreaker.pcf). Other board revisions need an electrical and pinout review. No external wires are required.

| Signal | SG48 pin | Purpose |
| --- | ---: | --- |
| CLK | 35 | 12 MHz, rising edge only |
| RX | 6 | FTDI to FPGA, idle high |
| TX | 9 | FPGA to FTDI, idle high |
| BTN_N | 10 | Active-low synchronous reset after two input flops |
| LEDR_N | 11 | Red while a rejected input remains uncleared |
| LEDG_N | 37 | Green toggles on each accepted request |

The RX pad and un-debounced button each cross through two flops. Power-up holds reset for four clocks, and the button can abort an entire request. Wait for release and stable idle before resending. All other state uses the same clock. The nominal period is 83.333 ns. The nextpnr and IceTime values are internal setup estimates for the entire design at one placement. Neither certifies hold, pad timing, clock jitter, synchronizer MTBF or board behavior. A bit is 104 clocks, or 115384.6 baud at nominal frequency, about 0.16% above 115200. The 102/106-cycle tests check sampling tolerance in simulation only.

## Bring-up after board access

1. Confirm the board identity, programming authorization and a known recovery image. Check the exact binary hash against its summary. Keep a programming log with operator, board ID, date, supply and ambient conditions. Use the board's documented programming method. Direct SRAM mode requires compatible jumper settings. The usual flash write changes stored configuration, so this project never runs a programmer.
2. Open the FTDI UART side on the specific board. Close any competing terminal. Replace the path and board ID in the example. Each run takes a fresh output path.

```sh
mkdir -p build
python3 fpga/demo.py --port /dev/ttyUSB1 --device-id labA-v1.0e-01 \
  --image fpga/evidence/silicon-verdict.bin --out build/board-first.jsonl
python3 fpga/demo.py --check build/board-first.jsonl
python3 fpga/demo.py --port /dev/ttyUSB1 --device-id labA-v1.0e-01 \
  --image fpga/evidence/silicon-verdict.bin --out build/board-lane2.jsonl \
  --lane 2 --vector 0 0 0xff 1 --vector 0xff 1 0 1
```

3. Repeat after button reset and a power cycle, reloading the verified image if necessary. Keep any failing raw record. A red LED reports a framing, timeout or packet error. Green indicates packet acceptance only. The host stops at the first incomplete reply, bad CRC, echo mismatch, transport error or incorrect result.
4. Archive the JSONL, bitstream digest, programming and instrument logs together. Records use evidence type `fpga_uart`. The device ID and local image digest are operator assertions. The UART does not authenticate the board or verify the running image, and the offline checker cannot prove the origin or completeness of a log. Keep this stream separate from silicon data.

## Binary protocol

Use 115200 baud, 8 data bits, no parity, one stop bit, LSB first. Send one packet per transaction. Wait for the complete reply before the next request. Bytes received during the reply have no delivery guarantee. The parser drops malformed requests without a reply, abandons partial packets after 65,536 clocks (5.46 ms) without another received byte and waits for a fresh header. A new valid packet clears the red LED. The host allows one second for a response.

| Packet | Bytes in order |
| --- | --- |
| Request, 8 bytes | `D3 tag mode A0 B0 A1 B1 crc` |
| Response, 24 bytes | `5C tag mode A0 B0 A1 B1 lane0 … lane15 crc` |

CRC-8 uses polynomial 0x07, initial value zero, MSB first over the preceding bytes including the header, without reflection or final XOR. The test string `123456789` gives 0xF4. The tag increments modulo 256. Mode 0x10 broadcasts. Modes 0 through 14 select one lane. Inactive lanes start at zero, while the counter always advances. Lane 0 returns A, lanes 1 and 14 return A XOR B, lanes 2–7 return A+B, lanes 8–13 return 3A+5B, all modulo 256. Lane 15 reports the number of active clock edges through capture.

For each returned lane the bridge resets the core and drives commands `1 2 3 4 5 5 6 6`. Edges 1–4 write A0, B0, A1, B1. Edges 5–6 launch and capture the first pair. Edges 7–8 launch and capture the second pair. With command zero, the bridge reads the selected byte immediately before edge 9 updates the core. It repeats that sequence 16 times to avoid gating the oscillator. The bytes come from distinct replays. This cannot identify simultaneous transient failures, measure power or determine a failure boundary. Timing comparisons for an ASIC require the separate stopped-clock experiment.
