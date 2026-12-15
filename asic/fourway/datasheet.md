## How it works

This ASSIGNMENT layout duplicates four implementations of the byte operation (21A + 25Q) modulo 256. Inputs, feedback and outputs are unsigned. The stored bytes at addresses 6 through 13, in order, implement METHOD_ORDER. Every register uses the rising edge of the same clock. The device includes no pulse source.

## How to test

This document describes the digital protocol. The hardware is on engineering hold. Physical operation requires separate authorization, signed limits, calibrated stimulus, independent waveform capture, stable power, timing qualification and an appropriate device. No example below specifies a safe operating point.

Use ui as the data byte and uio as the command. The bidirectional pins are inputs. Enable the design, assert synchronous reset low over a rising edge and release before setup. Hold clock low between instructions. A stopped read drives addresses 0 through 15 without a clock edge. Read every byte twice.

* A rising edge with 0x1F loads the input into all 15 bytes. Commands 0x10 through 0x1E write individual byte addresses. Use 0x30 to arm, clearing count and the unexpected-command flag.
* A command in 0x20 through 0x2F counts a capture. The four low bits enable Direct, Signed, Binary and Skew respectively, always in that order, for both copies. Disabled arithmetic lanes hold their state. Controls always update on a capture. Hold both buses static across the two test edges. Read only after stopping the clock low.
* Byte 0 echoes the input. Bytes 1 and 14 XOR the prior state with the input. Byte 2 shifts left by one and inserts the complement of its old MSB at bit 0. Byte 3 shifts right by one and inserts the complement of its old LSB at bit 7. Byte 4 toggles every bit. Byte 5 captures the inverted input. Status at 15 begins at 0xA0 and advances to 0xA1, 0xA3 and 0xA7, saturating on the third pulse. An enabled edge other than capture, arm or reset sets bit 3. Count alone cannot validate a waveform.
* Preload 2 with 0x1F and arm. Use 0x2F with 205. In separate trials from the same preload expect all eight filter bytes to hold 2 after zero edges, 3 after one, 28 after two and 141 after three. A valid two-edge read must also have controls 205, 2, 11, 64, 2, 50 at addresses 0 through 5, byte 14 equal to 2 and status 0xA3. Reject control faults even if all filter bytes match.

## External hardware

A qualified carrier and stopped-clock pulse generator, independent clock and rail monitors and a stable parallel readout are needed. The testbench operates on simulated logic only.
