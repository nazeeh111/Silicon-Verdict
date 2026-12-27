# Additional checks of the four routed controls

This is a separate process experiment specified after receipt of all four
macro kits. The [original timing hypotheses](layout.md) still apply. Every
GDS stream is identified by the [build registry](pins.json). Keep all four
arms even if a check fails. No carrier integration, hardware operation or
submission is authorized.

The 27a device and density tests use the same detached procedure as the
[earlier placement experiment](../density78/carrier.py). For each delivered
macro compare the unmodified stream against the first fill proposal under
that procedure. Retain the 420 nm edge clearance, two strict scans, 26
combined M2 scans and the existing conditional line and patch sequence.
Stop at the first scheduled exit. No new geometric search is part of this
comparison. The target is 10,961,425,440 square nanometres of M2 coverage
(35% of this tile). Seal the stream hashes before running the decks.

Based on the earlier one-tile layouts, expect each isolated bare stream to
fail the metal-density screen. Report the rule names and all counts, whether
the detached fill reaches the threshold or falls short, and both device
comparisons per stream. Compare Magic extractions for bare, filler and
drawing interpretations. The last interpretation is an extraction control.
A device match or an isolated density pass gives no evidence of powered
operation. Do not substitute any altered stream for the issued layout, or
reuse the bare SPEF as the parasitics of a filled chip.

For each reported number retain the job, immutable report manifest and
software revision. The timing comparison uses the issued macro SPEF and all
three corner libraries. Report any missing endpoint, unexpected transition,
unmet prediction or failed stage. Record an infrastructure retry separately
from the completed experiment. Report no statistical replication across
corners or selector settings. Both share the same geometry.
