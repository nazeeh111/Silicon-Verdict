## How it works

Silicon Verdict launches identical operand transitions through replicated arithmetic and two-tap filter implementations. Each lane has private launch and capture registers. The output multiplexer follows the capture registers. The host compares every result with an independent arithmetic oracle. The edge counter, input echo, XOR controls and command readback help detect measurement problems.

All operands are bytes. Results wrap modulo 256. Set the bidirectional bus as eight inputs to the chip. Bits 7 to 5 encode the command, bit 4 broadcasts a launch, and bits 3 to 0 select the lane. With broadcast clear, only the addressed lane launches. The dedicated input byte provides write data. The dedicated output byte is combinational readback. Every active rising edge samples the *previously launched* operands in every lane. Stopping the clock is essential.

| Lane | Value |
|---|---|
| 0 | A |
| 1 and 14 | A XOR B |
| 2 and 7 | A + B, inferred |
| 3 and 6 | A + B, sampled alternative |
| 4 and 5 | A + B, disagreement search |
| 8 and 13 | 3A + 5B, inferred |
| 9 and 12 | 3A + 5B, sampled alternative |
| 10 and 11 | 3A + 5B, disagreement search |
| 15 | Active rising edges since reset modulo 256 |

## How to test

Enable this project, hold reset low across a rising edge and release it with the clock stopped low. Hold each command stable before and after its rising edge. Write A0, B0, A1 and B1 with control bytes 0x20, 0x40, 0x60 and 0x80. With no clock, 0xe0 to 0xe3 read those bytes back and 0xe4 and 0xe5 return 0x53 and 0x56. Apply two rising edges at 0xb0 to establish the first vector. Apply two rising edges at 0xd0 and stop low. Read control bytes 0 through 15 with **no additional edges**. Use a slow clock initially. Reset for each new trial.

Example with (A0, B0) = (0, 0) and (A1, B1) = (255, 1). Expect lane 0 = 255, lanes 1 and 14 = 254, lanes 2–7 = 0, lanes 8–13 = 2, lane 15 = 8. Diagnostic reads do not issue a pulse. The first capture after reset is unspecified. No high-speed result should be inferred until the board, environmental conditions and final clock path have been calibrated.

## External hardware

A Tiny Tapeout compatible controller suffices for a slow functional check. Timing experiments require an independently qualified two-edge generator, clock monitor and controlled test fixture. Use one clock driver only. Observe published board limits and stop on any failed control. No analog pins are requested.
