# Follow-up on the remaining M2 marker

Both [one-tile first attempts](single.md) left M2 below 35%. Keep those records and the original four-marker layouts. This adaptive test applies two existing algorithms to both assignments. Treat 1 µm side and 420 nm Euclidean spacing as an exploratory interpretation of the manual. Technology parameters for the stricter interpretation still require resolution.

1. Reuse the [26-way scan and min-cut combination](../density/refinement.md), including the old 25 nm choices. Require the resulting seed to retain at least the prior M2 area. Store every seed rectangle and the area history.
2. Use the [fixed six passes](../density/local.md) and one hole-filling pass. Check both seed and output against the independent GDS parser, distances, global area and the manual upper bound. Keep M3, M4 and TM1 byte-identical to the diagnostic proposals. Allow no replacement or movement of drawn metal.
3. Rerun all four decks, LVS and both fault controls. Retain even a failing attempt. Neither geometry nor device results establish electrical equivalence to a pre-fill extraction.

Use `fill-demo.yml` with `panel_four` or `panel_exchange4` and `refine=true`. Do not replace a tapeout input. Require a separate extraction experiment before interpreting capacitance on these changed copies.
