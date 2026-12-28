# Does a matching output transition survive the gate trace?

[Registration](https://github.com/nazeeh111/Silicon-Verdict/blob/d29bca193a086432cfb59ff7be8281481db4e5c8/asic/carrytile/bypass/pin-support.md) · [Original endpoint analysis](direction-results.md) · [Exact counts](records/directions/logic/support.json) · [Path rows](records/directions/logic/paths.csv.z) · [Class rows](records/directions/logic/classes.csv.z)

**Both changes of winner on the original matched layout survive the internal
logic check.** At typical the earlier report gave −73.464 ps on its
eligible inputs. Asking for both ending directions on those same inputs
gave +69.096 ps. Including all inputs gave −166.738 ps. The signed gap is
Direct minus Neural. These numbers concern modeled setup paths.

## What the recorded paths establish

Every one of 3,072 reports with the selectors at zero passed the pin
direction and Boolean cofactor tests over its entire eligible input
set. The strictest screen additionally requires every side input to be
certified constant. It excluded 36 reports outright. The other 3,036
retained their complete eligible sets. There were no partial cases.

| Layout | Strictly excluded paths per corner out of 256 | Fraction of uniform triples losing the selected pair at typical |
|---|---:|---:|
| Original tagged | 4 | 1 / 8,388,608 |
| Original matched | 0 | 0 |
| Exchanged tagged | 8 | 8,195 / 134,217,728 |
| Exchanged matched | 0 | 0 |

The third column intersects two sets of valid inputs. Multiplying the
two lane fractions would assume independence. Choosing the largest
remaining eligible period in each lane restored a comparison on **every
input** and reversed no per-input winners relative to the two-direction
endpoint model. A change in target can still change the modeled gap.
An excluded path in a timing report need not be selected on a given
input.

## An example anyone can check

In the exchanged tagged layout at typical, launch a rising carry with
A = 0 and Q = 8191. The selected path to bit 12 of lane zero crosses
the B1 input of cell `_1609_`. The gate computes the inverse of
`(A1 AND A2) OR B1`. A2 is fixed at zero. An uncertified A1 therefore
cannot block B1 in the Boolean model. The stable-side screen rejects
this path while the cofactor screen accepts it. The
[exclusion records](records/directions/logic/support.json) include
operand witnesses, path positions, gate pins and compatible rejected
assignments for the first selected failure per screen and direction.

## How to verify the counts

For each launch, a binary decision diagram uses 64 independent input
bits. The signed transition to bit j fixes the low j exclusive ORs at
one and the next one at a specified value. This leaves exactly
2 to the power (63 minus j) assignments. The reader verifies the
ordered gate pins, transition signs and the binding to the unsplit
control. It propagates both settled values and a sufficient guarantee
of stability. At each gate the cofactor check tries all consistent
simultaneous values of uncertified side pins.

For each of the 66 carry classes the verifier partitions the input
set in descending eligible period order, breaking ties by larger bit
index. It intersects partitions across lanes and accounts for any
unscored remainder. The zlib-compressed CSVs store integer counts and
periods in femtoseconds. The report stores fractions as strings. In the
class rows `old_sum` accumulates the two-direction endpoint gap on the
newly ranked support. `original_sum` and `expanded_sum` concern the
earlier one-direction choice and the expanded choice on their joint
support.

The independent interval simulation evaluates the 4,096 original inputs
and 99 added probes per launch, including every propagate length.
The unfiltered stream alone missed every selected-pair exclusion.
The extra probes test coverage and never enter a population estimate.

Run from the repository root with Python 3.12 or later. Use a verified
local SG13CMOS5L library tree. The three public library digests are
[pinned](../../../characterization/cmos5l.json). Omit the libraries
argument if the project cache is already populated.

~~~sh
python3 -Bu -m asic.carrytile.bypass.pin_support --libraries "$PDK"
python3 -B -m unittest -v asic.carrytile.bypass.test_pin_support
~~~

These tests check settled Boolean conditions under the held commands.
They cannot establish actual arrival order, pulse shape, analog hazards
or correct sampling on a device. The three library corners reuse the
same placements. No hardware has been operated. **HOLD.**
