# Why the budget changes when two lane orders must agree

The [registered question](plan.md) concerns two targets. This later analysis asks about any number of targets, unequal masks and a design tuned to the published endpoint table. With the same logical operands across both orders, the two matched controllers can require **four** writes to expose their previous values. Guaranteeing 99.5% of uniform inputs against arbitrary fixed choices takes **32** independently selectable lane positions in total. A solution fitted to the earlier endpoints needs **21**. That solution can fall to **71.4355%** on other legal choices. The two budgets answer different questions.

[Proof checker](allocation.py) · [Enumeration](records/allocations.json) · [Specialized optimizer](specific.py) · [Certificate](records/specific.json) · [Independent tests](test_allocation.py)

## What counts as one position?

We have m lanes and n bits per lane. All lanes receive the same independent uniform A, Q and starting carry c. Lanes may belong to different copies of a controller tested sequentially. Each lane has one private binary control. It can invert a fixed subset of its stored word, then undo that inversion at its adder input. A lane position is a pair consisting of a lane and a bit in its invertible subset. A budget B counts these pairs. It gives no estimate of standard cells, placement area, power or clock time.

A class fixes c and the run length k of low ones in A XOR Q. In each lane one changing bit is nominated. Positions can repeat. The controller chooses its inversion after receiving the target. Success means that every nominated bit differs from the stored value. Each control serves one nominated bit in one lane. No simultaneous guarantee for all changing bits in the same lane is implied.

## Exact guarantee

Let q be integer division of B by m. The best worst-case probability over **all** fixed subsets is

```text
1 − (2/3) × 2^(−q) × (1 − 4^(−r)).
```

For targets fixed within each carry class use r = min(m, n − q). If targets may depend on the particular operands within their class use r = n − q. A design protecting the low q bits in every lane attains each guarantee. Unspent positions below the next multiple of m cannot improve the worst case.

### Attainment

Let L = min(k + 1, n) be the number of changing bits. Conditional on a class, Q is uniform. At every unprotected target its initial sum bit is already determined by c and k. That Q bit must equal the initial sum bit to differ from the final sum bit. Two lanes requiring the same bit impose one condition. The success probability for a fixed tuple with d distinct unprotected positions is therefore 2^(−d).

Under the low-q design the most demanding tuple chooses as many distinct unprotected positions as possible, so d = min(m, max(0, L − q)). If targets depend on Q, the adversary can choose any failing position. To guarantee success, every one of the max(0, L − q) unprotected changing positions must satisfy its condition. In both cases d is at most r. For positive i ≤ r, the probability d ≥ i is 2^(−q−i+1). The expected loss from d constraints is the sum of 2^(−i) times those probabilities. Summing this geometric progression gives the stated result, including the all-propagating tail.

### Why a different allocation cannot do better

If some lane leaves a bit j below q unprotected, select it whenever k ≥ j. At least 2^(−j−1) of the population fails, at least 2^(−q). That already exceeds the loss of the low-q design.

Otherwise all m lanes protect the low q bits. There are fewer than m extra lane positions. For a given class assign the next d distinct changing positions to consecutive lanes in cyclic order. The m possible rotations use disjoint lane-position pairs. Each extra protected position can block at most one rotation. At least one complete assignment survives. If there are spare lanes, give them any changing position. This attains d distinct unprotected demands for the fixed-target adversary. For the adaptive adversary, every position at or above q remains unprotected in at least one lane. That is enough to select any failing position after observing Q.

### Consequences for 32-bit adders

| Targets per input | Total budget to reach 99.5%, fixed | Total budget to reach 99.5%, adaptive |
|---|---:|---:|
| One | 7 | 8 |
| Two, one per lane | 14 | 16 |
| Three | 24 | 24 |
| Four, across both orders | 32 | 32 |

The fixed-target optimum for four lanes is 16,299/16,384 at any budget from 28 to 31 and 32,683/32,768 at 32. Only 0, 8 and 32 low bits per lane have cell maps. Enumerating every mask multiset for n and m from 1 through 4 represents 74,954 ordered allocations after counting permutations. For each, the checker groups the actual sums of all input triples, tries every set of demands, and compares the best observed coverage at each cost with the formula.

## Fitting the old endpoint table

For the [published E positions](../bypass/records/directions/classes.csv) we require the same uniform inputs to expose both targets in both orders. We impose the 99.5% threshold separately at each of the three library corners. The four masks remain fixed across corners. This is a retrospective calculation. It does not estimate a new placement's target choices.

1. Every target in a class with k ≤ 4 must be protected. Omitting one loses at least half that class, which exceeds the entire 0.5% allowance. This forces 16 lane positions.
2. Through k = 7 there are only eight additional candidate positions. The 256 subsets cover every way to spend the remaining budget in these classes. Spending anywhere else cannot help this prefix.
3. At total cost 20 the smallest worst-corner loss on this prefix alone is 3/512, greater than 1/200. At cost 21 two allocations survive. Both must spend every position inside the prefix.
4. Rechecking all classes eliminates one. The unique surviving four masks in order are `00000017`, `00000079`, `00000037` and `0000007F` in hexadecimal. They apply to physical lanes 0 and 1 of the original assignment, then physical lanes 0 and 1 of the exchange. The least coverage across corners is 17,102,648,165/17,179,869,184, about 99.5505%.

A second implementation checks the result using integer failure counts. To challenge the fitted masks, it enumerates all possible four-position nominations through k = 7. Four distinct unprotected demands are possible there and at every longer run. Summing these worst-case losses leaves 1,463/2,048. An allocation tuned to particular endpoints should therefore be checked again after implementation.

Run offline from the repository root.

```sh
python3 -B -m asic.carrytile.encoded.allocation
python3 -B -m asic.carrytile.encoded.specific
python3 -B -m unittest -v asic.carrytile.encoded.test_allocation
```
