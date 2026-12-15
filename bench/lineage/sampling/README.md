# Can the threshold reader verify the clock?

**The original six periods cannot all pass both timing builds at a 25 ps clock radius.** No digitizer can change that result. The [two-build check](../outline/response/history/builds.md) rejects two fixed settings and closes the Stored FF interval. The separate calculation below asks what a *new* simulated timing budget would permit, and whether the existing [non-interpolating pulse reader](../../trace.py) could verify it. All examples are conditional. There is no instrument qualification, board acquisition or fabrication authorization.

[Explore the six cases](https://nazeeh111.github.io/Silicon-Verdict/sampling/) · [Download 9,624 comparisons](../../../docs/sampling/rates.csv) · [Exact targets and rates](result.json) · [Continuous sample-rate bands](band.json) · [Synthetic pulse receipts](reader.json) · [Digital limits and controls](../outline/response/history/paired-records/summary.json)

## Use the calculator

~~~sh
python3 -m bench.lineage.sampling --rate-gsa 125 --spans 11 --jitter-ps 2 --u-ps 3 --tolerance-ps 17 --integer-grid --rate-ppm 50
~~~

This example returns exit 2. Only five cases fit. Exit 0 means the six *mathematical* comparisons have candidate settings. Every output is marked HOLD. With `--integer-grid` each case can use a separate whole-ps setpoint. Omit it for the six original digital targets, some fractional. The existing [campaign reader](../reader.py) takes whole-ps commands. Fractional setpoints are analytical comparisons only. A candidate requires a separate preregistration before testing.

Enter a uniform sample rate in GSa/s, a maximum separation error J on the timestamp grid before expansion, a period uncertainty u applied once by the reader and the total budget r. The default `--spans 22` allows one ambiguous sample at each rising edge. Use 11 only with evidence that both crossings have adjacent definite samples. 12 and 21 allow one uncertain sample on the second or first edge. Two consecutive ambiguous samples or an ambiguous excursion without a crossing invalidate a trace. Specify a nonzero rate band when the actual uniform sample grid might vary. The code checks every rate within it. The uncertainty of the recorded time base relative to the physical point of interest must also be covered by the calibration.

For the example, **2 ps jitter, 3 ps expansion and 50 ppm are assumptions**. The [Virginia Tech BRICCS facilities page](https://bricc.ece.vt.edu/equipment_facilities.html) reviewed on 15 December 2026 lists a 6 GHz, eight-channel scope at up to 16 GSa/s. Even at the maximum rate, adjacent samples are 62.5 ps apart. With two clear edges the smallest possible half-width is at least 62.5 ps before adding u. This rules out verifying a ±25 ps request by this reader from those uniformly spaced single-shot samples. A different calibrated method needs its own validation. Neither an equipment listing nor a nominal sampling rate grants access or certifies a measurement.

## Which rates work?

Each cell is the first passing integer GSa/s, followed by the first integer from which *all higher integers* pass. A new period may be selected for each case and nominal rate in the whole-ps analysis. Within the specified rate band a single such choice must work throughout. A corner is a library model, without an assumption that a real chip exactly matches it.

| Six targets | Rate range | Both clear | One ambiguous | Both may be ambiguous |
|---|---|---:|---:|---:|
| Earlier build only, fixed, r = 25 ps | Exact | 98 / 98 | 149 / 149 | 193 / 199 |
| Both builds, fixed, r = 15 ps | Exact | 179 / 196 | 282 / 296 | 358 / 400 |
| Both builds, fixed, r = 15 ps | ±50 ppm | 196 / 199 | 282 / 300 | 392 / 401 |
| Both builds, whole ps, r = 17 ps | Exact | 109 / 149 | 180 / 238 | 250 / 307 |
| Both builds, whole ps, r = 17 ps | ±50 ppm | 109 / 154 | 189 / 238 | 291 / 308 |

The clock choices require separate commands for the two input transitions in each of three corners. At both-build radius 25 ps, four fixed cases have nonempty intervals containing their original period. Allowing new integer periods raises that to five. At fixed period, all six require r strictly below 15.469 ps. Whole-ps adjustment raises the strict threshold to 17.469 ps. Free continuous adjustment raises it to 17.8865 ps. These are geometric limits, excluding any additional physical uncertainty.

The fastest setting on a single trial is a poor guide to the whole case set. In the whole-ps screen with clear crossings and r = 17 ps, 109 GSa/s works and 112 fails. At exactly 125 GSa/s the 1086 ps fast Stored request has a worst inferred radius of 17 ps. A slightly higher rate permits the next upper sample bracket, increasing the supremum to 21 ps. Even ±1 ppm loses that choice. The only other eligible integer, 1087 ps, already fails at the central rate. The uncertainty of the rate changes a decision despite the smaller sample interval.

## Exact derivation

Let h be the uniform sampling interval, P the requested separation and m, n the maximum interval counts in the two crossing brackets. Translate the first definite low time to zero. The latent crossings lie strictly inside (0, mh) and (kh, (k+n)h). The separation must also be in [P−J, P+J]. Feasibility therefore requires

~~~text
(k−m)h < P+J   and   (k+n)h > P−J
k_min = floor((P−J)/h) − n + 1
k_max = ceil((P+J)/h) + m − 1.
~~~

For every such integer, take a separation inside the intersection and choose a first crossing in the overlap of the two translated brackets. This constructs a witness. Smaller spans cannot enlarge the possible interval. The reader returns [(k−m)h−u, (k+n)h+u]. The tight radius enclosing every reader interval is

~~~text
R = (m+n−1)h + u + max(P − h floor((P−J)/h), h ceil((P+J)/h) − P).
~~~

This model permits arbitrary common sampling phase and every latent crossing inside its brackets. It has no probabilities. It assumes two monotone crossings and that the rest of the pulse and record checks succeed. It covers the separation check only. With zero-radius lower and upper bounds A, B and hold margin H, require

~~~text
R ≤ r < min(P−A, B−P, H).
~~~

The first inequality is closed because the reader accepts equality. Digital margins remain strict. Remove the original 25 ps from the printed bounds before applying r. Do not add J or u again. R is at most (m+n)h + J + u, giving a finite search limit and a sufficient bound for every higher rate when digital targets are available.

A second calculation works in the opposite direction. Put s = r−u−(m+n−1)h. Integers i and j must exist with P in both [ih+J, ih+s] and [jh−s, jh−J]. Intersect these bands with each strict digital interval and the command grid, choosing the nearest allowed target to the historical period, earlier on ties. This reproduced 19,086 case and rate comparisons, including illustrative rates outside the integer search.

For a variable uniform frequency f = 1/h, the lower extreme is (floor((P−J)f)−c)/f−u with c = m+n−1. Between floor changes the positive fraction falls and jumps upward at the next change. Successive left limits increase. If its numerator is negative, the minimum occurs at the initial rate. The upper extreme is (ceil((P+J)f)+c)/f+u. Its largest value is at the initial rate or in the right limit at the first ceil change with room on its right. Subsequent peak heights decrease. The checker also evaluated 8,062 individual sweeps by splitting at every index change and checking the endpoints and both one-sided limits. This accounts for the continuous rate band without a rate grid approximation.

## Verification and abstention

[The timestamp audit](clock.md) found opposite errors when a sampling grid was translated by a constant. The revised reader verifies decimal time limits and preserves all original fixture decisions under four new time origins.

~~~sh
python3 -m unittest discover -s bench/lineage/sampling -t . -v
python3 -m bench.lineage.sampling.screen
python3 -m bench.lineage.sampling.check
python3 -m bench.lineage.sampling.band
python3 -m bench.lineage.sampling.traces
python3 -m bench.lineage.sampling.translation
~~~

The two trace commands write temporary CSVs and call the [current trace reader](clock.md). The 144 combinations use 288 extremal traces and 192 distinct files. The reader accepted 120 interior examples and 24 on the boundary and rejected 144 outside the envelope. These square-wave fixtures use artificial logic levels for software verification. They do not test a full campaign or establish jitter, slew, bandwidth or physical throughput.

The [interactive table](../../../docs/sampling/) displays the four joint scenarios for every integer rate from 1 to 401 GSa/s, three levels of edge uncertainty and both frequency bands. Rebuild with `python3 -m bench.lineage.sampling.export`. Run `node test/sampling.cjs` to recompute every row independently in the browser arithmetic.

Abstain if a critical input is unmeasured, a separation exceeds the certified range, timestamps are irregular beyond the assumed model, actual crossings exceed the declared spans, traces have missing samples, power or temperature limits are not established, the transfer through the fixture is unknown, controls fail or shots cannot be assigned to the intended chip. Recheck every recorded pulse with its real calibration. A post hoc timing budget cannot change a historical score.
