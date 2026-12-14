## How it works

Six modular weighted sums operate in twelve independently writable lanes. Each lane holds an unsigned byte Q. A capture replaces Q by xA + yQ modulo 256. The external byte A is constant across two capture edges. Every register also serves as its own launch source. The two copies have distinct stored states. Controls use a byte echo, two XORs and a saturating pulse monitor.

| Address | Update when command 2 is active |
|---|---|
| 0 | A |
| 1 and 14 | A XOR Q |
| 2 and 5 | 3A + 27Q, Direct |
| 3 and 4 | 3A + 27Q, Skew |
| 6 and 9 | 19A + 25Q, Signed |
| 7 and 8 | 19A + 25Q, Binary |
| 10 and 13 | 21A + 25Q, Binary |
| 11 and 12 | 21A + 25Q, Skew |
| 15 | 0xA0, extra-edge flag at bit 3, saturated capture count in bits 2 through 0 |

The dedicated input pins carry A or the preload B. The bidirectional pins are inputs only. The low nibble selects a read address on the dedicated output pins. Command 1 on the high nibble writes a byte on a rising edge, broadcasting if the address is 15. Command 2 updates every lane, irrespective of the read address. Command 3 clears the monitor and leaves data unchanged. Any enabled edge other than 2 or 3 sets the extra-edge flag until cleared. Deasserting enable holds data and reads zero. Synchronous active-low reset clears all registers regardless of enable.

## How to test

Use a qualified slow clock for functional testing. Reset on a rising edge. Assert enable and release reset. Load B with 0x1F, then present A on 0x30 to clear the monitor. Stop the clock low. Check all preloads and status 0xA0. Apply 0x2F with A unchanged for one rising edge. Stop the clock and verify the first recurrence and status 0xA1. Reinitialize and check B and status once more. On 0x2F give exactly two rising edges without intervening reads or pin changes. Stop the clock and read every answer twice. The arithmetic must match two updates, both XORs return B, the echo returns A and status is 0xA3. A third edge instead produces status 0xA7. Read only while stopped.

## External hardware

A controller with exclusive control of inputs and a stoppable clock. The clock period in the design metadata is a build constraint. Any timing sweep requires independent qualification of the assembled board, pulses and operating limits. This research design is on hold pending review.
