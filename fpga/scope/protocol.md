# From a recovered FPGA image to a serial trace

This is a digital verification of the existing iCEBreaker v1.0e project, UP5K in SG48, using its 12 MHz clock, reset, 115200 baud 8N1 and [fixed pins](../icebreaker.pcf). The [original tests](../snapshot.md) used 102, 104 and 106 cycles per received bit. They read full replies for both designs and both images per design. The serial port itself has never been accessed for this experiment. We have neither instrument readings nor a connected board.

Use DSP transaction 6. Input A is 205, preload B is 2. Take two captures followed by two internal scans and one external reply. This is the same update whose low bits are tested in the [conditional simulations](../../characterization/transient/). The FPGA clock continues through readout. No ASIC clock replication is implied.

## Sample points

Assume ideal digital levels, a fixed symbol period B in receiver cycles, no jitter, no missed start and no edge coincidence. The first input sampling edge lags the start by φ in (0,1) cycles. The two-stage pipeline shifts detection and all data by the same amount. Half-bit detection with the counter starting at 51 and subsequent intervals of 104 cycles samples symbol j at φ + 52 + 104j, where j ranges from 0 through 9. Require each time strictly between jB and (j+1)B. Check the intersection for every starting phase and arbitrary data. After a valid stop the state returns directly to listening, so the argument applies again even for adjacent words. These conditions alone give no guarantee against noise, metastability, USB buffering or a changing rate within a word.

Use integer simulation time in units of 1/18,000 of one clock cycle. One tick is an abstract subdivision. Use three request widths and phases for the DSP burst.

| Case | Symbol ticks | φ in ticks |
|---|---:|---:|
| Nominal | 1,875,000 | 6,001 |
| Short | 1,780,380 | 17,641 |
| Long | 1,975,860 | 1,801 |

Stimulate unchanged RTL and a fresh digital decode of each published host bitstream. Verify exact repacking before running the decoded circuit. Capture transitions in both directions through the end of the reply and look for unexpected or missing responses. Decode all symbols from their own start edges, check spacing and framing, CRC, echo, all 15 bytes, status and LEDs against an independent calculation and the archived replies. Include a separate receiver trace using two consecutive zero bytes just beyond each side of the proposed interval and the three in-range controls. Require a framing error for the two explicit counterexamples. Keep every failed case. These limits are ideal receiver conditions. They are not a recommendation for a host UART.
