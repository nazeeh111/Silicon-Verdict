# The 60% test stopped at one private budget

**The three-credit prediction failed to transfer.** The registered solver has no complete schedule for this pair. A full minimum-cost result, savings and a gate coverage rate for that solver are unavailable. Do not pool any subsequent diagnostic with its result.

Read the [protocol](capacity.md), [initial sweep](records/60/original.json) and [stopping record](records/60/stopped.json) in that order. A different placement of the same four arithmetic circuits is a narrow transfer test. The comparison is sensitive to the selected critical paths and their directions.

| 60% layout and direction | Budgets | Failed two-credit cases | Failed after extension |
|---|---:|---:|---:|
| Primary falling | 13 | 0 | 0 |
| Primary rising | 25 | 0 | 0 |
| Exchange falling | 14 | 0 | 0 |
| Exchange rising | 26 | 1 | 1 |

The exception has six private slots. The scalar replay enumerates all 6,561 two-credit and 65,536 three-credit vectors. Both methods provide a lower bound of 19 broadcasts. The original witness search fails at that count. There is no further price search. The 77 completed budgets and one unresolved budget are an inventory of this pair only. Relabeling the latter a tie, excluding it or using the first complete layout would change the question.

From the repository root, `python3 -B -m asic.carryjoint.stopped` verifies the original refusal, including the full scalar searches. The nonzero exit when calling `python3 -B -m asic.carryjoint.capacity 60` directly is intentional. The command `python3 -B -m asic.carryjoint.trials 60 --raw` verifies the six local timing reports. Use `--fetch` on a new checkout for full provenance.

## A separate exploratory question

The following analysis begins after the stopped test. It does not revise that test. Input support on the retry layouts has yet to be computed.

A lane with 25 distinct requests needs at least 19 broadcasts if six private loads are available. If 19 broadcasts suffice, **all 19 must be in that lane**. A word outside the lane would take up a broadcast slot without reducing the 25 requests. It is sufficient to test each of the 177,100 ways to omit six of these 25 classes, checking the other seven lanes on each candidate. A feasible 19-word set would expose a construction bug. Otherwise, finding a 20-word witness would prove the exact value. Test both possibilities independently. Stop if the evidence does not decide the budget.

If resolved, issue an exploratory command file with a distinct identity. Keep the other budgets, word construction, overhead model and verification rules fixed. Archive the new commands before checking internal path support. Only the unchanged primary 64% follow-up and this separate exploratory 60% replay may report command coverage. Keep eligibility, signed pairs, strict side inputs and cofactor support separate in both. All quantities concern simulated gates or modeled clocks.
