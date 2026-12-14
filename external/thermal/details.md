# Fixed conventions after inspecting only the axes

The [inspection](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49410873850) verified [the panel](frame.json). The [original plan](plan.md) predates any counter reads. This specification adds the numerical conventions before the first counter analysis.

## Experiment population

Use every measured column. The two LEFT files contain 1,600 each and the two RIGHT files contain 1,696 each. In particular the LEFT placement vectors have 1,625 positions. Do not join them by offset. Keep choices within a single file and board. For all four bitstreams, use index zero on the singleton evaluation axis and the matching temperature index for each request. The full measured shape per file is 1 × 50 × 6 × columns × 101. The supplied ambient temperatures are 5, 15, 25, 35, 45 and 55 °C. We make no junction temperature or absolute frequency inference.

Sort the 50 integer serial values numerically rendered in decimal by the SHA-256 of the ASCII string `sv-temperature-v1/board/<decimal>`, with numerical order as the last tie break. This gives the same split and order in each file. Use the first 25 for calibration and compute results only on the remaining 25. Do not save these identifiers. Within each file sort zero-based measured column indexes the same way using `sv-temperature-v1/<file tag>/<index>` and each tag exactly as in [the catalog](catalog.json). Use consecutive groups of four in this order. There are 400, 400, 424 and 424 groups respectively. None is dropped. We make no claim about how these positions would map to a particular layout.

## Before and after the freeze

Take the 51st count in ascending order out of 101 uint32 readings, checking selection against a full sort. Count zeros and maximum integers and retain those repetitions in the calculation. A median at either integer endpoint withholds the entire comparison. This integer check cannot detect saturation at a lower undisclosed counter limit. Do not replace a weak location, board, reading or quartet. Verify the full digests, byte counts and metadata before reading any counter selections. These previously published records are public. The access separation is procedural. File hashing and HDF5 decompression are distinct from using values.

First allow all donor readings and only the 25 °C readings of the held-out boards. Preserve the four rules in this order.

1. Choose A unconditionally as a strict forecast.
2. Use the two minima of the local 25 °C medians.
3. Use the two minima after taking the per-position median target count over donors.
4. Multiply each local count by the per-position median donor ratio for that target relative to 25 °C and then take the two minima.

Use exact ratios and the 13th value for donor medians. A strict preference for A, a tie and a strict preference for B are encoded by 0, 1 and 2 respectively. Ties choose A. Hash the bytes in receiver, quartet and method order separately for each file and target. Hash the sorted, two-space indented JSON of this map including a final newline. Seal the digest and programs before starting the held-out reader. That reader must first regenerate the identical forecast. Only then may it read the other receiver temperatures. In addition to the four rules, use measured 45 °C on the same receiver for predicting 55 °C as a separate, higher-information comparison only. The primary test compares the scaled and local rules at 55 °C. The 5, 15, 35 and 45 °C targets are diagnostics.

## Reporting

For each observed choice define the count as the lower of its two medians. A wrong choice incurs 100 × (higher count − lower count) / lower count percent excess period. A tie in observed minima never incurs an error. Count a reversal only if forecast and truth are strict with opposite signs. Retain tied forecasts in the regret and error counts. Wins and losses compare errors to the local rule. Raw counts give every quartet one vote. For regret, weight each board equally, the four configurations equally within a board and every quartet equally within a configuration. Accumulate integer floors in units of one billionth of a percentage point. The resulting error of a mean or paired difference is strictly below one such unit before rounding. Print nine decimal places with half ties rounded to even.

Keep anonymous totals for each held-out board and bitstream in the declared order. No per-position outcomes, serials, frequencies or raw readings are retained. For each rule subtract the local regret on the same board. Count better, equal and worse at the accumulated precision. Report the range of all means omitting one receiver at a time. For the primary paired comparison draw 20,000 sets of 25 whole receivers with replacement, retaining every configuration in a draw and the same training set. Reuse the same draws for diagnostics. Take successive SHAKE-256 bytes from ASCII `sv-temperature-v1/paired/55`, reject values above 249 and take the rest modulo 25. Report sorted mean ranks 500 and 19,501 starting at one. This is a conditional empirical range for this panel. It ignores uncertainty from re-training, ambient control and the choice of dataset, and supplies no independent chip validation or proof of improved performance.
