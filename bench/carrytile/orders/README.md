# A clock test that never exercises a carry chain

At the typical corner, the two eight-bit protection layouts have opposite modeled mean winners. One nominal clock setting can distinguish their opposite rankings on **one quarter** of uniform logical inputs under the specified error model. Every one of those inputs changes **only bit 0**. Require a target above bit 0 in every lane and choose a new best common setting. The answer falls to **1 in 512**. Protecting all 32 positions raises the single-fault visibility guarantee, yet the same restricted timing objective covers just **1 in 4,294,967,296**.

[Download the independent demo (104.4 KiB)](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-orders.zip) · [Run it offline](kit.md) · [Original schedule plan](https://github.com/nazeeh111/Silicon-Verdict/commit/83c4c760bdbeb5b449e6f8090731872e48a6df52) · [All outcomes](results.json) · [Bit restrictions](positions.json) · [Explore the two orders](https://nazeeh111.github.io/Silicon-Verdict/orders/)

This is a retrospective test-design exercise on the [six unfilled layouts](../../../asic/carrytile/encoded/layout/). All scheduling evidence comes from extracted static timing. All command and register faults below are digital simulations. **HOLD for physical use.** A numerical request in this study is never a recommendation for a device.

**[Does the bypass pass at the same clock?](controls.md)** For eight protected bits at typical, requiring a clean bypass at the nominated bits reduces the optimal shared result from 1 in 4 to 1 in 512. The new transaction and 117,936 digital simulation bytes are separate from the smaller offline kit.

**[Every tied setting](ties.md).** The selected first period is only one of 489 optimal shared requests for the eight-bit pair at typical. Every one covers carry length zero only. An equal-weight comparison across input classes makes a higher-bit alternative optimal too.

[Read the paired-adder paper](../../../output/pdf/paired-adders.pdf) · [Reproduce all 75 rows](../../../paper/orders/) · [Get the arXiv LaTeX files](../../../paper/orders/paired-adders-source.tar.gz)

## One example

Take A = Q = 0 with starting carry 0. The expected result goes from zero to one. Direct and Neural compute the same value on bit 0. The distinction is which destination is slower in each separately routed layout.

| First adder | Direct (ps) | Neural (ps) | Faster by (ps) |
| --- | ---: | ---: | --- |
| Direct | 44242.725 | 43844.210 | Neural by 398.515 |
| Neural | 43881.628 | 44249.476 | Direct by 367.848 |

Give each predicted requirement 25 ps of independent static uncertainty and each delivered period 25 ps of tolerance around its request. Both lanes within a test share the pulse. At 43,932 ps the shortest possible pulse is 43,907 ps. It still meets the larger of the two upper estimates for the fast method, 43,906.628 ps. A request 1 ps shorter loses the guarantee. The longest possible pulse is 43,957 ps, below both lower estimates for the slow method. This 0.372 ps clearance over the modeled lower boundary is arithmetic precision. It is not a calibrated instrument margin.

## Optimize over every logical request

Each row below uses exactly 2⁶⁵ possible triples of 32-bit A, 32-bit Q and one starting carry. The two layout orders receive the same logical request. A lane's stored word may differ from Q in protected positions. Use its actual complement choice when reading the endpoint estimate. Bypass polarity and the other lane's complement do not affect that report on this fixed panel, as checked [byte for byte](../../../asic/carrytile/encoded/layout/analysis/controls.json).

**Visible** means all four individually nominated missed writes would be distinguishable on one input. **Opposite** refers to a strict reversal across lane orders. **Clear** restricts that to both absolute gaps above 50 ps. **Both** intersects clear and visible. **Eligible** adds a nonempty robust window in each order. **Shared** is the best coverage using the same integer request on both layouts. **Separate** permits one request per layout. Neither choice adapts to an individual input. Each column uses the original whole population as its denominator. Fast, typical and slow are abbreviated ff, tt and ss.

| Bits per lane | Corner | Visible | Opposite | Clear | Both | Eligible | Shared | Separate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ff | 43.96829% | 51.49305% | 0.68425% | 0.19554% | 0.08566% | 0.04883% | 0.04883% |
| 0 | tt | 43.96829% | 63.99343% | 13.37965% | 6.49441% | 0.09786% | 0.04883% | 0.04883% |
| 0 | ss | 43.96829% | 63.99343% | 20.42616% | 8.44944% | 6.34789% | 6.25000% | 6.25000% |
| 8 | ff | 99.78155% | 90.60296% | 65.30989% | 65.26544% | 50.02483% | 25.00000% | 25.00000% |
| 8 | tt | 99.78156% | 90.60296% | 56.11809% | 55.96828% | 51.59347% | 25.00000% | 25.00000% |
| 8 | ss | 99.78155% | 90.59075% | 68.61809% | 68.46828% | 52.82802% | 25.00000% | 25.00000% |
| 32 | ff | 100.00000% | 81.28891% | 62.50000% | 62.50000% | 25.00000% | 25.00000% | 25.00000% |
| 32 | tt | 100.00000% | 84.38644% | 62.50076% | 62.50076% | 37.50000% | 25.00000% | 25.00000% |
| 32 | ss | 100.00000% | 81.25839% | 75.00076% | 75.00076% | 62.50076% | 25.00000% | 37.50000% |

At a tolerance of 95.75 ps in the eight-bit fast case, the best shared request falls to zero. Two distinct requests still cover 25%. That allowance is a sensitivity case motivated by an [earlier sampling analysis](../../../docs/fabrication-window.md). It does not establish usable bandwidth, clock quality, pulse widths or instrument access.

### Exact counting and search

For carry length k and starting carry c, the class has 2 raised to the power 64 − min(k + 1, 32) members. Conditional on the class, Q is uniform. Enumerate only the distinct positions nominated by the four lanes. For each assignment of these bits, form a representative by setting the other Q bits to zero and A to Q XOR (2ᵏ − 1). Count every represented input with its full multiplicity. Verify the actual decoded sum and the active targets again after selecting the setting. The timing model depends on these bits, k and c, with no model for analog side-input dependence.

For each visible reversal with both gaps above 50 ps, the robust request windows form a rectangle on two integer axes. Restricting the axes to be equal takes the diagonal. The [solver](solver.py) sweeps weighted range additions and removals. A separate check intersects bitsets of successful cases at lower endpoints. If a point covers some rectangles, it can be shifted in each coordinate to the largest lower endpoint among those rectangles without losing any of them. For the diagonal take the largest lower endpoint from either order. This proves sufficiency of the finite candidate sets. Lexicographic tie-breaking fixes the answer. A third [standalone reader](replay.py) reconstructs the classes and independently enumerates the optima.

## A follow-up prompted by the low bit

All six winning shared settings at widths eight and 32 cover a single class with carry length zero. Its only changing sum bit is bit 0. A and Q agree in their low bit. Their sum either starts or ends with the carry toggled into bit 0, and no higher sum bit changes. It is possible to learn about routing and capture logic on those paths. They cannot distinguish long carry propagation. The first grouped carry in the emitted Neural program feeds position 4. Synthesis can rewrite the group, so requiring a high destination does not certify a particular internal path either.

The first two numeric columns compare the original objective with encoding turned off and on. The listed request is the first optimum with encoding. The last three columns **reoptimize** after requiring every selected index to reach the specified minimum. All use one shared request per pair and the same 25 ps assumptions. The restrictions were introduced after seeing the outcomes.

| Width | Corner | Request (ps) | Plain | Encoded | Minimum 1 | Minimum 4 | Minimum 8 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ff | 31046 | 0.04883% | 0.04883% | 0.04883% | 0.04883% | 0.04883% |
| 0 | tt | 45180 | 0.04883% | 0.04883% | 0.04883% | 0.04883% | 0.04883% |
| 0 | ss | 73157 | 6.25000% | 6.25000% | 6.25000% | 0.06104% | 0.06104% |
| 8 | ff | 30215 | 12.50000% | 25.00000% | 0 | 0 | 0 |
| 8 | tt | 43932 | 12.50000% | 25.00000% | 0.19531% | 0.19531% | 0.02441% |
| 8 | ss | 69415 | 12.50000% | 25.00000% | 0.390625% | 0.390625% | 0.02441% |
| 32 | ff | 30987 | 12.50000% | 25.00000% | 1/2³² | 1/2³² | 1/2³² |
| 32 | tt | 45995 | 12.50000% | 25.00000% | 1/2³² | 1/2³² | 1/2³² |
| 32 | ss | 70026 | 12.50000% | 25.00000% | 1/2³² | 1/2³² | 1/2³² |

A score of 1/2³² is a probability, independent of the rounded percentage entries. At typical, the eight-bit pair instead covers 1/128 plus 1/262,144 under the minimum-4 rule with separate requests. The common request covers 1/512. A sample chosen by first maximizing coverage can badly misrepresent which bits a lab actually tests.

## Rehearse the logic

The [pin runner](rehearse.py) takes every supported representative of each positive primary and restricted solution at 25 ps. It tests arithmetic, bypass, held arithmetic and held bypass commands. Each unique 128-command sequence has 20 rising edges, with no clock during either direction of the scans. Each gate-level run forces one register Q back to the pre-capture value, reads the entire bank forward and backward, releases it and reads again. It repeats this independently in the other lane. No expected reply enters the DUT.

The resulting [raw records](demo/) contain 312 unique transactions per tier and 235,872 bytes. Across mapped and routed tiers the 624 intended transitions were visible after the fault, and all 624 held controls remained unchanged. These tests verify the readout logic. They cannot establish that any real bit misses a write at a modeled period. The [separate process checks](../../../asic/carrytile/encoded/layout/boundary.md) also do not transfer these times to an assembled chip.

From the full checkout with Python 3.12 or later, run the following. The final command requires the [pinned IHP cell models and Icarus toolchain](../../../asic/carrytile/encoded/README.md#reproduce).

```sh
python3 -B -m bench.carrytile.orders.schedule
python3 -B -m bench.carrytile.orders.positions
python3 -B -m bench.carrytile.orders.rehearse
python3 -B -m bench.carrytile.orders.pack
python3 -B -m unittest bench.carrytile.orders.test_orders bench.carrytile.orders.test_pack
python3 -B -m bench.carrytile.orders.rehearse --simulate
```
