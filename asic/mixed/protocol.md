## How it works

The LAYOUT assignment holds four unsigned 8 by 8 multipliers and four modular filters. Two copies implement each method. Both arithmetic families use the same clock. In the mixed assignment the word order is Prefix, Wallace, Wallace, Prefix. The filter order is Learned, Signed, Signed, Learned. In the swapped assignment each pair exchanges positions. Outputs and commands are unsigned bytes. All bidirectional pins are inputs.

## How to test

Wait for authorization and an approved electrical procedure. Hold the clock stopped low between transfers. Reset synchronously on a rising clock edge with reset asserted. Release reset before setup. Keep enable high. Each instruction below except a stopped read takes one rising edge.

1. Use command 0x40 with 186 and 0x41 with 173 to broadcast product word 44474. Write 110 with 0x50 to all filters. Set the product XOR mask to 53257 with 0x1C and 9, then 0x1D and 208. Write zero with 0x1E. Clear the count and unexpected-command flag with 0x30.
2. Read addresses 0 through 15 twice with the clock stopped, using command bytes 0x00 through 0x0F. Expect the four product words low byte first at 0 through 7, then the four filter bytes, two mask bytes, a zero control byte and status 0xA0.
3. Hold command 0x2F and input 248. After one edge all product words should be 44475. The filter result is 46, the control 0xF8 and status 0xA1. After two edges from a fresh preload expect 44630, 238, 0x08 and 0xA3. Do not read between the two edges. Repeat all 16 stopped reads. Any third or later capture saturates the count at 7. Any other enabled edge after arming sets the unexpected-command bit, except reset and rearm.

With upper command nibble 1, the lower nibble writes any individual byte 0 through 14. With upper nibble 2 the lower nibble enables methods. Bits 0 through 3 select Prefix, Wallace, Learned and Signed respectively, enabling both replicas. For example 0x23 updates only products and 0x2C only filters. Disabled replicas hold. Control and count update for all captures including 0x20. A product updates to the product of its two bytes XOR the stored mask. A filter updates to (37 times the input plus 45 times the old byte) modulo 256. Control bits 3 through 0 echo the low input bits. Bits 6 through 4 accumulate the corresponding input bits by XOR and bit 7 toggles.

## External hardware

An integrated Tiny Tapeout carrier, independently checked stopped-clock generator, calibrated clock and supply capture and accessible readout are required. The software checks operate on simulated hardware. This prototype is on engineering hold and has no authorization for operation, spending or submission.
