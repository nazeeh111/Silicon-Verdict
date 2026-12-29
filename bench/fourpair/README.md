# Did a single selected bit reproduce both static winners?

**No individual case did.** The [static timing study](../../asic/fourway/) picks Signed on the original and Binary on the exchanged assignment. Among 818 supported word and bit combinations, none produced that ordered pair of winners at any of three corners. Many probes had three reversals, the same **number** as static timing. None reversed the same three pairs at any corner.

These are conditional path estimates from two simulated ASIC layouts. They are a retrospective analysis of already published [queries](../../asic/fourway/observability.md). The costs are the largest period over the two copies of each method on the same selected bit. Static costs use the largest period over every registered data bit on each copy. Neither table supplies an achievable physical boundary. All rows remain in this analysis, even where monitors could hide an endpoint.

[Paired operator protocol and artificial example](operator.md) · [All costs and bounds](estimates/probes.csv) · [Counts and input hashes](estimates/summary.json) · [Combined probes and the control limit](suites.md)

| Corner | Binary on both | Three reversals | Six reversals | Forced winner change under ±25 ps | Separate upper count too high |
|---|---:|---:|---:|---:|---:|
| Fast | 440 | 214 | 32 | 104 | 2 |
| Typical | 428 | 170 | 16 | 171 | 1 |
| Slow | 438 | 193 | 16 | 188 | 1 |

Counts use 818 probes per row. There are 626 distinct words and just 126 distinct eight-cost tables at each corner. Rows, corners and method pairs are dependent. The last two columns allow independent errors of up to 25 ps in each of the eight costs. This is a sensitivity calculation. No calibration gives those errors a probability interpretation.

**[Which choice is better on the same uncertain table?](pilot/)** Across 818 known probes the shared-table comparison settled 2,873 additional strict inequalities. Optimizing the upper loss bound still selected the nominal choices every time. The [paired pilot guide](pilot/operator.md) explains why three chips cannot establish a 90% population claim.

## Why a joint count matters

At the typical corner, `w24224-7` permits three distinct pairs to reverse if each pair is considered separately. At most two can reverse together. At the fast corner `w55936-7` and `w64128-7` have identical costs and an upper count of three instead of four. At the slow corner `w56992-7` permits at most two together out of three. The lower limits agree for all probe tables. Small counterexamples in the tests show that lower limits can also differ.

A reversal requires two strict directions of opposite sign. Equality on either assignment contributes zero. We enumerate all 75 possible weak orders of four real values per assignment. A tied group must occupy the intersection of its intervals. For strict groups from first to last, take the earliest point in that intersection at least one quarter of a femtosecond beyond the previous group. This works exactly for closed integer-femtosecond bounds. Across at most three strict steps the offset is at most three quarters of a femtosecond. Any feasible earlier lower endpoint must be at least one whole femtosecond below a later upper endpoint. Greedy placement thus succeeds for every feasible order. Endpoint sampling alone could miss a strict order.

Cross the feasible orders of the two assignments to count all strict inversions jointly. Track changes of the unique winner separately, retaining ties as a third possibility. A reader can [verify](independent.py) the same result using all pair inequalities of each ordered partition and recover an attaining example for each count from [the primary implementation](ranks.py). For the optional sensitivity calculation these bounds describe a box, with no assumption of a shared random distribution or of independent chip observations.

## How much could switching be worth?

For an equally weighted pair of assignments, first allow a different method on each. Then constrain the best choice to one common method. Given period vectors $x,y$, the **sum** of the extra periods is

$$
D=\min_i(x_i+y_i)-\min_i x_i-\min_i y_i.
$$

Divide by two for the mean. This compares two choices made **after** seeing the costs. The [earlier minimax analysis](../../benchmark/assignment/) instead makes a commitment before seeing the implementation context.

| Static corner | Combined excess (ps) | Allowed range with ±25 ps (ps) | Possible reversal counts |
|---|---:|---:|---|
| Fast | 131.997 | 81.997–181.997 | 2, 3 |
| Typical | 185.809 | 135.809–235.809 | 2, 3 |
| Slow | 305.550 | 255.550–355.550 | 3 |

For the minimum, raise each lower endpoint to at least the smallest upper endpoint in its assignment. This minimizes every individual regret simultaneously. For the maximum, fix any feasible winner in each assignment, lower that winner to its bottom endpoint and raise every other method to its top endpoint. All regrets weakly increase. Maximize over the two winner indices. A separate check enumerates all 256 choices of interval endpoints. The minimum has a vertex witness too, since we can choose the best common index at an optimum and minimize just that index's regret at a vertex.

## Reproduction

Use Python 3.12 or later from the repository root.

```sh
python3 -B -m bench.fourpair.raw
python3 -B -m bench.fourpair.estimates
python3 -B -m unittest -v bench.fourpair.test_bounds
```

The first command uses the original pinned query files, arithmetic lane addresses and firmware assignments to rederive 19,656 method costs. The second checks the 2,457 paired tables at both radii. It retains the actual interval inputs, counts and table digests. Each CSV row names its probe and corner. The sensitivity interval is exactly the nominal cost plus or minus 25,000 fs. A same-die assessment requires fresh raw readouts and separate registration.
