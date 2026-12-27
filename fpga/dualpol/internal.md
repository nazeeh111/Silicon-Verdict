# Does the simulated launch traverse the reported path?

This is a follow-up using known endpoint scores and existing designs.
The [four routed comparisons](../../asic/carrytile/bypass/results.md),
[endpoint table](../../asic/carrytile/bypass/records/timing/comparison.json),
[FPGA source](https://github.com/nazeeh111/Silicon-Verdict/commit/eae725d07a7c1e9bb9b77892cfffc18271ba46f4)
and [decoded outputs](https://github.com/nazeeh111/Silicon-Verdict/tree/51f8a830db599ddb686039383e23c9f23466573c/audit/offset-reports)
are already available. The simultaneous endpoint and selector arithmetic
is known. This protocol fixes the internal comparisons before observing
the new hierarchical gate captures. No layout or timing prediction is
held out by this exercise.

## Inputs

Use each of the four [issued E netlists](../../asic/carrytile/bypass/pins.json)
with the pinned SG13CMOS5L functional cell models. Keep every one of
the 2,409 commands per image. Compare the 19 final ASIC bytes per command
to the recorded FPGA session, including the two additional C1 edges.
Retain discrepancies, including every partial or nonbinary response.
With a bank mismatch, missing acquisition or unbound path, do not report
a complete replay. A discrepancy never authorizes a hardware inference.

For each layout, corner and initial carry use the two separate lane maxima
of the arithmetic query for that launch direction, retaining both target
bits and signs. These 24 pairs define the primary sample. Require a unique
maximum in each lane. Keep the three split-word cases separate from
shared-word comparisons. The selected arithmetic period is a model
quantity. For common words the 33 values of the low propagate count exhaust
possible arithmetic directions. At count k, a bit j changes if j ≤ k and
its initial value is the incoming carry XOR the predicate j < k.
At the selected target positions, making A equal to the incoming carry
also makes each preload equal to its initial sum bit. The program minimizes
the larger period deficit within this directional criterion only.

## Observations before and after the first C1 edge

Observe the carry source, each intervening input and output and the
destination D on each registered arithmetic path. Inspect the same
bit in the bypass view using its actual selector. Save the other inputs
of each traversed gate. Use passive hierarchical reads, without editing
the routed netlist. Sample after C1 is stable but before the rising edge,
then at the following falling edge. These are settled functional states.
The two clock labels do not imply any delay annotation.

For each of 48 lane targets compare three operations.

1. Use the original zero-selector arithmetic setting from the timing run.
2. Use arithmetic with the two selector bits requested by the stimulus.
   Apply the same path as a logical check. Only the first operation has
   a zero-selector timing claim when the bits differ.
3. Use the reported bypass path from the selected view.
   Score its own reported polarity first. Also ask whether it has the
   desired arithmetic polarity.

Compare each true launch with a separate held-carry control, identical
apart from setting bit 6. The first 30 endpoint probes per layout already
include controls for operations 2 and 3. Append one arithmetic control
with selector zero for each of the six layout-specific corner and carry
pairs, even where duplicated. This gives 2,415 shots per routed netlist.
Equal stimuli, corners and circuit instances are dependent.

## Tests

For every operation record each of the following independently.

* Across the actual rising edge, all nominated pins must move in their
  reported directions. For the stricter test require every off-path input
  to the same gates to remain equal in both samples.
* Repeat both tests using the held control's post-edge snapshot as the
  starting state and the active post-edge snapshot as the final state.
  These are two trials. Only the first test examines a single clock edge.
* Check each destination against the intended initial preload, both after
  the held launch and after the active one. A tagged bypass can fail to
  reproduce the arithmetic transition even when its own path toggles.
* Compare the two lanes jointly, separating common and unequal inputs.
  Tabulate cases where the fixed-control comparison would overstate
  the stricter single-edge count. Retain disconfirming and ambiguous cases.

For the arithmetic and matched bypass pairs, the operational question is
whether agreement of settled outputs alone guarantees the stricter
single-edge condition. One counterexample rejects this implication for
the tested probes. Any failure applies to the selected paths and inputs
only. Internal reconvergence, masking, hazard duration, actual setup time,
maximum frequency, energy and manufactured behavior require further
evidence. No pair counts as a separate die or a new measured ranking.
