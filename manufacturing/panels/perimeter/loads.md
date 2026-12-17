# Which fill would we choose without knowing the critical wire?

**Within this two-copy passive model, the 285 nm copy has the smaller worst-case excess load for every allowed concentration of signal importance.** The conclusion is sensitive to the choice of wires. Remove `lane_13.b[1]` and the unrestricted comparison of the remaining 365 signals favors the 210 nm copy.

This is an exploratory analysis of **printed model capacitors** after seeing the selected geometry. It cannot select a fabrication layout by itself. The old and new patterns differ throughout the layout. The comparison cannot isolate a causal effect of the extra 75 nm of perimeter spacing.

[New geometry](README.md) · [Earlier 210 nm calculation](../../loading/single/edge-four/) · [Signal intervals](records/loads/signals.csv) · [Exact per-net values](records/loads/exact.csv) · [Risk by cap](records/loads/frontier.csv) · [Certificate](records/loads/certificate.json)

## Matched networks

The two inputs have the same placed netlist, test paths, net assignments and bare network. The checker reconstructs the three Magic outputs, tests the transistor graphs and reuses a prior bijection only when the complete recovered device graph agrees. The [new solution](records/loads/summary.json) covers 7,813 device-connected nets and 17,234 transistor fingers. For each selected net, force a unit change there and hold the other device-connected nets at zero. Minimize the quadratic energy over floating nodes. Compare exact elimination on the bare and filler networks with independently bounded loads. The drawing-purpose variant serves as a control. The resistance network, active drivers, multiple switching inputs, power delivery and timing never enter this calculation.

The union includes 366 signals on recorded paths. The original target is missing one lane-13 chain, and that unresolved case stays in the source record. The common-input set supplies other paths in that lane. Populations overlap. The first table compares the selected 285 nm geometry against the bare layout.

| Path set | Signals | Lower | Equal | Higher | Largest absolute change (fF) |
|---|---:|---:|---:|---:|---:|
| Target data | 51 | 46 | 0 | 5 | 0.447280 |
| Target clocks | 12 | 12 | 0 | 0 | 0.253994 |
| Common data | 344 | 279 | 6 | 59 | 0.638072 |
| Common clocks | 20 | 19 | 0 | 1 | 0.266717 |

## Cost of a decision

Now compare the two **filled** copies on the same nets. Let $d_i=C_{285,i}-C_{210,i}$. A decision maker must select one of the two geometries before learning which nets matter. Use a weighted mean of passive capacitance with $w_i\ge0$, $\sum_i w_i=1$ and $w_i\le\lambda$, for $\lambda\in[1/n,1]$. For fixed weights, the cost of choosing 285 is $[\sum_i w_i d_i]_+$ and the cost of choosing 210 is $[-\sum_i w_i d_i]_+$. Each compares that choice to the better of the same two geometries at the same weights. Maximize each cost separately over the allowed weights.

At $\lambda=1$ an adversary may select just one wire. With all 366 signals, choosing 210 permits an excess of 0.107950 fF on `lane_13.b[1]`. Choosing 285 permits 0.063600 fF on `lane_13.b[0]`. At $\lambda=1/366$ all weights are equal. The average difference is −0.002225 fF. Neither number is a change in path delay. The overall direction count for 285 versus 210 is 155 lower, 142 equal and 69 higher.

| Set | Lower | Equal | Higher | Least gap in worst-case excess (fF) | Cap at least gap |
|---|---:|---:|---:|---:|---:|
| Target data | 26 | 16 | 9 | 0.003856 | 1/51 |
| Target clocks | 8 | 1 | 3 | 0.001087 | 1/12 |
| Common data | 145 | 140 | 59 | 0.002276 | 1/344 |
| Common clocks | 9 | 1 | 10 | 0.001290 | 1/18 |
| Union | 155 | 142 | 69 | 0.002225 | 1/366 |

The gap subtracts the worst-case cost of 285 from the worst-case cost of 210. Each row computes its own uncertainty set and denominator. For clocks on the original target, omitting `clknet_5_21__leaf_clk` reverses the unrestricted decision. For common data and the union the only such omission is `lane_13.b[1]`. The sensitivity test makes one omission at a time and uses $\lambda=1$ only.

## Why every real cap is covered

Move weight from a smaller coefficient to a larger one until the larger weight reaches the cap or the smaller becomes zero. Repeating gives a maximizing vector with the largest coefficients saturated in order, followed by at most one remainder. Reverse the order for the minimum. Thus at $\lambda=1/k$ the extrema $U,L$ are the means of the $k$ largest and $k$ smallest differences. Between adjacent reciprocal integers both extrema are affine functions of $\lambda$.

The worst-case costs are $[-L]_+$ and $[U]_+$. Strict preference for 285 holds precisely when $-L>0$ and $-L-U>0$. Each inequality is affine between consecutive knots and is tested exactly at both ends. When both hold, the gap is $\min(-L,-L-U)$. Its minimum on any such interval is attained at an endpoint. Checking only the two outermost caps would be insufficient. For the illustrative differences $(-10,-1,-1,-1,-1,6,7)$ the preference at both extremes reverses at $1/2$.

## Replay

Run at the project root with Python 3.12 or later. The first command uses the two exact tables. The second reconstructs the exact solution from projected networks and checks the CSVs, membership and independent numeric intervals. The final command reopens the raw archived SPICE outputs and searches the device correspondence. Use `--raw` instead of `--fetch` if the evidence objects are present locally.

```sh
python3 -B manufacturing/panels/perimeter/certificate.py
python3 -B -m manufacturing.panels.perimeter.choice
python3 -B -m unittest -v manufacturing.panels.perimeter.test_choice
python3 -B -m manufacturing.panels.perimeter.loads --fetch --search
```

The CSV of risks uses farads and rounds for display. The exact signal CSV and both JSON reports use units of $10^{-24}$ F. The selection and all signs use rational arithmetic. Rejection of either geometry under an integrated rule invalidates the two-option decision set. A new geometry, capacitance model or population requires a new comparison.
