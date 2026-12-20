# Two copies per program with separate bypass and arithmetic gates

## How it works

The bank computes `Q ← (A + Q + cin) mod 2^32` in eight separate lanes. A is shared. A private write to any Q lane must leave the seven others alone. The program order from address zero is ORDERED_LANES. The four jointly selected methods are Direct, Neural, Skip 8 and Stagger. The graph named Neural comes from the small published Trace-RTL carry pilot. See the upstream notice and the registration in the Silicon Verdict source.

The first rising edge of a held command changes only the stored carry input. A noninverting line has 140 delay stages. The branch from stage 112 feeds a buffer. Separate enables distribute this data to the arithmetic and bypass inputs. The next rising edge samples the arithmetic and 16 reference positions. Further held edges preserve the readout. All sequential elements use the ordinary clock. Check each final netlist for inserted buffers and loads. The toy logic model collapses the delay only when compiled with `SV_CARRY_LOGIC`.

## How to test

**HOLD. For simulation and engineering review.** No hardware limits or authorization are implied.

The bidirectional pins operate as inputs. Place the command on `uio_in` and the data on `ui_in`. The response on `uo_out` is combinational. In the logic simulation assert `ena`, sample `rst_n` low on a rising edge and then release reset. All numbers below are hexadecimal. Multi-byte words travel low byte first.

| Command | Action |
|---|---|
| 80–9F | Private Q write, four consecutive bytes per lane |
| A0–A3 | Broadcast Q, one byte per command |
| A4–A7 | Load the common A |
| A8 | Initial carry is data bit zero |
| C0 | Arm with mode byte. Bit 7 copies the delayed carry into all result positions. Bit 6 suppresses the transition. Bits 5 and 4 are tags. Bits 0 through 3 enable both copies of Direct, Neural, Skip 8 and Stagger respectively. |
| C1 | First rising edge launches, second captures with the token on the data pins, later C1 edges count up to FF |

The selected lanes consume their old Q. Disabled lanes retain it. Arm and writes clear stale completion. Hold A, Q and the initial carry long enough for the complete path to settle before a boundary trial. A missing enable or command change at capture makes the transaction invalid. An idle read can be held on later clock edges. For a slow functional example use A = AAAAAAAA, Q = 55555555 and initial carry zero, then arm with 0F. Hold C1 with data AD for four rising edges. Eight zero words and the reference word FFFF should be returned by a zero-delay simulation. With initial carry one the result words become FFFFFFFF and the reference reads zero.

| Read address | Data |
|---|---|
| 00–1F | Eight Q words starting at four times the lane number |
| 20–23 | A |
| 24 | Leading bits 101001 followed by previous and current carry |
| 25 | Mode and enable mask |
| 26–27 | Stages 104, 107, 110, 112, 115, 117, 119, 121, 123, 125, 127, 129, 131, 133, 136, 140 in increasing bit order |
| 28–29 | Token and extra held edge count |
| 2A | D0 idle, D1 armed, D2 awaiting capture, D4 done or D8 invalid |

For A zero compare Q values FFFFFFFF and 7FFFFFFF. Both propagate the carry to bit 31, with opposite high-bit transitions. This does not, by itself, establish which internal timing paths switched. Keep the full result, independently observed clock, raw reference bits and every failed control. Never interpret the tap count as time without a separate calibration.

## External hardware

None for simulation. Electrical use requires an approved integration, independent lab review, a calibrated source, characterization of the clock path and an operator protocol frozen before measurements.
