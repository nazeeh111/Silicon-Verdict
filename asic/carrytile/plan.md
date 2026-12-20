# Can two full-width adders share the smallest instrument?

The [dated IHP 27a drawing](../../characterization/shuttle27/space/) showed fourteen openings, all in one row. This ruled out the earlier [1×2](../carryspan/) and [2×2](../carryjoint/) rectangles with existing allocations held fixed. The two-rectangle case with distinct selector branches has 48 candidate pairs of 1×1 sites. These are geometrical possibilities on one snapshot. Availability, multi-project grouping, access, prices and integration remain unconfirmed.

## Choice before any single-tile placement

A standalone Yosys screening run mapped a Direct and Neural pair at 19,341.3528 µm². The Skip 8 and Stagger pair mapped at 19,664.2782 µm². With the same controller, Direct, Neural and Skip 8 together needed 24,531.0660 µm². All four needed 29,560.8852 µm². These are approximately 62%, 63%, 78% and 94% of the gross 31,318.4 µm² tile. The fractions exclude clock trees, margins, physical repairs and wiring. Keep two lanes per site. Keep the full width, stopped reads of every result bit, private loading, the two gated branches, the 112-stage fork and all sixteen reference taps through stage 140. Preserve the 125 ns integration clock constraint and 250 ps timing allowance. Use the same clock for all 142 registers.

The primary comparison is the known ranking reversal between Direct and Neural on the previous [repeated placements](../carryjoint/). Neural is the small Trace-RTL pilot design. The second comparison pits Neural against conventional Skip 8, the strongest prior implementation. The third closes the triangle with Direct and Skip 8. Each comparison uses two independent hardenings, with assignment to the two read addresses reversed. A lane address does not fix a physical site. Report actual coordinates. Each of the three programs occurs twice at each address and has both of the others as neighbors. All six layouts represent a design study. A complete purchase is neither required nor authorized.

| Pair and order | Address 00 | Address 04 | Purpose |
|---|---|---|---|
| carrytile | Direct | Neural | Original prediction |
| carryfliptile | Neural | Direct | Exchange |
| carryrace | Neural | Skip 8 | Strong conventional comparison |
| carryfliprace | Skip 8 | Neural | Exchange |
| carrybase | Direct | Skip 8 | Conventional comparison |
| carryflipbase | Skip 8 | Direct | Exchange |

Use a placement density target of 76% for all six. Keep the existing physical settings for the isolated controller. Run every pair regardless of earlier results. For a failed initial placement explicitly reporting insufficient target density, allow one repeat of **both** members of that pair at 82% with all other settings fixed. No retries on rank or loss. Retain the original failures and report any other revisions as exploratory. Rebuilding unchanged inputs after a runner or network error is an infrastructure repeat. Preserve the first diagnostic.

## Falsifiable checks

1. Predict that both Direct and Neural assignments can be routed with the original references and that at least four of the six original runs have zero reported negative setup, hold, slew, capacitance, fanout and antenna violations and pass the gate test. Record exclusions even when logic is correct. Keep density, standalone geometry, hierarchical device checks, extraction and top-level integration separate. Only integration with organizer review could qualify a final version.
2. Replay 32 reference and 72 stress inputs, each with both polarities on each branch. Include the 128 private and control trials. Require 544 trials and 15,776 checked data bytes per model, plus guards including absent addresses and a counter saturation case. Compare the combinational transition and output functions at every state and command against the 32-bit modular sum, with failing controls. Check the actual delayed paths and identify unintended cross-lane connections independently of Boolean equivalence.
3. Score each program by the maximum required setup period across 32 arithmetic outputs and both launch polarities, with nominal wire parasitics, in each of fast, typical and slow cells. Predict that Skip 8 wins every matched comparison in which it appears. Predict that Direct and Neural exchange order for at least one corner. A reversal is resolved only if the absolute difference exceeds 50 ps in both assignments, allowing independent 25 ps perturbations per score. Retain ties and close decisions, report the cost of choosing the slower implementation in ps and keep disqualified circuits visible and separate. The three pairwise contrasts involve different placements. Report any strict cycle without pooling into a global ranking.
4. Predict strictly increasing reference periods in all 36 layout, corner and polarity views, with both arithmetic maxima more than 50 ps inside the reference span in every view. Check the estimated bypass intervals separately. Keep every missing, inverted or unresolved interval. The nominal timing view does not bound process, voltage, temperature or the external pulse waveform.
5. Assess the lowest-cost experiment in which **both** members of a pair clear the same screens. Preserve the preordered priority above, the physical site and waveform restrictions, and the option of spending zero. Never count two macros on a common die as independent chips. Existing layouts and these three programs were already examined, so this tests implementation transfer and cannot establish generalization to new algorithms.

All generated outputs remain on hold. No hardware observation, measured performance, foundry acceptance, availability claim, reservation or expenditure follows from this plan.
