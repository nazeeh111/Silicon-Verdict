# Can one edge store the new bit in just one design?

**Four of eight chosen inputs pass the digital test at ±25 ps without extra reserve. None passes with 250 ps reserved on both data sides.** This analysis compares old and new values at a single register bit. A gap between guarded setup predictions alone cannot establish which bit was stored. No electrical trace from these four inputs or hardware result is used here.

[Before the search](https://github.com/nazeeh111/Silicon-Verdict/commit/66aec53123f6449fe38e8f9ee025668ea2bf497f) · [Frozen inputs](https://github.com/nazeeh111/Silicon-Verdict/commit/c8157ec19d1e9a57e7d25d44072d90f2fe35f009) · [Independent build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49286679683) · [Raw ordered paths](https://github.com/nazeeh111/Silicon-Verdict/tree/4f7bdb2081656de8f6875e8121d0fdb5f891f052) · [Exact results](result.json)

## Matched comparison

Keep the [same 11,145,688 eligible triples](../pulses/), all 25,180 classes and both mirror copies. The [rule](plan.md) intersects the setup bound of the two intended new copies and active controls with the earliest arrival minus nonnegative hold of the other two copies. Include the pulse-width floor and require same-edge hold slack at both edges. An open interval must exist at every corner. Within a corner the clock must work simultaneously in both timing views. Apply the 25 ps perturbation to both ends. The extra reserve is independent of that perturbation. Charge each policy one input per contrast, including duplicates.

At zero extra reserve the delay-file (SDF) screen admits 440,292, 205,104 and 91,520 triples at radii 0, 25 and 50 ps. At 25 ps, 195,340 favor direct and 9,764 favor the alternative. No eligible triple passes the SDF screen with 250 ps extra on each end, even at zero perturbation. This last negative result covers the declared population and the chosen sufficiency test only.

| Selection policy | SDF at 25 ps | OpenSTA at 25 ps | Both at 0 ps | Both at 25 ps | Both at 50 ps |
|---|---:|---:|---:|---:|---:|
| Original common | 0 | 0 | 0 | 0 | 0 |
| Original matched | 0 | 0 | 0 | 0 | 0 |
| Ignore controls in selection | 4 | 3 | 3 | 3 | 1 |
| Uniform | 0 | 0 | 0 | 0 | 0 |
| Active controls, guarded | 1 | 0 | 1 | 0 | 0 |
| Stored bit | 5 | 4 | 5 | 4 | 2 |

All entries are out of eight. The stored-bit rule selected the following four jointly positive inputs. Pairs of periods below are **open intervals in ps** under the two digital models. Additional setting error must fit strictly within half the width when targeting a midpoint. The fast-corner Prefix interval permits less than 8.118 ps on either side. The intervals cannot serve as board settings without validating the actual delivered clock.

| Task and opponent | (A,B) before → after | Bit | New value in | Fast | Typical | Slow |
|---|---|---:|---|---|---|---|
| 3A + 5B, Ripple | (43,76) → (43,77) | 7 | Direct | (951.276,1091.333) | (1434.006,1638.616) | (2256.801,2608.127) |
| 3A + 5B, Graph | (59,16) → (57,16) | 7 | Direct | (903.917,960) | (1323.807,1461) | (2086.136,2348) |
| A − B, Prefix | (128,0) → (128,4) | 7 | Prefix | (1079.895,1096.130) | (1612.243,1679.718) | (2532.788,2690.160) |
| A − B, Graph | (0,16) → (0,0) | 4 | Direct | (876.307,900.737) | (1303.644,1363.019) | (2064.847,2205.559) |

Neither addition contrast nor either 5A + 7B contrast qualifies. The latter Ripple case is the only stored-bit choice lost in moving from SDF to both views at 25 ps. The smallest residual width falls from +59 to −48.959 ps. The earlier [guarded readout trial](../aperture/plan.md) uses different operands. Its result cannot validate these cases.

## Replay

Run in the repository root. The first two commands work offline. The third also retrieves the pinned gate and timing artifacts, reconstructs the full input census and checks each archive against its receipt.

~~~sh
python3 -m unittest bench.lineage.stored.test_model bench.lineage.stored.test_inventory bench.lineage.stored.test_replay bench.lineage.stored.test_check -v
python3 -m bench.lineage.stored.check
python3 -m bench.lineage.stored.check --fetch
~~~

The full-gate rehearsal checked 1,824 byte values over 38 operand transitions and caught both deliberate polarity faults. The 1,086 paired path requests use 1,416 distinct queries. Every report matched the ordered pins and transitions. The independent reader uses decimal arithmetic, checks required time and slack against the launch and capture records, omits any benefit from negative hold, rounds outwards and charges a further 1 ps for precision. Raw files are compressed losslessly on this branch. The two timing views share models and circuit inputs. The experiment provides no evidence of silicon speed, statistical independence or general compiler superiority.
