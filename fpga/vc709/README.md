# Rehearse the same burst on a Virtex-7

Virginia Tech's [BRICC inventory](https://bricc.ece.vt.edu/equipment_facilities.html) lists a VC709. This port makes both snapshot panels testable against the published protocol if a lab provides the board, tools and permission. There is no partner agreement or access grant. The **VC709 evidence is functional simulation only**. The [iCEBreaker builds](../) provide separate implemented iCE40 images.

## What ran

The [clean Linux job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49232628120/job/151459919916) mapped each design with Yosys for the XC7 family. Icarus exercised the RTL and mapped netlist separately. All request and reply bytes matched the iCEBreaker simulation records on both host platforms and a modular arithmetic oracle. The [receipt](receipt.json) binds inputs, testbench, pin map, reply hashes and mapped counts. No timing comparison between boards is implied.

| Byte panel | Valid requests | Rejected | Logic LUTs | CARRY4 cells | Registers |
|---|---:|---:|---:|---:|---:|
| Accumulator | 43 | 6 | 695 | 69 | 277 |
| DSP | 39 | 6 | 852 | 58 | 277 |

These totals count LUT1 through LUT6 and FDCE, FDRE and FDSE. Both designs also have eight RAM32M primitives. Packing, usable frequency, analog behavior, power and silicon response remain untested. The mapper disallows DSP blocks and shift-register LUTs. The test covers zero through three capture edges and individual lane overrides, including serial rates of 102, 104 and 106 core cycles per bit. Six intentionally malformed requests per panel must leave the transmitter silent. We model lock loss during startup. We have no evidence about clock interruptions mid-burst.

## Cross-host readback

The first local macOS run reached the 2,000 second wall-clock limit during mapped simulation. A new build from the same source revision with only the `vvp` host time limit extended to 10,800 seconds completed both panels. The HDL cycle limit, simulated frequencies, malformed frames and acceptance checks stayed fixed. Relative to the [previous Linux receipt](https://github.com/nazeeh111/Silicon-Verdict/blob/2077d0e865ad98f92a8f21f5ad9726cf9d202513/fpga/vc709/receipt.json), only the input digest of the Python driver changed. All cell totals, program inputs and transactions agree. Five damaged clock or reset variants per panel were rejected on both hosts.

The retained [accumulator](simulation/legacy.json) and [DSP](simulation/dsp.json) transactions give each 8-byte request and its 24-byte response in hex. The two simulation levels reproduced the same bytes, so one copy is stored. The workflow compares each fresh output separately against these files. No data were acquired from a physical board.

## Board assumptions

Read [AMD UG887 v1.6](https://docs.amd.com/api/khub/documents/qHR9ufUGy3vgCXEwf7RJkg/content) before using the [constraints](board.xdc). The target is XC7VX690T-2FFG1761C. Directions below use the FPGA viewpoint.

| Source | Pin | Standard | Signal |
|---|---|---|---|
| System oscillator U51 | H19 / G18 | DIFF_SSTL15 | SYSCLK P / N, 200 MHz |
| Pushbutton SW8 | AV40 | LVCMOS18 | Active-high CPU_RESET |
| CP2103GM U44 at J17 | AU33 | LVCMOS18 | UART_RX from bridge TXD |
| CP2103GM U44 at J17 | AU36 | LVCMOS18 | UART_TX to bridge RXD |
| DS2 / DS3 | AM39 / AN39 | LVCMOS18 | Fault / acceptance toggle |

The [clock manager](https://docs.amd.com/r/2024.1-English/ug953-vivado-7series-libraries/MMCME2_BASE) divides by two, multiplies by nine and divides by 75 to get 12 MHz. The nominal phase-detector and oscillator rates of 100 and 900 MHz lie within the listed [Virtex-7 DS183 limits](https://docs.amd.com/api/khub/documents/0xNmm3k8xThChrbQ60WB3Q/content#page=41). Both clock paths use dedicated buffers. The digital model checks the input transitions, parameters and feedback wiring, then uses an ideal 41,667 ps half period. It models neither phase alignment nor lock time. A four-stage chain holds off startup. The inner bridge samples the button and RX through separate pairs of registers. TX is held high while the lock chain is clear.

## Reproduce

From the project root with Python 3.12+, the first two checks need no EDA installation. Use OSS CAD Suite 2026-10-25 for a new build. The output folder must be unused.

```sh
python3 fpga/vc709/port.py
python3 fpga/vc709/test_board.py -v
python3 fpga/vc709/port.py --build vc709
python3 fpga/vc709/clocking.py build/vc709
```

The structure checker traces the differential pair, feedback, divided clock, every register and RAM write clock, the startup chain, synchronizer fanout and reset polarity. Five in-memory mutations per panel must be rejected. The mapped JSON and simulated transcripts have distinct paths.

## Conditional vendor step

On a licensed, board-matched workstation, with both digital rehearsals just rebuilt, generate reports from the repository root. Vivado was unavailable on the development host. This Tcl program passed a check for complete statements only. It cannot establish closure here.

```sh
vivado -mode batch -source fpga/vc709/implement.tcl -tclargs vc709 legacy
vivado -mode batch -source fpga/vc709/implement.tcl -tclargs vc709 dsp
```

Inspect the vendor [timing and unconstrained endpoints](https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing_summary), [domain crossings](https://docs.amd.com/r/2025.2-English/ug835-vivado-tcl-commands/report_cdc), routing and DRC on the exact revision. Confirm the board configuration-bank voltage and strap before accepting the design. Review asynchronous UART and reset paths and indicator outputs explicitly. There are no blanket exceptions. The script stops at a checkpoint before image creation. Only an authorized operator with an approved device, verified constraints, timing and recovery plan may consider hardware use.

A later functional run needs a matching UART with hardware flow control disabled and individually approved test conditions. Keep the exact panel, generated image digest, board identifier, clock, supply, logs and all lost replies. Never infer a working timing sweep, silicon ranking or calibrated energy reading from these UART bytes.
