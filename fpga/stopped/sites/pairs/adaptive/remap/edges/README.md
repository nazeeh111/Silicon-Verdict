# A rejected slow arithmetic trial must end the test

A controller needs to know when to stop *before* using a circuit to compare clock periods. A successful one-edge check cannot certify the actual slow sequence. The [first study](../README.md) used one arithmetic edge for each address. The stopped [board driver](../../../../../driver.py) runs three independent reset, preload, arm and capture packets at the same address with one, two and three arithmetic edges. It ordinarily follows with a separate measured pair. No clock source or device is used here.

[Question and scope](plan.md) · [Costs](costs.json) · [Serial validation protocol](trial-plan.md) · [All 3,170 first-stop records](precheck/)

**First-stop result.** On [the four images](precheck/), the driver used 3,782 transactions. It caught all 3,112 labels outside their healthy arithmetic class. Five control-only failures saved 40 trials relative to the arithmetic-only calculation. Four healthy controls and 49 other labels passed. A [subsequent control-state proof](boundary/) shows that three addresses and 3,782 comparisons are both necessary on the initialized digital images under the stated test contract.

## Did the full slow comparison change the result?

**Yes, for the single inversion.** Address 79 sets A = 79 and Q = 0. The first edge returns 123. Its bits 0, 1 and 4 have odd parity, activating the exchange single on the next arithmetic edge. Unlike that site, the two pairs respond to A alone in the [one-step table](../parity.py).

Each column below is a fresh address. The entry is the **first failing slow edge count** among 1, 2 and 3, with a reset and reload for each count. A dash means all three passed. The last column counts transactions from the start of the digital stream, including the fourth packet at each earlier address. Both healthy controls passed all 20 transactions. No control field changed on any of these paths.

| Layout and macOS sites | Linux sites | 79 | 57 | 107 | 28 | 266 | First rejected transaction |
|---|---|---:|---:|---:|---:|---:|---:|
| First 9 + 11 | 17 + 28 | — | — | — | — | 1 | 17 |
| Exchange 22 | 30 | 2 | 2 | — | 3 | 1 | 2 |
| Exchange 26 + 30 | 22 + 27 | — | — | — | — | 1 | 17 |

Each fourth packet repeated the two-edge arithmetic digitally. All 25 repeats matched their corresponding second payloads. No period was measured. The simulation continued past rejection to test every [prediction](plan.md). On hardware the first failure ends testing. The [first build](returns/macos/) and [translated build](returns/linux/) each have five process records per simulator. Icarus and Verilator agreed byte for byte on 29,600 bytes per build origin.

### First run and repetition

