# Delayed data, ordinary clock

## How it works

One rising edge toggles the low bit of a stored A byte. A chain of 112 SG13CMOS5L delay cells carries the transition to eight implementations of `(21A + 25Q) mod 256`. The next edge stores one byte in each enabled Q lane. Sixteen additional register bits sample stages 110 through 125. The least significant reference bit is stage 110. The low and high tap bytes are consecutive. All storage uses the same external clock.

The lane order from address 0 to 7 is ORDERED_LANES. Each method has two separately writable copies. Only Q changes at capture. Copy mode sends the delayed low bit to all eight inputs of each selected byte. The unchanged-input mode leaves A alone at launch. The taps, token and count are controls. They cannot establish an absolute propagation time or reveal every clock defect.

## How to test

**HOLD. Simulation and design review only.** Commands are logic levels. Neither the clock constraint nor any simulated threshold is a hardware operating instruction.

In simulation, keep `ena` high and sample `rst_n` low for at least one rising edge. Data is `ui_in`. Commands occupy `uio_in`. All eight bidirectional pins stay in input mode. Read `uo_out` with the command high nibble zero and the address in the low nibble. A disabled block returns zero.

| Command in hex | Action on a rising edge |
|---|---|
| 10–17, 1F | Set one Q byte, or all eight with 1F |
| 1A | Load A, including the starting polarity |
| 30 | Arm and set the control byte. Bit 7 selects copy mode, bit 6 suppresses the transition, 5 and 4 are readable tags. Bits 0, 1, 2 and 3 enable Direct, Signed, Binary and Skew respectively. |
| 20 | First edge launches. Second edge samples and stores the data token. Further held edges leave all samples unchanged and count up to 255. |
| 00–0F | Combinational read. An extra rising edge with a read command during a pending measurement aborts it. |

Hold settings stable through setup and hold. Repeated arming before launch is idempotent. Leave enough time after the operand write for all delay cells to settle. A missing first edge, loss of enable or a command change on the second edge must never be counted as a successful measurement. Check status, both operand echoes, configuration, token, full bytes and tap values. Reset cancels pending activity.

| Address in hex | Byte |
|---|---|
| 0–7 | Individual Q |
| 8, 9 | Sampled taps in order |
| A, B | Current A and A before the most recent launch |
| C, D | Control and saturated number of extra held edges |
| E, F | Token and status. Status is B0 after reset, B1 armed, B2 pending, B4 done or B8 invalid. |

For the zero-delay example, write Q = 02 by broadcast, set A = CC, arm with 0F and hold 20 with data AD for two rising edges. The complete readout should be eight copies of 03, then FF FF CD CC 0F 00 AD B4. A structural implementation must retain all 125 noninverting delay cells. In an electrical experiment, both reference bytes can be partial. Their transitions require separate calibration. Keep rising and falling trials separate.

## External hardware

None for simulation. The standalone logic model collapses delays under `SV_OFFSET_LOGIC`. Fabrication and hardware operation are unapproved. A real experiment requires a reviewed integration, stable and measured signals, a qualified source, calibration and independent authorization.
