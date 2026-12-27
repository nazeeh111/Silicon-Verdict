# Which input population does a visible write represent?

## Prior information

The four issued E timing tables, their 82% starting setting and the
[status experiment](cross-results.md) were already inspected. The
[earlier D analysis](../common-results.md) counted arithmetic directions
and strict paths. The [selector construction](plan.md) used 4,536
inherited pairs and designed preloads. This analysis instead asks whether
throwing away a naturally hidden write changes a distribution of model
scores in the E layouts. The following panel, estimators and finite sample
are fixed before computing their values. No timing layout is held out.

Use the four 82% E layouts in [pins.json](pins.json) separately. Use
the 7,680 retained rows (uncompressed SHA-256
`50f85a4924fee80706437636790894a6ad83d00dd30c9c28d1ee82452c81beca`).
Primary corner is typical. Fast and slow are paired sensitivity checks.

## Exact population

The finite reference population has all ordered 32-bit words A and Q
and both initial carries c, each triple once. Both physical lanes start
with Q. Let k be the number of low ones in A XOR Q, possibly 32. For
each fixed c a class has 2 to the power 64 minus min(32, k+1) members.
For each lane independently select the largest required arithmetic
period among the reported paths whose endpoint changes in the reported
direction. Break ties in favor of the larger bit number. Check the
direction by arithmetic as well as by the prefix rule. When a lane has
no such path, retain the triple as unranked. Use this same selection
even if the write is hidden. Never substitute a slower visible path.

A nominated write is visible when the post-launch bit differs from Q.
Require this for both lanes at once. Count separately when the same
operand and carry can expose the same two writes on the bypass. For
matched E choose one inversion bit per physical lane. The tagged bypass
can only copy the final carry. Check the reported bypass end direction
at the chosen selector. The arithmetic calculation uses the reported
zero-selector query. We do not assume identical path delay with other
settings. Only endpoint directions are tested here. Stable internal
side inputs, relative order of real transitions and error probabilities
require separate evidence.

## Estimands

Take Direct minus Neural in integer fs. Choose the smaller of the two
unconditional worst arithmetic periods across both directions and all
bits of the layout. Use Direct on ties. For every rankable triple
record the excess of this fixed pick over the smaller directional score.
The main comparison is the mean excess over all rankable triples versus
the mean after additionally requiring both arithmetic writes to be
visible. Report the mean signed gap, the probability of disagreement
above 50 ps on both sides, the number unranked and all denominators.
Keep exact fractions. Also report a reference that weights each
rankable (c, k) equally. Retain all four outcomes including exact ties.
No effect size or sign was specified.

Under uniform inputs Q is independent of A XOR Q. For d distinct
nominated positions, the probability of observing both arithmetic
writes within a rankable class should equal 2 to the power minus d.
Use inverse probabilities 2 or 4 to recover the complete rankable
distribution, and verify the identity by exhaustive enumeration at
small widths. The correction applies to the class scores. A physical
failure can depend on Q within the class. The correction does not
recover such a failure rate. Tagged joint bypass exposure can have
zero probability even for a rankable class.

## Check on an unfiltered input stream

Take 4,096 triples, shared across all layouts and corners. For index j
from 0 through 4095 compute SHA-256 of the ASCII string
`sv-visible-reference-v1/` followed by the ordinary decimal digits of j.
Read A and Q from bytes 0 through 3 and 4 through 7 respectively, most
significant byte first. Use the low bit of byte 8 for c. Keep duplicates,
hidden cases and missing paths. Generate each word independently of
the timing table. Save the complete input stream digest. Compare the
ordinary sample, visible-only sample and normalized inverse-weighted
sample to the exact rankable means. The fixed sample is a regression
check. It need not improve every estimate. Make no claim of stochastic
independence or laboratory validation from this one stream.

**HOLD.** Everything above uses archived predictions and integer
arithmetic. It requires no fabrication, payment or connection to a device.
