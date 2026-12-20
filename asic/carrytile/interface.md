# One-tile comparison of two 32-bit carry paths

## How it works

**HOLD for review.** This is an engineering experiment. The test vectors and clock period below are simulation settings. No physical limits, fabrication approval or device measurements have been established.

One common operand A drives two independent 32-bit adders. Their order by read address is ORDERED_LANES. The neural design, when present, comes from the small public Trace-RTL carry pilot. Each enabled lane normally captures the low 32 bits of A plus its stored Q plus a delayed carry. A bypass copies the carry to all result positions. The two data branches have separate enable gates. The clock is common to all registers. The input delay line and branch gates become Boolean connections in the fast functional simulation.

The 16 reference bits sample stages 104, 107, 110, 112, 115, 117, 119, 121, 123, 125, 127, 129, 131, 133, 136 and 140, in increasing bit index. The branch buffer follows stage 112. Preserve every raw bit. Spacing is nonuniform. Counting changed bits cannot independently establish a period.

## How to test

Use the bidirectional pins as command inputs and the dedicated inputs as data. Read a byte from the dedicated outputs with the command held. In the functional model set enable high, hold reset low through a rising edge, release reset, then use the following hexadecimal addresses. Multi-byte fields travel low byte first.

| Command | Operation |
|---|---|
| 80–87 | Write one byte of a single Q. Each lane has four consecutive bytes. |
| 88–8F | Reserved load. This clears armed, done and invalid like any load and changes no operand. During a pending capture any load invalidates that trial. |
| 90–93 | Broadcast one Q byte to all lanes |
| 94–97 | Write one byte of A |
| 98 | Set the initial carry from data bit zero |
| C0 | Arm with the setting byte. Bits 0 to 3 enable Direct, Neural, Skip 8 and Stagger in that order even after exchanging the lanes. The two absent methods have no lane. Bits 4 and 5 are tags. Bit 6 suppresses the transition. Bit 7 selects bypass. |
| C1 | Hold through both rising edges. The first launches and the second captures the result, token on the data pins and reference bits. Additional held edges count to FF without restarting. |
| 00–07 | Return Q in lane order |
| 08–0F | Return zero for absent words |
| 10–13 | Return A |
| 14 | Return 101001 in the upper six bits, then previous carry and current carry |
| 15 | Return settings |
| 16–17 | Return the 16 reference bits |
| 18–19 | Return token and count of extra edges |
| 1A | Return D0 idle, D1 armed, D2 pending, D4 done or D8 invalid |

For a simulation test use A = 00000000, Q = 7FFFFFFF and initial carry zero. Allow the entire network to settle. Arm with 0F and hold C1 with data AD through four rising edges. Expect 80000000 in each word, reference FFFF, token AD, count 02 and status D4. In a second trial reinitialize the operands and use Q = FFFFFFFF. Expect two zero results. Upper-bit transitions have opposite signs in these two examples. An interrupted capture must invalidate the transaction. Disabled lanes retain the loaded value.

## External hardware

None for the supplied simulations. Before hardware use, require integration approval, an independently calibrated clock at the measurement point, operating and package limits, a confirmed board, independent controls and a public pretest freeze.
