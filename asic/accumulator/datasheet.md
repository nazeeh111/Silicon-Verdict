## How it works

The design stores a byte B at each of fifteen addresses. One rising edge computes a new byte in every accumulator from external A (ui_in) and the previously stored B. Every byte is exposed with the clock stopped. Changes after a successful read must be loaded again before the next test.

| Address | Function modulo 256 |
|---|---|
| 0 | A |
| 1 and 14 | A XOR B |
| 2, 3, 4, 5, 6 and 7 | A plus B, ordered Direct, Skew, Select, Select, Skew, Direct |
| 8, 9, 10, 11, 12 and 13 | 3A plus 5B, ordered Direct, Select, Split, Split, Select, Direct |
| 15 | Status |

The bidirectional pins are always inputs. Their low nibble selects the byte on uo_out when enabled. Their high nibble is a command. On a rising clock edge, command 1 writes ui_in into the selected byte, broadcasting at address 15. Command 2 updates all lanes once. Command 3 clears status and leaves the accumulators unchanged. Other commands hold the data. With enable asserted, an edge outside command 2 or 3 sets status bit 3 until the next clear. Bits 2 down to 0 are a saturating thermometer count of capture pulses, reading 0, 1, 3 or 7. Status bits 7 down to 4 read hexadecimal A. Disable holds all state and reads zero. A rising clock edge with rst_n low clears all state regardless of enable.

## How to test

Use a slow qualified external clock. Stop it low after each rising and falling edge. Reset. With enable high, drive 1F hex and B for one rising edge. Drive 30 hex and the initial A byte for one rising edge. With no clock edges, read 0 through 14 to confirm B and 15 to check A0 hex. Drive 2F hex, change A and let it settle. Supply exactly one rising edge. Read 0 through 14 with no clock edges to check the table and 15 for A1 hex. Reinitialize before each trial. Never reuse the previous result as B in a comparative measurement.

Relative timing experiments require separately qualified instrumentation and skew calibration. Do not infer the maximum clock frequency from the lead of an external data edge.

## External hardware

Digital controller with a stoppable clock. A calibrated independent clock and input source plus observation of both signals are needed for any future timing experiment.
