# Does one reported transition hide a different winner?

This is a follow-up on the [uniform input audit](population-results.md).
The status and density comparison, the four routed designs, all three
corners and the one-direction tables are known. No directional result from
the new queries was used to set the analysis. No manufacturing, spending or
hardware operation is part of this test.

## What changes

Keep the four E layouts with the 82% placement request, the routed netlists,
SDC, nominal SPEF, corner libraries, tool revision, state assignments,
clock uncertainty, path groups and arithmetic launch controls. Verify
each byte against the earlier [delivery records](records/). Query from
the same launching register through the same 112-stage line and the
arithmetic isolation gate, separately for each carry direction. Instead
of asking only for the latest path per data endpoint, repeat that request
once for each **ending** direction at that endpoint. Use separate OpenSTA
processes for each of the four stable assignments to setting bits 4 and 5.
No bypass path may enter this new table. Both lane orders and both E
variants remain in the experiment, including the tagged negative control
in which those two bits have no bypass function.

This gives 12,288 directional slots (4 layouts, 3 corners, 4 settings,
2 launches, 2 lanes, 32 bits and 2 end directions). Keep the raw reports
including empty groups. Reproduce the old zero-setting arithmetic query
as a positive control. Expect its original path scores and directions
to replay, and the larger of the two new scores at each bit to reproduce
the older period exactly. Check the earlier direction itself, allowing
a tie. A missing opposite path is an unavailable slot, never a zero delay.
Do not force an equality if the tool disagrees. Flag the discrepancy and
stop before comparing populations if the old control cannot be recovered.

## Fixed comparisons

Apply the same endpoint rule, carry classes, exact weights, larger-bit tie
break and illustrative input stream as [before](population.md). Gate
directions are necessary conditions only. This is a model of path scores,
not an assertion about which internal pins transition.

1. The primary reporting unit is one of four typical-corner layouts at
   setting zero. Use the Direct minus Neural gap in femtoseconds. Count
   defined classes and the fraction of the full uniform population they
   represent. The forecast is that both ending directions are available
   for every position, that both adders can then be scored for every
   input and that each unconditional worst period is unchanged. Preserve
   any exception. A missing class stays outside that mean.
2. Compare the old mean to the new mean, first on the **same inputs**
   and then including newly rankable inputs. Record the exact decomposition
   into the change in the best eligible path on the old support and the
   change caused by adding inputs. The old support must be a subset of
   the new one. A lane maximum cannot decrease on the old support.
   Count signed winner changes and strict changes (both magnitudes over
   50 ps), exact ties, and the two weighted mean changes separately.
3. For the new table compute the uniform mean, mean giving each available
   carry class equal weight, naturally visible mean and mean excess of
   choosing the unconditional winner. Use the same two- or four-fold
   correction for visible arithmetic writes. Keep both exact fractions
   and the 4,096-input stream. Count same-input bypass exposure separately.
   Do not fit a correction to these results.
4. Treat the three nonzero settings as controls. Compare the availability,
   period, pin path and its directions for each slot to setting zero.
   Predict no arithmetic changes. If there are any, keep all four
   results and do not transfer a zero-setting path to a masked experiment
   without qualification. The tagged control must be counted as well.
5. Fast and slow are sensitivity checks on the same placements. They do
   not increase the number of independent layouts. There was no forecast
   of which mean gap would change sign. The paper must distinguish this
   extension from the earlier held-out placement comparison.

Use exact reported times and verify the printed slack by single-precision
subtraction. Keep unmodified report bytes, the command text and hashes
of the analysis inputs. A missing cache or infrastructure error may be
repaired without changing the analysis. Preserve the earlier attempt.
Data from this inquiry cannot replace a frozen hardware forecast.
All designs remain on **HOLD**.
