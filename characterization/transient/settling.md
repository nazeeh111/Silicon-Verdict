# Slow-corner preflight failure

The [second run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49230575883) completed all fast and typical conditions, including the independent starting guess. At the slow corner the monitor on the arithmetic D inputs failed before the polarity calculation. The program stopped on `bad feedback level at D`. The failed-run archive contains the inverter pilot and 14 completed cases. No slow result is assigned to this run.

We have not seen the failing device voltages. Retain this as a failed attempt. Reproduce the exact original decks at all seven slow conditions, preserve the raw samples **before** checking and report unqualified cases, including which state and time failed. For every retained D show the normalized voltage and logic level at 400 ps before each macro clock, along with Q at the same times. A level outside [−0.1,0.2] or [0.8,1.1] in units of supply, or a different logic value, is an unresolved result. Do not shift the threshold or read a different sample to recover the original score.

## Separate, longer preparation

As a diagnostic only, add 4,500 ps of idle time with A and the command fixed before the entire launch and capture sequence. The command lead becomes 8,000 ps in place of 3,500 ps. Leave all other inputs, the pulse separation, reference handling and evaluation criteria unchanged. The longer preparation is additional to the published plan. Apply it at all three corners to avoid confounding delay with the protocol. Require both solver settings and both initial guesses to agree within 5 ps on each effective delay before using a repaired case. Confirm the effect of the extra lead at fast and typical conditions separately.

The [independent capture protocol](capture-plan.md) scores Q, not a D preflight, and retains its original launch time. Preserve and publish a failed first recurrence. If any slow guard fails on the actual capture protocol, the original series is inconclusive. The extra-settling procedure never replaces a missing result.
