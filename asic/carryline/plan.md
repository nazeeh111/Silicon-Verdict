# Carry launch on the original 32-bit arithmetic task

## Why change the operand?

The earlier [delayed filter](../offset/switching.md) moved the modeled thresholds into a slower clock range. A flip of A[0] fed several internal terms. No common input drove all reported arithmetic bit-7 paths in the specified directions. The follow-up question is whether we can avoid that obstacle in a **different** task by driving the carry input of an adder. We have seen the earlier isolated results and the earlier filter outcomes. This registration precedes the new controller mapping, placement and timing runs.

The subject is [cin-32](../../benchmark/trace/forecast.md#historical-question), previously included in the released Trace-RTL arithmetic pilot. The upstream proposal is a small model trained to choose carry structure. Its generated graph is distinct from the fixed candidates for this task. In contrast, the cin-21 neural proposal aliases the Kogge–Stone candidate. No model is retrained for this follow-up. We ask about implementation choices within the fixed frame, with no causal attribution to a model family.

| Program | Reason for inclusion | Prior routed typical period, worse orientation | Prior median FPGA estimate |
|---|---|---:|---:|
| Direct | Inferred arithmetic, strongest of these four on the FPGA estimate | 4.823251 ns | 53.223 MHz |
| Neural | Exact carry program selected by the published pilot | 5.215938 ns | 16.674 MHz |
| Skip 8 | Fixed conventional choice, lowest earlier routed area–period product | 2.840107 ns | 29.270 MHz |
| Stagger | Earlier Codex-assisted carry rule | 4.127292 ns | 20.230 MHz |

Use the registered Verilog from `benchmark/trace`. Pin every hash against the prior records and rename the module only. The neural SHA-256 before renaming is `cffca0d2b54965dd6b67af9dc637c5d796f8c79bd3dd450a68b5cc4efef100f2`. Earlier area, timing, FPGA and routing values are covariates. This is a new launch condition. In particular, the earlier maximum used any register path.

## Proposed instrument

Eight lanes each compute `Q ← (A + Q + cin) mod 2^32`. All of A is programmable. Each Q can be written privately and by broadcast. Only the carry bit changes during the measurement. Two independent copies per method permit a within-block comparison. Use Direct, Neural, Neural, Direct, Skip 8, Stagger, Stagger, Skip 8 in the primary, then exchange adjacent method identities in the other assignment. A logical exchange can also change the placement and routing. Record the result even if the direction does not change.

Use one ordinary clock, a common 112-stage data prefix, taps 110 through 125, and bypass capture within each lane. Add a dedicated buffer on the arithmetic branch immediately after the fork to reduce the load on the tap branch. Verify the actual implementation, including inserted hold cells. A mode that leaves the carry unchanged is a negative stimulus. The capture uses the next rising edge. Retain complete words across later clocks along with polarity, controls, a token, reference taps and state. The base controller period is 125 ns. None of these values are operating limits for an actual device.

Start with the pinned SG13CMOS5L flow, area strategy and earlier margins. Before routing compare the unconstrained mapped cell area with the gross two-tile area, 63,400.6 µm². Try 1×2 for both assignments when the larger estimate is at most 80% of the area. If either fails, or the screen exceeds that threshold, use 2×2 for both. Keep failed attempts. A denser alternative or changed controller is a separate follow-up. Do not discard a slow or adverse valid run. Record resets, negative controls, full readback, equivalence, clock coverage, path exceptions, extracted data and integration holds. No authorization to reserve, spend or submit follows.

## Questions fixed before the new controller results

1. **Input support.** At A and bitwise-complement Q, a low carry gives FFFFFFFF and a high carry gives 00000000. Every result bit must toggle in both directions for all A. Check that fact independently. Predict that at least one of the registered complementary inputs can excite all eight reported bit-31 paths simultaneously under the single-switch criterion in *each* matched layout at typical rising carry. Require side inputs at every traversed gate to be certified stable. This path forecast can fail even though the arithmetic identity holds. Report counts separately for settled directions and robust witnesses and retain the ordinary random reference panel.
2. **Decision transfer.** In functional mode query all 32 output bits, both source signs and both copies at the published typical, fast and slow views. Within each layout use the largest static required period per method. Ties at the printed resolution share a minimum. Predict Skip 8 at the typical corner on both assignments. Predict the neural choice needs strictly more time than Skip 8 in all six layout and corner combinations. Compare Direct and Stagger on the same basis. Report excess time, worst-period ratios and opposing ±25 ps sensitivities. Also report delays after removing the modeled arrival at the fork within each sign. Do not describe any relative advantage as measured.
3. **Offset and reference.** Predict that the slowest static arithmetic requirement lies in 20–100 ns in every matched view and exceeds the nonmeasurement register ceiling. Check the complete reference ordering in 12 layout, corner and source-sign combinations. Predict fewer than seven of the 12 have an adjacent nonascending modeled threshold. The earlier filter pair had seven. This comparison is descriptive because the logic and physical layout also differ. Compare bit-31 bypass and raw order with pairing within each copy before maxima. A detected bias or unobservable path remains a warning for hardware.

## Inputs and accounting

Use deterministic a priori panels. For draw i from 0 to 31 take the first eight bytes of SHA-256 of ASCII `sv-carry-line-v1/` followed by i in decimal with no padding. Read the two consecutive four-byte unsigned big-endian integers as A and Q. Preserve duplicates. The unconstrained reference is this sequence unchanged. The stress panel uses the same A and sets Q to its 32-bit complement. Four additional complementary examples use A equal to zero, FFFFFFFF, AAAAAAAA and 55555555. Test each polarity. Keep examples and stress cases out of the reference rate. The reference distribution covers inputs to this task. It cannot estimate how often a whole class of AI techniques wins.

Remain explicit about any unsupported sensor readings. Setup scores do not determine when a physical register fails. Gate truth tables cannot certify the absence of glitches, and a held pulse is not an observed clock. A release would require an independent integration and hardware protocol, waveform limits, calibrated observation, multiple identified packages, authorization and a separate public freeze before testing.