The [first workflow](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51636407803) **failed** after simulation. A printer requested `trials` on a record with `cases`. Both engines had already saved their outputs. The [repair](https://github.com/nazeeh111/Silicon-Verdict/commit/58173a7652a0e61fd1df59318ec9c5de0dd9ecc4) moved this study-specific display out of the shared reader. A [separate read](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51903128279) matched all four original archive digests and sizes, compiler logs, run logs, wire digests and recomputed scores before exporting the records. [Original ZIP identities](first-run.json) and [recovery code](recover.py) document that step.

The [successful repeat](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51638476519) is retained independently in its [original transport format](repeat/). The Icarus program digests differed. The Verilator compiler logs and final two resource lines differed. All 118,400 simulated wire bytes and all decisions matched across runs, counting two build origins and two engines. This is a repeat on the same examples. Archive identity is a provenance check, not independent hardware validation.

From the root run `python3 -Bu -m fpga.stopped.sites.pairs.adaptive.remap.edges.repeat`. No hosted ZIP or board is required. To regenerate a single simulation on a fresh machine with the pinned toolchain, replace `repeat` with `panel --mode exchange4 --origin linux --run build/edge-exchange` and choose an unused directory.

## Three operand pairs, up to nine reset-and-capture trials

The same order minimizes both sums for this finite arithmetic model among the shortest complete screens. The example assumes an unchanged selector through the entire run and a uniform preload before **each** slow trial. Each address is A + 256 Q. Addresses, A and Q are decimal. Healthy bytes are hexadecimal.

| Address | A | Q | Healthy byte after one edge | After two | After three |
|---:|---:|---:|---:|---:|---:|
| 13580 | 12 | 53 | 29 | FD | B1 |
| 351 | 95 | 1 | E4 | 0F | 42 |
| 8251 | 59 | 32 | F7 | F6 | DD |

**Stop at the first deviation.** A malformed response or control failure is also an immediate stop in actual use. This arithmetic calculation deliberately prices only changes in the eight designated result bytes. It places no value on later diagnostic questions once the arithmetic check has failed. It is an additional simulation study, with no recommendation to skip the per-trial preflight or safety interlocks.

| Probe where arithmetic first differed | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | Never | Sum of trials |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Classes | 1,715 | 2 | 0 | 30 | 0 | 0 | 11 | 0 | 0 | 4 | 1,952 |
| Labels | 3,059 | 2 | 0 | 40 | 0 | 0 | 11 | 0 | 0 | 58 | 3,822 |

The populations are four calibrated images with 1,762 distinct within-image functions and 3,170 labels. The 58 never-detected labels include four untouched circuits. No arithmetic-only test in this channel distinguishes the other 54 from healthy. A separate control can. Neither row represents a probability distribution of manufactured defects.

The first three addresses of the [earlier nested order](../sequence.csv) also cover all deviations. The same arithmetic pricing gives 2,006 and 3,885 trials. The earlier four-address transcript (79, 57, 107, 28) misses two classes under the multi-edge rule. The fifth address, 266, resolves both. Their five-input order costs 2,107 and 4,346 trials. The three-input result is fitted on the full data. Held-out performance and wall time are unknown.

## Why a single-step table can check this conditional screen

Write y = (21A + 25Q) mod 256 and H(A,Q) = (A,y). Let D(x) be the set of classes deviating at a single captured arithmetic edge at address x. Through the first mismatch, every arithmetic lane still starts each edge with the common healthy prior. Consequently the three cumulative detection sets at x are

~~~text
D(x)
D(x) union D(Hx)
D(x) union D(Hx) union D(H(Hx))
~~~

The second formula concerns paths which passed the first trial. The third concerns paths which passed both earlier trials. An arithmetic deviation that would cancel on a later edge cannot hide from the shorter prefix. The proof assumes the same enabled command, operand and fixed inversion sites at every arithmetic edge. Reset, preload and arm must restore the starting state for each trial. On both [development](../../../../transition.py) and [remapped](../model.py) netlists the dependency walk checks data, reset and enable logic and excludes influences from other BURST state or a changing control token. Inverting a primitive output changes its value without introducing new input connections. Drift in these assumptions voids the projection. A full serial replay checks the actual controller separately.

## Optimality argument

Three comparisons with the healthy function give disjoint required sets. They use remapped-first class 138 and original classes 218 and 1. Each distinguishing predicate depends only on A modulo 128. The support sizes are 16, 16 and 32 residues. H preserves A. Thus all three edge counts at a single address can satisfy at most one requirement. Even an adaptive screen must hit all three on its healthy path. A common complete three-operand order has to select one input per set. The cost unit is one reset-and-capture transaction. The protocol reserves all three counts whenever no failure has occurred.

The [constructor](orders.py) groups identical first-deviation predicates with multiplicities. Within each required set, an input may be discarded if another input covers a superset at **every prefix**. Replacing it cannot delay a first failure and still leaves one input per set. This leaves 77, 70 and 194 input representatives. There are 2,292 covering choices before ordering them. Checking all six permutations of each gives the reported witness.

The [separate reader](verify.py) uses the raw compressed byte tables and checks the three witnesses at every address, including the repeated-edge trajectory. For its cost bound it permits every one of the 65,536 inputs at every stage, even repeats. It carries a set S of still healthy-looking, distinguishable cases. The first, second and third survivor sets at a proposed address are U, V and W. The transition to W costs |S| + |U| + |V| trials. Keeping only the cheapest prefix for each identical surviving set is exact under this relaxation. If a cheaper complete cover existed, each prefix would cost less than the target even after adding one unavoidable trial per survivor. No such state survives the last stage. Each never-detected case contributes nine fixed trials. The direct trajectory verification also checks the proposed order under both weights.

```sh
python3 -Bu -m fpga.stopped.sites.pairs.adaptive.remap.edges.orders
python3 -IBu fpga/stopped/sites/pairs/adaptive/remap/edges/verify.py
```
