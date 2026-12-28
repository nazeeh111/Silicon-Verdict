# Protect the least-covered assignment and corner

## Follow-up after the registered comparison

This question arose after seeing the [four-level results](results.json). Keep those results and the original objective unchanged. Treat this exercise as an additional decision analysis on known models. Two independent solvers agreed on all 56 original grid choices, yet the mean-maximizing expanded-query four-level solution for the shared-period rule covered no inputs in either typical-corner configuration. A better mean can leave entire conditions untested.

Use the same both-direction query, two matched E layouts, three library corners, unaltered operand distribution, strict 50 ps forecast margin and visibility rule. Count all input triples, including unexposed ones, in each denominator. Retain the 25 ps static forecast radius and 25 ps clock tolerance for the main comparisons. These are illustrative values and confer no hardware authorization. Variable lane-specific jitter can invalidate inference from a single separating period. Reuse the two-separation rule as the stronger comparator.

## Questions fixed before solving this follow-up

1. How many nominal settings are needed for **any** positive modeled exposure in all six configurations? Check separately for one and two separating requests per input. Retain infeasibility. Check mutual separation of the three corner supports and prove any lower bound on the count.
2. For each rule compare four levels and the smallest count that can protect all configurations at 25 ps clock tolerance. Maximize the minimum covered fraction across the six configurations. Break ties by greater mean then the lexicographically earlier increasing grid. Use the original mean-maximizing result when a strictly positive minimum is impossible. Report the six values as well. Report the best mean at that same cost, and the difference from optimizing the floor. Do not treat a small positive value as a useful manufacturing guarantee.
3. For four shared-period levels and six two-separation levels, find the largest integer request tolerance in 1–650 ps for which every configuration can get some exposure. The 25 ps forecast radius stays fixed. Use a witness and prove the next tolerance impossible or mark a censored value at the cap. This question concerns a joint population, not every input. Do not tighten the clock assumption in response to the result.

Use a common positive integer-picosecond schedule with adjacent spacing at least twice the tolerance plus one. Require the first request to exceed the tolerance. Charge all nominal levels, including any padding. Check the optimum independently. This is a mathematical instrument requirement before considering supply, environment, pulse shape, clock distribution, glitches, latency, wafer variation and whether any earlier control has failed. No operating instructions follow.
