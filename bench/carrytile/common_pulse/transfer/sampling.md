# When a faster sampler loses a comparison

[Try 84 rates](https://nazeeh111.github.io/Silicon-Verdict/rates/) · [Exact results](sampled.json) · [Plan before scoring](https://github.com/nazeeh111/Silicon-Verdict/commit/8a6d852b9ee393c6786f35c4dd0ef8772377cd07) · [Earlier study](../../../../paper/periods/)

**HOLD.** With six requested periods and two separating levels, the best possible minimum is **12.5% at 55 GSa/s, 3.125% at 56 and 12.5% at 57** in the idealized model below. Here GSa/s means billions of samples per second. The calculation covers every phase and uses two already routed adder designs. No hardware or test equipment was used.

## The lost picosecond

Select a common set of integer clock periods for both physical assignments and all three library corners. A setting counts for an input when the entire reconstructed clock interval falls between two predicted thresholds, allowing for their uncertainty. The floor is the smallest fraction of inputs covered in any of the six conditions. The target of one eighth was chosen [after seeing earlier data](coverage-plan.md).

Consider the fast corner, initial carry 0 and operands whose exclusive-or ends in zero. The selected bit is bit 0 on both paths. When exposed, this class accounts for one eighth of all inputs in each layout. The forecasts in the original order are 30,105.838 and 30,347.174 ps. In the exchanged order they are 30,154.141 and 30,440.035 ps. With zero delivery error, both assignments admit the following **common** windows.

| Rate (GSa/s) | First setting (ps) | Last possible (ps) | Earliest separated second setting (ps) | Slack (ps) | Optimum over all inputs |
|---:|---:|---:|---:|---:|---:|
| 55 | 30,201 | 30,290 | 30,273 | 17 | 1/8 |
| 56 | 30,215 | 30,285 | 30,286 | −1 | 1/32 |
| 57 | 30,211 | 30,298 | 30,281 | 17 | 1/8 |

The first request sits at the opening of the common window. A later first request cannot make its second request earlier. The one-picosecond shortfall is in the requested period. At 56 GSa/s, the reconstructed upper limit at 30,215 ps is 30,252 ps. The lower limit at 30,285 ps is 30,248 ps. The envelopes therefore overlap by four picoseconds. At 30,286 ps the lower limit jumps past 30,252 ps. At 56 GSa/s the best six-setting grid shifts to other inputs. Its two periods in the fast band are 30,768 and 30,840 ps. The global bound requires considering every other eligible class and every allocation of settings between bands. A lost interval alone would not prove the new optimum.

## All budgets

The [earlier experiment](README.md) kept the original routed E structures, both ending transitions, zero-mask arithmetic, visibility and a strict 50 ps ranking margin. We keep every input, including unobservable ones, in the denominator of $2^{65}$ inputs per configuration. We reoptimize at each rate. A single hit assumes an exact shared clock and no variable lane error. Two hits require disjoint reconstructed intervals on two distinct requests. The independent static allowance stays at 25 ps per threshold.

Each row below covers **84 rates**, the integers 16–96 plus 100, 160 and 320 GSa/s. Each rate is a separate mathematical choice. A first qualifying rate is the lowest tested value meeting one eighth. No assertion covers the intervening rates. The symmetric comparison encloses the clock measurement with the same safe integer radius for every request. The sampled comparison uses each request's actual possible interval under the ideal reader.

| Delivery error (ps) | Settings | Hits | Sampled passes | Symmetric passes | First sampled | First symmetric | Adjacent rate increases losing qualification |
|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 3 | 1 | 75 | 71 | 22 | 29 | 22→23, 27→28 |
| 0 | 4 | 1 | 80 | 78 | 20 | 22 | None |
| 0 | 6 | 2 | 45 | 39 | 54 | 61 | 55→56 |
| ±25 | 3 | 1 | 66 | 54 | 32 | 46 | 33→34, 39→40 |
| ±25 | 4 | 1 | 75 | 70 | 25 | 30 | None |
| ±25 | 6 | 2 | 1 | 1 | 320 | 320 | None |

Of 504 matched comparisons, 342 meet the target using the sampled bounds and 313 under the symmetric enclosure. The 29 extra qualifications come from using more of the same timing information. The remaining 162 fail under both models. No result here is a measured improvement in speed, yield or reader accuracy.

**Reusing the earlier grid** would meet the target in 93 of the 504 sampled cases. Reoptimizing recovers 249 cases, including 231 where the old schedule falls short and 18 where its measurement intervals conflict. These are paired model comparisons on the same timing data. They do not estimate how often an instrument would pass in use.

**At the listed 16 GSa/s ceiling**, the optimum with four settings and one hit is only 1/128 for both delivery models. With three settings and one hit or six settings and two hits, the best minimum is zero. An all-phase guarantee cannot be recovered by simply reusing the earlier schedule. For example, under exact delivery the earlier four settings at 16 GSa/s give 4.6876% mean coverage and a zero minimum. Under ±25 ps delivery, all 84 rates disqualify the earlier six-setting schedule because adjacent measurement envelopes can overlap. With exact delivery, 56 of 84 do so. Consider requests of 30,781 and 30,832 ps. Even with ±25 ps error, the first true period is at most 30,806 ps and the second at least 30,807 ps. The reconstructed intervals can still overlap. Invalid schedules have no mean or minimum reported. A valid zero minimum can coexist with a nonzero mean.

The [BRICCS listing](https://bricc.ece.vt.edu/equipment_facilities.html) is an instrument description. Lab access, actual channel rate, sampling phase, threshold stability, bandwidth, delivery error and the circuit's internal pulse train remain unverified. Specifications for a pad alone cannot validate an internal clock. A different clock reader, interpolation, repeated phase stitching or deliberate phase control would require independent calibration and a new analysis. The planned device test still needs the [original controls](../../measurement.md).

## Exact interval construction

Use ps throughout, and let $h=1000/R$ be the pitch at rate $R$ in GSa/s. Let the period between two rising edges be $y$ in $[t-b,t+b]$, where $t$ is an integer request and $b$ a delivery bound. Consider ideal crossing times and perfect plateaus. A sample exactly at a crossing supplies no certain state. The last certain lower sample and first certain higher sample therefore have indices $\lceil v/h\rceil-1$ and $\lfloor v/h\rfloor+1$ at crossing time $v$. Subtract opposite endpoints of the two brackets and extend by 2 ps on both sides. This is the zero-band limit of the [existing sampling rule](../../../../characterization/sampling/resolution.md).

For a fixed separation $y$, shifting the first edge to a sample gives the widest possible outer bounds. With the first edge at zero, its preceding and following indices are −1 and 1. More explicitly, for $0<z<h$ the indices giving the lower bound differ by $\lceil(z+y)/h\rceil-2$ and the upper by $\lfloor(z+y)/h\rfloor+1$. These stay inside the bounds attained at zero. The two endpoints increase monotonically with $y$. The all-phase envelope is therefore

$$
L(t)=(\lceil(t-b)/h\rceil-2)h-2,\qquad
U(t)=(\lfloor(t+b)/h\rfloor+2)h+2.
$$

The extreme delivery and sampling phases need not be the same for a lower and upper bound. With independent phases allowed at successive requests, disjointness requires $U(t_i)<L(t_{i+1})$. For forecasts $F<S$, a whole interval qualifies when $L(t)\ge F+25$ and $U(t)<S-25$. This sufficient rule asks what every valid reading guarantees. It does not model the shape of a real voltage ramp. The symmetric baseline uses $g=\lceil 2h+2+b\rceil$ and $[t-g,t+g]$. Both use every integer request from 1,000 through 100,000 ps.

## Two optimality checks

Within a band, moving the first request left to the last contributing start cannot lose any hit. A second request can move to a contributing start or the first period that clears the earlier envelope. Both envelope endpoints are nondecreasing. The [first solver](sample.py) inverts the staircases and sweeps the weighted intervals. For two hits on two points the earliest possible second point is sufficient at fixed first point. It counts a covered class once regardless of how many requests hit it.

The [second solver](sample_check.py) reads the two sums and timing slots, reconstructs the exposure weights, and binary searches over the integer period domain. It partitions each corner into cells where the identities of all hit classes are constant. A pair of cells can supply two separated requests precisely when the first cell's earliest upper bound lies below the second cell's latest lower bound. For one hit count the union of their memberships. For two hits count their intersection. Both calculations check that the three bands stay sufficiently far apart. Every positive solution needs at least one or two settings per band. The budgets leave at most one spare. For each allocation take the minimum of the three local optima, then the maximum over allocations. Any strictly positive result comes with a replayable witness. There is no secondary objective on the mean.

Each numerical count in [sampled.json](sampled.json) is an integer in decimal text. Divide a minimum or individual count by $2^{65}$, and the six-configuration mass by $6\cdot2^{65}$. A missing witness denotes an optimum floor of zero. A missing transfer denotes a conflict between requests. All 1,008 decisions include the recheck of the corresponding earlier grid. The [tests](test_sample.py) cover exact sample ties, monotone inversions, finite phase cells and tiny exhaustively enumerated instances.

~~~sh
python3 -B -m bench.carrytile.common_pulse.transfer.sample
python3 -B -m bench.carrytile.common_pulse.transfer.sample_check
python3 -B -m unittest -v bench.carrytile.common_pulse.transfer.test_sample
python3 -B -m bench.carrytile.common_pulse.transfer.viewer
node test/rates.cjs
~~~
