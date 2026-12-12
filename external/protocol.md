# External instrument check

Use two independent public projects to exercise the acquisition and calibration reasoning on existing physical recordings. Neither project contains Silicon Verdict implementations. These data stay outside project training, rank reversal counts, physical submissions, cost comparisons and claims about AI. All files are historical. Metadata, documentation, headers and some initial simulation and run lines have already been visible. The split below is a held-out reanalysis, with no priority or prospective-data claim.

## Temperature transfer

Use JNW-TEMP at [821dde1](https://github.com/wulffern/jnw-tt-2025/tree/821dde1e07d8d2c4fd8d62f4a36d777d13c148b4/meas). Use all 14 rows of the August 3 chamber summary and keep each channel's recorded rate and the reported reference temperature together. Verify trace coverage. For positions 1, 4, 7, 10 and 14 in ascending setpoint order, fit each channel's measured rate to reference temperature by ordinary least squares. Compare affine calibration with an added quadratic term, normalizing rates using the two extreme training rows. No refitting on the other nine conditions. Score temperature errors in degrees Celsius.

For each model class, choose one sensor using the lower mean absolute leave-one-training-point-out error. Break exact ties in favor of GR06. Report the held-out mean absolute error, maximum error, and excess absolute error against the better channel at each held-out condition. Compare the four fixed choices, their identical-weight mean over channels for each model and the hindsight oracle. The unit is a reported chamber condition. Do not infer independent dies, a universal device law, or a speed ranking of equivalent logic. Summarize sensitivity to removing one test temperature at a time. Never treat readings inside a dwell as independent replications.

## IHP oscillator readback

Use the [ASICONE RO measurements](https://github.com/ckdur/asicone_sg13g2/tree/4e61b8615d57dcd5026343e0f022a0949b020b3a/report/data/ro_20261029). Read the raw first UART run and the supplied simulation tables, using the source's gate definition and reported divided-output units. Use every dedicated ring-alone test block and both-enabled test block. Compare with the typical 1.2 V, 27 °C simulated pad/output predictions for each ring whenever an observed signal is identified. For the room-temperature bench this comparison includes uncorrected environmental mismatch. A no-start or silent output is an availability issue. Exclude it from the period-ratio calculation and disclose the count. Never infer an infinite measured delay or convert a failed read into an oscillator frequency. Do not pool the two different oscillator structures as replicas or include other run modes in the primary contrast.

These checks have no bearing on approval to purchase equipment or submit a chip.
