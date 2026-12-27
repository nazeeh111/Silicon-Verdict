# What a matching result can establish

**Every simulated output byte agreed. Only 9 of 24 bypass pairs passed
the timing and logic test for both requested arithmetic transitions.**
That count assumes coherent register sampling. Requiring an additional
conservative same-edge check leaves six pairs. These are modeled
comparisons on four test designs. No physical board or chip was used.

[FPGA archive](https://github.com/nazeeh111/Silicon-Verdict/tree/51f8a830db599ddb686039383e23c9f23466573c/audit/offset-reports) · [Repeat and cell captures](https://github.com/nazeeh111/Silicon-Verdict/tree/54f97e0848dd7f93dd6a831485b2c3d6eb75c1de/audit/offset-reports) · [Timing bounds](edges/order.csv) · [Per-lane comparisons](edges/summary.json)

## Follow a launch

The controller loads a shared input A, two initial words Q and a carry
bit. It can add A and the carry to each word or use a shorter reference
path to write a repeated bit. The two lanes can hold different adder
implementations. The word *matched* describes a programmable inversion
in each reference path. It does not guarantee identical timing.

1. The host sends a request for one of the four [E-series images](README.md).
   The first C1 pulse launches the carry. It also changes the register
   that allows capture on the next pulse.
2. The test reads internal cell pins immediately before the first rising
   edge and at the next falling edge. A pin may be shared between paths.
   The two logical samples have no delay annotation.
3. A second request holds the carry fixed. Comparing its final pins
   with those from the first request isolates a difference between trials.
   It does not directly measure the changes during either edge.
4. A separate model uses the delays printed in the routed design's
   Standard Delay Format (SDF) file to ask whether competing changes
   settle before a carry can reach either isolation gate. A late control
   change could otherwise mimic data or mask a transition.

The [first protocol](internal.md) used known endpoints. Its
[Git timestamp](https://github.com/nazeeh111/Silicon-Verdict/commit/f6e5d5abb2009da4d580a04ca1f2e7b22d1ce850)
precedes these captures. The [timing protocol](ordering.md) followed the
captures and [preceded](https://github.com/nazeeh111/Silicon-Verdict/commit/c54223321dd7779b317322b0a5e78948dd8885a5)
the new bounds. An independent review raised a same-edge sampling question
that motivated the [additional check](sampling.md)
[before its computation](https://github.com/nazeeh111/Silicon-Verdict/commit/42d4535f1f51c5e9754f3d2094cebc47aa12dda9).
These are follow-up tests on known designs.

## Endpoints and internal paths

Each row below uses four layouts, three library corners and two launch
directions. A corner is one set of transistor and operating assumptions.
Each of the 24 cases has two lanes. The same layouts and many of the
same inputs recur across corners. Counts are descriptive and cannot
estimate a failure rate across manufactured parts.

| Operation | Correct arithmetic directions | All reported pins changed across one edge | All pins changed and other gate inputs stayed fixed across one edge | Strict two-trial comparison | Time-ordered, own signs | Time-ordered, desired signs |
|---|---:|---:|---:|---:|---:|---:|
| Add, inversion bits clear | 24 | 18 | 0 | 24 | 24 | 24 |
| Add, requested bits | 24 | 18 | 0 | 24 | 24 | 24 |
| Bypass, requested bits | 18 | 15 | 0 | 15 | 15 | 9 |

All 21 common-word arithmetic cases and all three split cases passed
the conditional time-order test. The split cases occur on falling launches
in the exchanged tagged layout. Bit 31 would have to start at both zero
and one. A single differing preload bit resolves this. Forcing a common
word lowers at least one of the two eligible endpoint scores by at least
78.224, 458.101 and 721.187 ps at fast, typical and slow respectively.
These are exact deficits over possible sum directions, before testing
internal gates. Arithmetic timing was reported with both selector bits
clear. The other setting is a logical replay on those paths.

In the two tagged layouts all 12 bypass pairs passed for their own
directions and six matched both desired directions. In the two matched
layouts, all 12 pairs had the correct endpoint directions. Only three
passed the stronger internal check. For example, in the original matched
layout the additional input `_1579_/A1` can move on the bypass. Its
neighboring gates also see the carry. Correct endpoint polarity cannot
certify a fixed value there. A failed sufficient test leaves the path
unresolved.

## A time gap is different from hold margin

We used the min-to-max envelope across polarities and all printed
conditions, expanded every end by 0.5 ps for rounding, and retained
clock insertion and propagation delays. The first test bounds when
the slower control paths settle, assuming an already settled reload,
correct sampling of the old state and a single isolated step on each
changing register. The time-order calculation also requires the reported
pin transitions and a constant value at every side input under the
possible carry values. It assumes an ideal Boolean cell does not pulse
when all permitted input combinations force the same output.

The smallest separation occurs in the original tagged layout at the fast
corner. The first possible carry arrival at the isolation gates is
28.044 ns. The latest other effect in the 64 data cones is bounded by
6.0175 ns. Subtracting 0.250 ns for relative uncertainty leaves
**21.7765 ns**. A forward propagation on the SDF text and a backward
trace from the routed netlist agree for all 768 data endpoints. These
numbers do not give a safe clock period.

Could the data change before a register has finished sampling? For each
register we compared the first possible data change with the latest
clock arrival plus hold time. All 1,704 checks across 12 layout/corner
combinations passed with the usual minimum clock-to-output delays and
a 250 ps reserve. The smallest remaining margin was **64.5 ps**.
The second test lets every unproved output change immediately at its
clock. It removes a static source only after proving correct sampling.
This stricter rule with 250 ps leaves the following results.

| Layout | Fast registers proved out of 142 | Typical | Slow | Strict reserve limit at fast |
|---|---:|---:|---:|---:|
| Direct first, tagged | 95 | 142 | 142 | 178 ps |
| Direct first, matched | 95 | 142 | 142 | 194.5 ps |
| Neural first, tagged | 106 | 142 | 142 | 191 ps |
| Neural first, matched | 102 | 142 | 142 | 195.5 ps |

With no extra reserve every register passes both screens. The four fast
cases at 250 ps leave 170 register checks unproved. This does not
demonstrate a race. Holding out those corners leaves 16 arithmetic pairs
and six correctly directed bypass pairs that pass both the ordering and
the stricter sampling screen. Setup, valid pulse width, inactive reset,
quiet external inputs and no intervening clock remain assumptions.

The reserve limits are exploratory. A second implementation formed the
31,800 reachable register pairs in the 12 timing graphs. Certifying a
source can only increase the lower bounds on arrival. We therefore
take the best currently available margin and add all registers tied there.
The smallest margin on this sequence is a strict threshold. Below it,
the sequence certifies every register. At equality, repeatedly accepting
every eligible register leaves a nonempty set. No order can certify the
first member of that set, even if all registers outside it are already
certified. The threshold applies to this specific rule. It is not a
measured uncertainty or a recommendation to relax constraints.

## Recheck

~~~sh
python3 -Bu -m fpga.dualpol.report --details
python3 -Bu -m unittest -v fpga.dualpol.test_order
~~~

In a full checkout with the pinned tools, retrieve only the public
source data by digest and repeat the simulations and delay calculations.

~~~sh
python3 -Bu -m fpga.dualpol.probes all --fetch
python3 -Bu -m fpga.dualpol.edges --full --local build/dualpol-gates
python3 -Bu -m fpga.dualpol.ordering
python3 -Bu -m fpga.dualpol.forward
python3 -Bu -m fpga.dualpol.hold
python3 -Bu -m fpga.dualpol.aperture
~~~

Each of the 9,636 session commands has a four-launch gate counterpart.
The 24 additional controls bring the total to 9,660 gate responses.
The sampling check reconstructs all 142 state bits from unknown contents,
three resets and the actual writes in each of 144 endpoint and control
shots. It verifies the launch payload and the other inputs to every
selected gate. All register responses and saved pin samples agree between
Linux x86-64 and macOS arm64. The Linux rebuild reproduces all 16 FPGA
files. The Mac build of E9 has the same 1,171 logic cells and returned
bytes with 12,907 differing bytes out of 104,090 in the bitstream.
The local route record replaces 26 tool path prefixes with
`OSS_CAD_SUITE`. Preserve the exact selected image hash in any bench log.
