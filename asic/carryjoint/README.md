# Does the choice survive a change of placement?

**Neural beat Direct in the primary assignment and lost the comparison after exchange at all three corners. The conventional Skip 8 design beat both throughout.** These are static timing results on routed IHP designs. The first exchange failed fanout. The predeclared placement retry replicated the reversal with both layouts electrically admissible in the block flow. Neither pair has fabricated samples.

[Interactive placement lab](https://nazeeh111.github.io/Silicon-Verdict/carryspan/) · [Original forecasts](plan.md) · [RTL and test protocol](interface.md) · [64% records](records/64/assessment.json) · [60% records](records/60/assessment.json) · [Independent reader](independent.py)

## The comparison that changed

Each block has eight private 32-bit registers, two copies per method, a common 112-stage input path, independent arithmetic and bypass gates and 16 calibration taps on a 140-stage delay chain. Compare the **maximum clock-period requirement** over both copies, both launch directions and all 32 bits for one method in one layout at one timing corner. Smaller is better. The numbers below include the common instrumentation. They are neither isolated adder delays nor observed failure boundaries.

Direct is inferred arithmetic. Neural is a candidate selected in the [small Trace-RTL pilot](../../benchmark/trace/). It is not a Trace-RTL-1B result. Skip 8 is a conventional skip architecture. Stagger is a Codex-assisted construction. These are specific programs. One placement comparison cannot attribute a causal effect to a model family.

| Layout | Corner | Direct (ns) | Neural (ns) | Skip 8 (ns) | Stagger (ns) | Neural − Direct (ps) |
|---|---|---:|---:|---:|---:|---:|
| [carryjoint](records/carryjoint.json) | ff | 34.983 | 34.561 | 34.362 | 34.397 | -422.688 |
| [carryjoint](records/carryjoint.json) | tt | 52.064 | 51.376 | 51.147 | 51.199 | -688.530 |
| [carryjoint](records/carryjoint.json) | ss | 83.062 | 81.910 | 81.610 | 81.733 | -1151.861 |
| [carryflipjoint](records/carryflipjoint.json) | ff | 34.705 | 34.757 | 34.235 | 34.653 | 52.140 |
| [carryflipjoint](records/carryflipjoint.json) | tt | 51.605 | 51.691 | 50.945 | 51.546 | 85.983 |
| [carryflipjoint](records/carryflipjoint.json) | ss | 82.300 | 82.430 | 81.322 | 82.265 | 129.987 |
| [carryjoint60](records/carryjoint60.json) | ff | 34.610 | 34.298 | 33.884 | 34.214 | -312.042 |
| [carryjoint60](records/carryjoint60.json) | tt | 51.479 | 50.976 | 50.429 | 50.919 | -502.652 |
| [carryjoint60](records/carryjoint60.json) | ss | 82.107 | 81.261 | 80.489 | 81.274 | -846.555 |
| [carryflipjoint60](records/carryflipjoint60.json) | ff | 34.669 | 35.099 | 34.147 | 34.602 | 429.459 |
| [carryflipjoint60](records/carryflipjoint60.json) | tt | 51.560 | 52.194 | 50.826 | 51.480 | 634.202 |
| [carryflipjoint60](records/carryflipjoint60.json) | ss | 82.222 | 83.255 | 81.147 | 82.166 | 1032.426 |

The final column uses unrounded source values. At the typical corner of the 60% retry, choosing between only Direct and Neural by the primary ranking costs **634.202 ps** on the exchange. Including Skip 8 gives a different decision. It has the lowest score on both assignments, so transferring the four-way winner costs zero for this example. That contrast matters when defining a competition.

| Finding | Registered 64% pair | Predeclared 60% retry |
|---|---:|---:|
| Assignments with zero electrical violations | 1 of 2 | 2 of 2 |
| Pairwise reversals over 6 contrasts × 3 corners | 3 of 18 | 4 of 18 |
| Reversals beyond 25 ps per score in both layouts | 3 | 3 |
| Largest gap between two copy maxima in one view | 672.195 ps | 1,050.708 ps |
| Increasing sequences of 16 taps | 12 of 12 | 12 of 12 |
| Adjacent tap differences above zero under both SDF rounding tests | 180 of 180 | 180 of 180 |
| Method maxima bracketed with more than 50 ps clearance | 48 of 48 | 48 of 48 |
| Minimum margin from either end of the reference line | 2.790280 ns | 2.968541 ns |
| Minimum first tap minus slowest other control path | 21.452053 ns | 21.254252 ns |

A reversal requires opposite nonzero signs of the same pairwise difference at a fixed corner. With independent adverse perturbations bounded by 25 ps per score, both gaps must exceed 50 ps in magnitude. At 60% the fourth reversal is Neural versus Stagger at the slow corner. The primary gap is just 13.131 ps. At 64% the primary fast-corner advantage of Skip 8 over Stagger is also unresolved. The radius is a sensitivity assumption. It is separate from the 250 ps clock uncertainty in the SDC and carries no statistical coverage guarantee.

The DEF files contradict a fixed-site interpretation. For each assignment exchange all 256 result-register origins moved when compared by the same lane and bit. The 60% lane centroids changed by roughly 12–65 µm. Lane numbering describes the protocol. Swapping methods changes the optimized layout as a whole. Treat the views and repeated copies as dependent observations. The ff, tt and ss library corners share nominal extracted wire parasitics and do not sample manufacturing variation.

## Qualification and path support

The primary layout passed its gate regression, but the first exchange has a 9-load buffer against a library limit of 8. Its eight logic inputs and antenna diode are preserved [in the record](records/carryflipjoint.json). The top-level constraint was 10. The [60% intervention](plan.md) was applied to **both** assignments as specified. Changing density did not change the RTL or the commanded stimulus. Eligibility here means an electrical check at the macro level. The 64% scores are available for failure analysis only.

All four layouts passed the combinational next-state and pad proof for 334 registers, 24 output bits and 353 independent Boolean inputs including state. Nine mutations per implementation produced counterexamples. Each layout also passed 544 trials, 41,888 byte checks and 12 guards on the functional alias, standard-cell model, mapped circuit and routed circuit. These tests do not model a setup failure.

| 3,072 matched arithmetic and bypass endpoint pairs per density | 64% | 60% |
|---|---:|---:|
| Bypass stable for all 64-bit operand pairs | 3,072 | 3,072 |
| No stable-side arithmetic witness | 156 | 158 |
| Stable paired witness in the 32 ordinary inputs | 337 | 335 |
| Stable paired witness in the 72 stress inputs | 2,206 | 2,211 |
| Stable paired witness in either panel | 2,328 | 2,334 |
| Predicted cofactor support size matched | 3,072 | 3,072 |

Each case is one lane bit, sign, corner and layout. The registered stable-side rule holds each nonpath gate input fixed. The exploratory cofactor rule allows changes only if the selected arc still controls the output under the permitted uncertainty. Both arithmetic and matched arithmetic/bypass cofactor populations have size 2^(63−j) on bit j. Each of the 96 bit-31 cases per pair also has the stronger stable-input property under its signed mask. These Boolean statements do not establish that an analog path is sensitized in a fabricated device.

## When a solver must decline a result

The [original schedule rule](../carryspan/mix-plan.md) could certify 73 of 75 fixed private budgets at 64%. Two lower bounds were too weak. The [three-credit extension](capacity.md) was developed on those cases, then failed a new budget at 60%. The registered retry produced **no complete schedule**. Its [stopping decision](records/60/stopped.json) predates the [separate counting test](after-stop.md). That protocol ruled out all 177,100 possible 19-word broadcasts and supplied a feasible 20-word alternative with six private loads.

| Subsequent engineering replays | [64% revised inputs](records/64/trial-book.json) | [60% exploratory inputs](records/60/exploratory.json) |
|---|---:|---:|
| Modeled clocks in the better pure strategy, chosen per layout and sign | 11,712 | 11,520 |
| Modeled clocks after the separate repairs | 9,584 | 9,832 |
| Transactions including both modes | 142 | 148 |
| Response bytes per implementation | 6,106 | 6,364 |
| Predicted hits matching routed cofactor checks | 16,425 | 16,297 |
| Missing or additional cofactor hits | 0 | 0 |
| Endpoint pairs still without a stable-side witness | 156 | 158 |

All command bytes were public before either gate replay. The schedules save 18.2% and 14.7% of modeled protocol clocks, respectively. The two numbers belong to different exploratory repairs. They do not count as a successful forecast for the stopped solver. The pure controls share the same signed endpoint objective. Protocol clocks do not measure lab throughput, path delay or energy.

## What to fabricate if access is approved

The [recorded calculator observations](../../characterization/ihp-prices.json) use the academic or industry category and three shared boards. They are historical estimates and assume the projects can share kits and fit the available shuttle slots.

| Experiment | Total tiles | Estimated total | What the budget buys |
|---|---:|---:|---|
| Two [four-lane macros](../carryspan/) | 4 | €1,265 | Both assignments, one instance of each method per macro |
| One repeated 60% macro | 4 | €1,265 | Two instances per method in one assignment |
| Both repeated 60% macros | 8 | €1,585 | Same-block pairs and assignment exchange |

The [12:19 UTC check](../../characterization/shuttle27/space/) on December 20 placed all 14 openings in one row, excluding 1×2 and 2×2 placements in that drawing. At 18:58 UTC the [expanded grid](../../characterization/shuttle27/expanded/) allowed 2,152 disjoint square footprint pairs on different branches. The two repeated layouts at 60% target density returned the expected settled bytes behind the revised digital selector at mock addresses 291 and 355. Confirm the actual carrier, positions and costs with the organizer. For a four-method rank transfer study with four suitable tiles, prefer the two smaller macros. One repeated block cannot reveal the assignment reversal on its own. Both repeated layouts merit consideration for joint replication and placement sensitivity once the full integration steps pass. Neither option supplies multiple dies by design.

**HOLD.** The complete device deck flags four density rules on each original. Device-level LVS matched the transistor networks and rejected the width and register-input mutations. Detached diagnostic fills remain distinct from the original ZIPs. Do not apply the old SPEF to a modified stream. Carrier-level geometry, final extraction, clock access, test-equipment limits and separate approval still govern fabrication.

## Reproduce

Use the repository root. The independent readers use only the Python standard library.

```sh
python3 -IB asic/carryjoint/independent.py
python3 -IB asic/carryjoint/certify.py 64
python3 -IB asic/carryjoint/certify.py 60
python3 -B -m asic.carryjoint.stopped
python3 -B -m asic.carryjoint.counting
python3 -B -m asic.carryjoint.score
python3 -B -m unittest asic.carryjoint.test_capacity asic.carryjoint.test_counting asic.carryjoint.test_delivery
```

The full replay checks the Git objects in the public archives. The compact files in this directory omit the largest raw nets and timing logs.

```sh
python3 -B -m asic.carryjoint.delivery --fetch
for density in 64 60; do
  python3 -B -m asic.carryjoint.trials "$density" --fetch
  python3 -B -m asic.carryjoint.devices "$density" --fetch
done
python3 -B -m asic.carryjoint.score --fetch
python3 -B -m asic.carryjoint.delivery --extract build/repeated-hold
```

The final command requires a fresh directory. It restores both assignments at both densities, the project files, upstream license, metadata and exact original ZIPs for inspection. It does not send files anywhere. No one has operated these circuits on physical hardware as part of this evidence set.
