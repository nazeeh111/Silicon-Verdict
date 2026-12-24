# Do the selected operands hold up when we actually stop?

24 December 2026. The [cost search](costs.json) has produced the same list for both denominators, using the full response tables of the four digital images. The earlier [one-edge](../../live/) sweeps and the separate [five-address protocol](plan.md) are development work. The multi-edge serial comparison of those five addresses was launched before this registration. This new experiment uses only the three newly selected addresses. This is an integration test on training configurations.

## Acquisition

Use address numbers 13580, 351 and 8251 in that order. Treat the inputs as A plus 256 Q. At each address run the first three independent command packets from the original driver's preflight function, corresponding to one, two and three arithmetic edges. The selections are fixed over a path and asserted throughout each arithmetic burst. All arithmetic lanes are enabled. Each trial resets, broadcasts Q and arms the controller before the selected burst. These are additional slow functional checks only. They cannot replace the separate preflight of an actual paired timing measurement.

Use the original image, the exchange and their two no-carry remaps in the macOS layout records. Include every shared-LUT or shared-carry singleton and unordered pair in the published dictionaries, and one healthy control per image. Exclude only the original two out-of-panel rows 42 as before. Preserve all 3,170 processes in the denominator, including ties.

Run the decoded controller in Verilator and send requests over its simulated UART one trial at a time. Let the firmware comparator read complete payloads. End the process on the **first** bad payload, including control mismatches. Do not consult arithmetic forecasts, future stop indices, sample columns, or expected intervention responses in the acquisition. Keep all wire bytes, process boundaries and status including aborts. Any transport, setup, reset, idle-pulse, CRC or witness failure is a failed experiment. Never count an absent result as a clean outcome.

## Frozen comparisons

1. Provided the command boundary is maintained, every transmitted eight-byte arithmetic word should agree with the corresponding single-edge dictionary at the last step of the healthy trajectory, up to and including the first rejection. Independently reproduce this projection from raw columns. The controller is expected to issue at most nine packets per process, and at most 3,822 packets across labels if the model holds. A control can stop a path earlier. Count any discrepancy, including any arithmetic disagreement on a control-rejected trial.
2. Predict full acceptance only within the healthy arithmetic class of each image. Of 58 healthy-equivalent labels across the four images, predict at least one nonzero one will be rejected by controls. Compare measured transaction counts to the arithmetic-only cost, separating rejected arithmetic, control-only mismatches, both and clean stops. Preserve the conditional arithmetic cost even when controls save probes.
3. Verify the returned pin bytes twice, using the firmware protocol and a second wire reader. Preserve explicit closure on the last clean response. A correct rejection is not a successful timing trial or a unique fault diagnosis. No source, FPGA or silicon measurement is involved.
