# Full product interface

The source uses the standard 8 dedicated inputs, 8 dedicated outputs, 8 bidirectional pins, rising clock, enable and synchronous active-low reset. Use all bidirectional pins as inputs. Their drivers and output enables are always zero. Operate only on a qualified carrier with an approved power and clock procedure.

| Pins | Meaning |
|---|---|
| `ui_in[7:0]` | Byte for writes, constant FF in hexadecimal during the test pair |
| `uio_in[3:0]` | Read and write address |
| `uio_in[7:4]` | Command |
| `uo_out[7:0]` | Selected byte while enabled, otherwise zero |

| Address | Contents |
|---|---|
| 0–1 and 10–11 | Operator A and B words |
| 2–3 and 8–9 | Published A and B words |
| 4–5 and 6–7 | Proposed A and B words |
| 12 and 13 | Low and high mask bytes |
| 14 | Control with low-nibble echo and high-nibble state XOR input |
| 15 | `0xA0 OR (extra << 3) OR count` |

The two replicas of each method are A and B. Even addresses always select the low byte of a product. The high and low bytes of one state are the two operands. Address is a read selection even during a broadcast.

| Command | Action on an enabled rising edge |
|---|---|
| 0 | No data change. Sets extra. Use for stopped reads only |
| 1 | Write the input byte to the addressed location 0 through 14. Address 15 holds data. Sets extra |
| 2 | Replace each word by its masked byte product. Update echo and XOR. Preserve mask. Shift a one into the three-bit count. Preserve extra |
| 3 | Clear count and extra. Hold data and mask |
| 4 | Broadcast the input byte to all six low bytes for an even address, high bytes for odd. Preserve reference and mask. Sets extra |
| 5 through 15 | Hold all data. Set extra |

Reset clears every state bit, including mask, extra and count, even if disabled. Disable otherwise holds all state. The counter progresses through 0, 1, 3, 7 and stays at 7. Three and more pulses are indistinguishable. Changing address while stopped has no effect on state.

## Rehearsal

For desired 16-bit states U and V compute F(U) by multiplying the two bytes, then M = V XOR F(U). Write U by commands `0x40` and `0x41`, M by `0x1C` and `0x1D`, then zero by `0x1E`. Hold the data pins at `0xFF` for the remainder. Clock `0x30` once. Stop low and read the full set, including zero control and `0xA0` status. Independently check all six preparations and mask. For a qualified burst hold `0x2F` constant before the first and after the last edge. Read the entire result twice with the clock stopped.

| Rising edges | Each word | Control | Status |
|---:|---|---:|---:|
| 0 | U | 00 | A0 |
| 1 | V | FF | A1 |
| 2 | F(V) XOR M | 0F | A3 |
| 3 | F(F(V) XOR M) XOR M | FF | A7 |

Prepare each edge count from scratch. A valid 1-edge rehearsal at a safe operating point precedes a timed pair. Classify a disagreement in reference, mask, preparation, readbacks, or pulse count separately from arithmetic errors. If any reference is invalid, withhold comparative timing. Log every lane even after an error. A coincidental match on a static data bit has no timing content. The bare echo and XOR do not isolate common supply noise, correlated clock distortion, metastability, or faulty measurement software.
