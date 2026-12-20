# Rehearsing the two-lane bus on iCEBreaker

This is a functional FPGA test of the [two-lane instrument](../../asic/carrytile/), including the command order and all readable state. The delay cells in the ASIC have zero-delay logical aliases. FPGA routing estimates describe the transport only. Do not interpret the 16 reference bits on a programmable board as ASIC timing data. No board is connected or programmed by these commands.

## Command and reply

Use the [host implementation](../../firmware/tile_link.py) for the iCEBreaker UP5K SG48 design with a nominal 12 MHz oscillator. The pin constraints and the 115200 baud, 8N1 UART are shared with the [four-lane build](../carryspan/). Layouts in [study order](../../asic/carrytile/stage.py) have distinct IDs B0 through B5. A returned ID identifies the selected image protocol. It cannot authenticate hardware.

| Request offset | Field |
|---|---|
| 0, 1 | A5, layout ID |
| 2–3 | Unsigned sequence number, low byte first |
| 4–15 | Three 32-bit operands A, Q0 and Q1, low byte first |
| 16 | Bit zero sets initial carry. Bit one disables shared byte loads. Upper bits must be zero. |
| 17, 18 | Original instrument setting, then launch token |
| 19 | CRC-8 over bytes 0 through 18, polynomial 07, initial value zero, most significant bit first |

The 39-byte reply starts with 5A and echoes request bytes 1–18. Bytes 19–37 contain the 19 read bytes in address order 00–07 and 10–1A. The final byte is a CRC over the entire preceding reply. A bad request, framing error, incomplete request timeout or overlapping input latches a fault requiring reset. The register bank is buffered before the reply starts. The physical receiver still needs independent timing and calibration tests.

## Reproduction

~~~sh
python3 -B -m firmware.tile_link carrytile --trial 253
python3 -B -m firmware.tile_link carrytile --trial 261
python3 -B -m unittest -v fpga.carrytile.test_link
python3 -B -m fpga.carrytile.build carrytile --pair
~~~

Use the pinned [open toolchain](../../scripts/ci-toolchain.sh) from a clean checkout. The first two commands generate the paper's common-input examples. The last command builds a complete primary and exchanged pair. The other pair keys are `carryrace` and `carrybase`. Use a fresh `--base` for a separate run. Each controller receives 792 common-input and held-carry trials, its entire frozen schedule and 64 additional control patterns. The test checks reset, each byte on the parallel bus, clock counts, response bytes and negative controls. Ten serial pin replies per model exercise the original RTL and the logic recovered from the bitstream, including a replay after restart. Every apparatus-level result remains separate from a simulation.
